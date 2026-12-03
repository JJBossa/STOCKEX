"""Consultas administrativas sobre las operaciones registradas."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import BigIntegerField, Count, OuterRef, Subquery, Sum
from django.db.models.functions import (
    Cast,
    Coalesce,
    TruncDate,
    TruncHour,
    TruncMonth,
    TruncWeek,
)

from . import caja
from .filtros_ventas import METODOS_VIGENTES, etiqueta_metodo
from .historial_ventas import SANTIAGO, TotalesPago, inicio_dia_chileno
from .models import MovimientoCaja, PagoCliente, SesionCaja, Venta


def monto(campo="total"):
    return Cast(campo, BigIntegerField())


@dataclass
class ImporteVentas:
    total: int = 0
    cantidad: int = 0

    def sumar(self, fila):
        self.total += fila["total"]
        self.cantidad += fila["cantidad"]

    @property
    def promedio(self):
        if not self.cantidad:
            return 0
        return (Decimal(self.total) / self.cantidad).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )


def ventas_del_periodo(ventas, desde, hasta):
    return ventas.filter(
        fecha__gte=inicio_dia_chileno(desde),
        fecha__lt=inicio_dia_chileno(hasta + timedelta(days=1)),
    )


def filas_venta(ventas, *agrupacion):
    return (
        ventas.order_by()
        .values(*agrupacion)
        .annotate(total=Sum(monto()), cantidad=Count("pk"))
    )


def desglose_metodos(importes):
    codigos = (*METODOS_VIGENTES, *sorted(importes.keys() - set(METODOS_VIGENTES)))
    return [
        TotalesPago(codigo, etiqueta_metodo(codigo), importe.total, importe.cantidad)
        for codigo in codigos
        if (importe := importes.get(codigo, ImporteVentas())).cantidad
        or codigo in METODOS_VIGENTES
    ]


def escala_barras(entradas):
    return max((abs(entrada.total) for entrada in entradas), default=0) or 1


def ventas_del_dia(ventas, hoy):
    ventas_hoy = ventas_del_periodo(ventas, hoy, hoy)
    grupos = {
        fila["metodo_pago"]: fila
        for fila in filas_venta(ventas_hoy.filter(cancelada=False), "metodo_pago")
    }
    vigentes = ImporteVentas()
    importes = {}
    for metodo, fila in grupos.items():
        vigentes.sumar(fila)
        importes[metodo] = ImporteVentas(fila["total"], fila["cantidad"])
    pagos = desglose_metodos(importes)
    return {
        "vigentes": vigentes,
        "fiados": importes.get("credito", ImporteVentas()),
        "pagos": pagos,
        "escala_pagos": escala_barras(pagos),
        "recientes": list(
            ventas.select_related("usuario").order_by("-fecha", "-pk")[:8]
        ),
    }


def mes_siguiente(dia):
    return (dia.replace(day=1) + timedelta(days=32)).replace(day=1)


def intervalos(desde, hasta):
    """Devuelve los intervalos civiles con sus claves de agrupación en SQL."""
    dias = (hasta - desde).days + 1
    if dias == 1:
        inicio = inicio_dia_chileno(desde)
        fin = inicio_dia_chileno(hasta + timedelta(days=1))
        primer_intervalo = inicio.replace(minute=0, second=0, microsecond=0)
        ultima_hora = (fin - timedelta(microseconds=1)).replace(
            minute=0, second=0, microsecond=0
        )
        claves = [
            primer_intervalo + timedelta(hours=i)
            for i in range((ultima_hora - primer_intervalo) // timedelta(hours=1) + 1)
        ]
        locales = [max(inicio, clave).astimezone(SANTIAGO) for clave in claves]
        horas = [local.strftime("%H:%M") for local in locales]
        etiquetas = [
            f"{hora} ({local:%z})" if horas.count(hora) > 1 else hora
            for hora, local in zip(horas, locales)
        ]
        return "Por hora", TruncHour("fecha", tzinfo=UTC), list(zip(claves, etiquetas))
    if dias <= 62:
        claves = [desde + timedelta(days=i) for i in range(dias)]
        formato = "%d/%m"
        truncar = TruncDate("fecha", tzinfo=SANTIAGO)
        agrupacion = "Por día"
    elif dias <= 366:
        lunes = desde - timedelta(days=desde.weekday())
        claves = [
            lunes + timedelta(days=i) for i in range(0, (hasta - lunes).days + 1, 7)
        ]
        formato = "%d/%m/%Y"
        truncar = TruncWeek("fecha", tzinfo=SANTIAGO)
        agrupacion = "Por semana (desde el lunes)"
    else:
        claves = []
        mes = desde.replace(day=1)
        while mes <= hasta:
            claves.append(mes)
            if mes.year == 9999 and mes.month == 12:
                break
            mes = mes_siguiente(mes)
        formato = "%m/%Y"
        truncar = TruncMonth("fecha", tzinfo=SANTIAGO)
        agrupacion = "Por mes"
    return agrupacion, truncar, [(clave, clave.strftime(formato)) for clave in claves]


def puntos_serie(serie, atributo):
    valores = [0, *(getattr(importe, atributo) for _, importe in serie)]
    maximo, minimo = max(valores), min(valores)
    escala = maximo - minimo or 1
    ancho = 640
    alto = 144
    pasos = len(serie) - 1
    puntos = " ".join(
        f"{((ancho * i / pasos) if pasos else ancho / 2):.2f},"
        f"{(alto * (maximo - getattr(importe, atributo)) / escala):.2f}"
        for i, (_, importe) in enumerate(serie)
    )
    return {
        "maximo": maximo,
        "minimo": minimo,
        "puntos": puntos,
        "cero": f"{alto * maximo / escala:.2f}",
    }


def resumir_estadisticas(ventas, desde, hasta, estado, *, corte=None):
    """Lee ventas en una sola consulta agrupada para que los subtotales concilien."""
    ventas = ventas_del_periodo(ventas, desde, hasta)
    if corte is not None:
        ventas = ventas.filter(fecha__lt=corte)
    if estado:
        ventas = ventas.filter(cancelada=estado == "anulada")
    agrupacion, truncar, intervalos_periodo = intervalos(desde, hasta)
    filas = filas_venta(
        ventas.annotate(intervalo=truncar),
        "usuario_id",
        "metodo_pago",
        "cancelada",
        "intervalo",
    )
    vigentes, anuladas, cobros_directos = (
        ImporteVentas(),
        ImporteVentas(),
        ImporteVentas(),
    )
    por_metodo = defaultdict(ImporteVentas)
    por_intervalo = defaultdict(ImporteVentas)
    fiados_intervalo = defaultdict(ImporteVentas)
    por_operador = defaultdict(lambda: (ImporteVentas(), ImporteVentas()))
    analisis_anuladas = estado == "anulada"
    for fila in filas:
        anulada = fila["cancelada"]
        importe = anuladas if anulada else vigentes
        importe.sumar(fila)
        por_operador[fila["usuario_id"]][anulada].sumar(fila)
        metodo = fila["metodo_pago"]
        if not anulada and metodo in PagoCliente.METODOS_ABONO:
            cobros_directos.sumar(fila)
        if analisis_anuladas == anulada:
            clave = fila["intervalo"]
            if agrupacion.startswith(("Por semana", "Por mes")):
                clave = clave.date()
            por_intervalo[clave].sumar(fila)
            por_metodo[metodo].sumar(fila)
            if metodo == "credito" and not anulada:
                fiados_intervalo[clave].sumar(fila)

    serie = [(nombre, por_intervalo[clave]) for clave, nombre in intervalos_periodo]
    transcurridos = intervalos_periodo
    if corte is not None:
        ultimo_dia = (corte - timedelta(microseconds=1)).astimezone(SANTIAGO).date()
        transcurridos = (
            [
                (clave, nombre)
                for clave, nombre in intervalos_periodo
                if (clave < corte if agrupacion == "Por hora" else clave <= ultimo_dia)
            ]
            if ultimo_dia >= desde
            else []
        )
    serie_visible = serie[: len(transcurridos)]
    pagos = desglose_metodos(por_metodo)
    return {
        "vigentes": vigentes,
        "anuladas": anuladas,
        "cobros_directos": cobros_directos,
        "fiados": (
            por_metodo.get("credito", ImporteVentas())
            if not analisis_anuladas
            else None
        ),
        "pagos": pagos,
        "escala_pagos": escala_barras(pagos),
        "por_operador": por_operador,
        "agrupacion": agrupacion,
        "serie": serie,
        "serie_visible": serie_visible,
        "serie_fiados": [
            (nombre, fiados_intervalo[clave]) for clave, nombre in transcurridos
        ],
        "grafico_monto": puntos_serie(serie_visible, "total"),
        "grafico_cantidad": puntos_serie(serie_visible, "cantidad"),
    }


def total_sesion(registros, relacion, campo):
    """Importe de una relación en la misma lectura que la sesión."""
    agregado = (
        registros.filter(**{relacion: OuterRef("pk")})
        .order_by()
        .values(relacion)
        .annotate(total=Sum(monto(campo)))
        .values("total")
    )
    return Coalesce(Subquery(agregado), 0, output_field=BigIntegerField())


def cajas_abiertas(usuario, *, supervisar, limite):
    sesiones = SesionCaja.objects.filter(cerrada_en__isnull=True)
    if not supervisar:
        sesiones = sesiones.filter(propietario=usuario)
    ventas = Venta.objects.filter(cancelada=False)
    abonos = PagoCliente.objects.all()
    movimientos = MovimientoCaja.objects.all()
    filas = list(
        sesiones.select_related("propietario")
        .annotate(
            vendido=total_sesion(ventas, "sesion_caja_id", "total"),
            vendido_efectivo=total_sesion(
                ventas.filter(metodo_pago="efectivo"), "sesion_caja_id", "total"
            ),
            abonos_recibidos=total_sesion(abonos, "sesion_caja_id", "monto"),
            abonos_efectivo=total_sesion(
                abonos.filter(metodo_pago="efectivo"), "sesion_caja_id", "monto"
            ),
            ingresos=total_sesion(
                movimientos.filter(tipo=MovimientoCaja.Tipo.INGRESO),
                "sesion_id",
                "importe",
            ),
            retiros=total_sesion(
                movimientos.filter(tipo=MovimientoCaja.Tipo.RETIRO),
                "sesion_id",
                "importe",
            ),
        )
        .order_by("-abierta_en", "-pk")[: limite + 1]
    )
    for sesion in filas:
        sesion.efectivo_esperado = caja.calcular_efectivo_esperado(
            sesion.efectivo_inicial,
            sesion.vendido_efectivo,
            sesion.abonos_efectivo,
            sesion.ingresos,
            sesion.retiros,
        )
    return filas[:limite], len(filas) > limite
