"""Indicadores compartidos del panel y de sus informes bajo demanda."""

from collections import defaultdict
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP

from django.db import connection, transaction
from django.db.models import BigIntegerField, Case, CharField, Count, F, Q, Sum, When
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, ExtractHour, ExtractIsoWeekDay

from . import caja, fiados
from .estadisticas import ImporteVentas, filas_venta, intervalos, monto
from .filtros_ventas import etiqueta_metodo, filtrar_operador
from .historial_ventas import SANTIAGO
from .inteligencia_productos import analizar_productos
from .models import AnulacionVenta, CuentaPorCobrar, Devolucion, SesionCaja

DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
MODALIDADES = {
    "rapida": "Rápidas",
    "detallada": "Detalladas",
    "historica": "Históricas sin modalidad",
}
REGLAS = (
    "Ventas y anulaciones usan el estado actual de cada venta. Los eventos "
    "de anulación usan su fecha registrada.",
    "En rentabilidad se comparan importes registrados, sin una base tributaria común "
    "verificada. Utilidad estimada antes de gastos e impuestos.",
    "Las ventas rápidas carecen de detalle de productos. Los descuentos históricos "
    "sin asignación por ítem y las devoluciones procesadas excluyen la atribución.",
    "Los cobros comerciales combinan cobros directos y abonos conciliados. "
    "Los medios históricos restantes se muestran por separado.",
    "Una exportación posterior puede incorporar operaciones registradas entre consultas.",
)


@contextmanager
def lectura_coherente():
    """Mantiene la misma instantánea hasta que se materializan los agregados."""
    exterior = not connection.in_atomic_block
    with transaction.atomic():
        if exterior and connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                )
        yield


def tasa(parte, base):
    if base:
        return (Decimal(parte) * 100 / Decimal(base)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
    return None


def resumir_actividad(ventas):
    grupos = {
        "rapida": ImporteVentas(),
        "detallada": ImporteVentas(),
        "historica": ImporteVentas(),
    }
    dias = defaultdict(ImporteVentas)
    horas = defaultdict(ImporteVentas)
    for fila in filas_venta(
        ventas.annotate(
            hora=ExtractHour("fecha", tzinfo=SANTIAGO),
            dia=ExtractIsoWeekDay("fecha", tzinfo=SANTIAGO),
        ),
        "modalidad",
        "dia",
        "hora",
    ):
        clave = fila["modalidad"]
        if clave not in grupos:
            clave = "historica"
        grupos[clave].sumar(fila)
        dias[fila["dia"]].sumar(fila)
        horas[fila["hora"]].sumar(fila)
    return {
        "modalidad": [(MODALIDADES[k], v) for k, v in grupos.items()],
        "dias": [(d, dias[i]) for i, d in enumerate(DIAS_SEMANA, 1)],
        "horas": [(f"{i:02}:00", horas[i]) for i in range(24)],
    }


def eventos_anulacion(ventas, rango, por_origen):
    evento = Q(fecha__gte=rango.inicio, fecha__lt=rango.corte)
    origen = Q(venta__fecha__gte=rango.inicio, venta__fecha__lt=rango.corte)
    totales = AnulacionVenta.objects.filter(
        evento | origen,
        venta_id__in=ventas.filter(cancelada=True).order_by().values("pk"),
    ).aggregate(
        cantidad=Count("pk", filter=evento),
        total=Sum(monto("venta__total"), filter=evento, default=0),
        fechadas=Count("pk", filter=origen),
    )
    totales["sin_fecha"] = por_origen.cantidad - totales.pop("fechadas")
    return totales


def devoluciones_procesadas(ventas, rango):
    return (
        Devolucion.objects.filter(
            estado="procesada", venta_id__in=ventas.order_by().values("pk")
        )
        .filter(
            Q(venta__fecha__gte=rango.inicio, venta__fecha__lt=rango.corte)
            | Q(
                fecha_procesamiento__gte=rango.inicio,
                fecha_procesamiento__lt=rango.corte,
            )
        )
        .aggregate(cantidad=Count("pk"), total=Sum(monto("monto_devolver"), default=0))
    )


def resumen_cierres(rango, operador, limite):
    cierres = rango.filtrar(SesionCaja.objects.all(), "cerrada_en")
    if operador == "sin_usuario":
        cierres = cierres.filter(propietario_id=None)
    elif operador:
        cierres = cierres.filter(propietario_id=operador)
    cierres = cierres.annotate(
        clase=Cast(KeyTextTransform("clasificacion", "resumen_cierre"), CharField()),
        diferencia_texto=Cast(
            KeyTextTransform("diferencia", "resumen_cierre"), CharField()
        ),
    ).annotate(
        diferencia=Case(
            When(
                diferencia_texto__regex=r"^-?[0-9]{1,16}$",
                then=Cast("diferencia_texto", BigIntegerField()),
            ),
            default=None,
        )
    )
    cuadrado = Q(clase="cuadrada", diferencia=0)
    falta = Q(clase="faltante", diferencia__lt=0)
    sobra = Q(clase="sobrante", diferencia__gt=0)
    totales = cierres.aggregate(
        cierres=Count("pk"),
        cuadrados=Count("pk", filter=cuadrado),
        faltantes=Count("pk", filter=falta),
        sobrantes=Count("pk", filter=sobra),
        falta=Sum("diferencia", filter=falta, default=0),
        sobra=Sum("diferencia", filter=sobra, default=0),
    )
    totales["sin_dato"] = totales["cierres"] - sum(
        totales[k] for k in ("cuadrados", "faltantes", "sobrantes")
    )
    totales["neta"] = totales["sobra"] + totales["falta"]
    totales["falta"] = -totales["falta"]
    totales["recientes"] = list(
        cierres.order_by("-cerrada_en", "-pk").values_list(
            "cerrada_en",
            "propietario__username",
            "cerrada_por__username",
            Case(When(cuadrado | falta | sobra, then=F("diferencia")), default=None),
        )[:limite]
    )
    return totales


def analizar_abonos(abonos, datos, rango, hoy):
    auditadas = fiados.cuentas_auditadas(CuentaPorCobrar.objects.all())
    deuda = fiados.resumen_deuda(
        auditadas, fiados.PENDIENTES & Q(fecha_vencimiento__lt=hoy)
    )
    if datos["estado"] == "anulada":
        return None, deuda, [], []
    abonos = filtrar_operador(abonos, datos["vendedor"]).filter(
        fecha_pago__range=(rango.desde, rango.ultima_fecha)
    )
    if datos["metodo_pago"] == "credito":
        abonos = abonos.none()
    elif datos["metodo_pago"]:
        abonos = abonos.filter(metodo_pago=datos["metodo_pago"])
    filas = (
        abonos.order_by()
        .values("fecha_pago", "metodo_pago")
        .annotate(**fiados.agregados_abonos(auditadas))
    )
    totales = dict.fromkeys(("importe", "cantidad", "requieren_revision"), 0)
    medios = defaultdict(lambda: [0, 0, 0])
    dias = defaultdict(lambda: [0, 0, 0])
    # Para el intervalo máximo, agrupa en SQL por mes o semana igual que ventas.
    agrupacion, truncar, claves = intervalos(rango.desde, rango.hasta)
    if agrupacion.startswith(("Por semana", "Por mes")):
        filas = (
            abonos.order_by()
            .annotate(periodo=type(truncar)("fecha_pago"))
            .values("periodo", "metodo_pago")
            .annotate(**fiados.agregados_abonos(auditadas))
        )
        fecha_campo = "periodo"
    else:
        fecha_campo = "fecha_pago"
    for fila in filas:
        for i, campo in enumerate(totales):
            totales[campo] += fila[campo]
            medios[fila["metodo_pago"]][i] += fila[campo]
            dias[fila[fecha_campo]][i] += fila[campo]
    if totales["requieren_revision"]:
        totales["importe"] = None
    if agrupacion == "Por hora":
        claves = [(rango.desde, rango.desde.strftime("%d/%m/%Y"))]
    evolucion = [
        (nombre, monto if not revisar else None, cantidad)
        for clave, nombre in claves
        for monto, cantidad, revisar in [dias[clave]]
    ]
    por_medio = [
        (etiqueta_metodo(k), monto if not revisar else None, cantidad)
        for k, (monto, cantidad, revisar) in sorted(medios.items())
    ]
    return totales, deuda, por_medio, evolucion


def ampliar_resultados(contexto, usuario, ventas, abonos, rango, datos):
    resultados = contexto["resultados"]
    operador = datos["vendedor"]
    vigentes = rango.filtrar(ventas).filter(cancelada=False)
    limite = int(datos["limite"] or 10)
    if datos["estado"] != "anulada":
        contexto["actividad"] = resumir_actividad(vigentes)
        contexto["productos"] = analizar_productos(
            vigentes,
            resultados["vigentes"],
            datos["categoria"],
            limite,
            ver_catalogo=usuario.has_perm("inventario.view_producto"),
        )
    if datos["estado"] != "vigente":
        contexto["eventos"] = eventos_anulacion(ventas, rango, resultados["anuladas"])
    devoluciones = devoluciones_procesadas(ventas, rango)
    if devoluciones["cantidad"]:
        contexto["devoluciones"] = devoluciones
    if abonos is not None:
        totales, deuda, medios, serie = analizar_abonos(
            abonos, datos, rango, contexto["generado"].date()
        )
        contexto.update(deuda=deuda, abonos_metodos=medios, abonos_serie=serie)
        if totales is not None:
            contexto["abonos"] = totales
            contexto["cobros_comerciales"] = (
                resultados["cobros_directos"].total + totales["importe"]
                if totales["importe"] is not None
                else None
            )
    if usuario.has_perms([caja.CONSULTAR_CIERRES, caja.SUPERVISAR_CAJAS]):
        contexto["cierres"] = resumen_cierres(rango, operador, limite)
