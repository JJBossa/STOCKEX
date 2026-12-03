import logging
from datetime import timedelta

from django import forms
from django.contrib.auth.models import User
from django.db import DatabaseError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from . import caja, fiados
from .access import PERMISO_ESTADISTICAS, permiso_requerido, ventas_visibles
from .estadisticas import (
    ImporteVentas,
    cajas_abiertas,
    escala_barras,
    resumir_estadisticas,
    ventas_del_dia,
)
from .filtros_ventas import (
    FECHA_FINAL_MAXIMA,
    SIN_USUARIO,
    fechas_periodo,
    filtrar_operador,
    nombre_operador,
    opciones_metodos,
    opciones_operadores,
    parametros_estadisticas,
    url_con_filtros,
)
from .historial_ventas import ESTADOS, SANTIAGO
from .inteligencia_comercial import ampliar_resultados, lectura_coherente, tasa
from .inteligencia_periodos import FECHA_INICIAL_MINIMA, comparables, rango
from .inteligencia_productos import (
    CATEGORIA_DESCONOCIDA,
    CATEGORIA_DESCONOCIDA_TEXTO,
    SIN_CATEGORIA,
    SIN_CATEGORIA_TEXTO,
)
from .informe_comercial import presentar_informe, exportar_informe
from .models import Categoria, CuentaPorCobrar, ItemVenta, PagoCliente, Venta

logger = logging.getLogger(__name__)
MAX_DIAS = 3660
PERIODOS = (
    ("hoy", "Hoy"),
    ("ayer", "Ayer"),
    ("semana_actual", "Esta semana"),
    ("mes", "Este mes"),
    ("mes_anterior", "Mes anterior"),
    ("anio", "Este año"),
    ("personalizado", "Rango personalizado"),
)
PERMISO_VENTAS = "inventario.view_venta"


class FiltrosEstadisticas(forms.Form):
    periodo = forms.ChoiceField(label="Período", choices=PERIODOS)
    fecha_desde = forms.DateField(
        label="Desde",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    fecha_hasta = forms.DateField(
        label="Hasta",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )
    vendedor = forms.ChoiceField(label="Operador", required=False)
    metodo_pago = forms.ChoiceField(label="Método de pago", required=False)
    estado = forms.ChoiceField(label="Estado de venta", choices=ESTADOS, required=False)

    modalidad = forms.ChoiceField(
        label="Modalidad",
        choices=(
            ("", "Todas"),
            *Venta.Modalidad.choices,
            ("historica", "Histórica sin modalidad"),
        ),
        required=False,
    )
    categoria = forms.ChoiceField(label="Categoría de productos", required=False)
    comparar = forms.ChoiceField(
        label="Comparación",
        choices=(("", "Sin comparación"), ("1", "Período anterior")),
        required=False,
    )
    limite = forms.ChoiceField(
        choices=(("10", "10"), ("20", "20")), required=False, widget=forms.HiddenInput
    )

    def __init__(self, parametros, ventas, abonos):
        datos = parametros.copy()
        datos.setdefault("periodo", "mes")
        super().__init__(datos, label_suffix="")
        self.fields["vendedor"].choices = opciones_operadores(ventas, abonos)
        self.fields["metodo_pago"].choices = opciones_metodos(ventas)
        categorias = list(
            Categoria.objects.order_by("nombre").values_list("pk", "nombre")
        )
        self.fields["categoria"].choices = [
            ("", "Todas"),
            *((str(pk), nombre) for pk, nombre in categorias),
            (SIN_CATEGORIA, SIN_CATEGORIA_TEXTO),
            (CATEGORIA_DESCONOCIDA, CATEGORIA_DESCONOCIDA_TEXTO),
        ]
        categoria = datos.get("categoria", "")
        if (
            categoria.isascii()
            and categoria.isdecimal()
            and len(categoria) <= 19
            and 0 < int(categoria) <= caja.MAX_ID
            and int(categoria) not in dict(categorias)
            and str(int(categoria)) == categoria
        ):
            nombre = (
                ItemVenta.objects.filter(categoria_historica_id=int(categoria))
                .order_by("categoria_historica_nombre")
                .values_list("categoria_historica_nombre", flat=True)
                .first()
            )
            if nombre:
                self.agregar_categorias_historicas({categoria: nombre})
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.Select):
                campo.widget.attrs["class"] = "form-select"

    def agregar_categorias_historicas(self, categorias):
        campo = self.fields["categoria"]
        claves = {str(clave) for clave, _ in campo.choices}
        campo.choices = [
            *campo.choices,
            *(
                (clave, f"{nombre} (histórica)")
                for clave, nombre in categorias.items()
                if clave not in claves
            ),
        ]

    def clean(self):
        datos = super().clean()
        if datos.get("periodo") != "personalizado" or self.errors:
            return datos
        desde, hasta = datos.get("fecha_desde"), datos.get("fecha_hasta")
        if not desde or not hasta:
            raise forms.ValidationError(
                "Indica las dos fechas del rango personalizado."
            )
        if desde < FECHA_INICIAL_MINIMA:
            self.add_error("fecha_desde", "Indica una fecha desde el año 0002.")
        elif hasta < desde:
            self.add_error(
                "fecha_hasta", "La fecha final debe ser igual o posterior a la inicial."
            )
        elif hasta > FECHA_FINAL_MAXIMA:
            self.add_error(
                "fecha_hasta", "Indica una fecha final anterior al 31/12/9999."
            )
        elif (hasta - desde).days + 1 > MAX_DIAS:
            self.add_error(
                "fecha_hasta", f"El rango personalizado admite hasta {MAX_DIAS} días."
            )
        return datos


def parametros_heredados(parametros, hoy):
    """Conserva los rangos enviados por el antiguo formulario de Reportes."""
    datos = parametros.copy()
    if "periodo" in datos:
        return datos
    if datos.get("fecha_desde") or datos.get("fecha_hasta"):
        datos["periodo"] = "personalizado"
    elif "dias" in datos:
        datos["periodo"] = "personalizado"
        dias = datos["dias"]
        if dias.isascii() and dias.isdecimal() and len(dias) <= 4:
            if int(dias) < MAX_DIAS:
                datos["fecha_desde"] = (hoy - timedelta(days=int(dias))).isoformat()
                datos["fecha_hasta"] = hoy.isoformat()
    return datos


def contexto_inicio(usuario, hoy):
    contexto = {"hoy": hoy}
    if usuario.has_perm(PERMISO_VENTAS):
        contexto["ventas"] = ventas_del_dia(ventas_visibles(usuario), hoy)
    if usuario.has_perm(fiados.CONSULTAR_CUENTAS):
        auditadas = fiados.cuentas_auditadas(CuentaPorCobrar.objects.all())
        contexto["deuda"] = fiados.resumen_deuda(
            auditadas, fiados.PENDIENTES & Q(fecha_vencimiento__lt=hoy)
        )
        contexto["abonos"] = fiados.resumen_abonos(
            PagoCliente.objects.filter(fecha_pago=hoy), auditadas
        )
    supervisar = usuario.has_perm(caja.SUPERVISAR_CAJAS)
    if supervisar or usuario.has_perm(caja.CONSULTAR_CAJA):
        contexto["mostrar_cajas"] = True
        contexto["cajas"], contexto["mas_cajas"] = cajas_abiertas(
            usuario, supervisar=supervisar, limite=8
        )
    return contexto


def inicio_administrativo(request):
    hoy = timezone.localdate(timezone=SANTIAGO)
    try:
        contexto = contexto_inicio(request.user, hoy)
    except DatabaseError:
        logger.exception("Error al consultar el inicio administrativo")
        return render(
            request,
            "inventario/administracion/inicio.html",
            {
                "hoy": hoy,
                "error_consulta": True,
            },
            status=503,
        )
    return render(request, "inventario/administracion/inicio.html", contexto)


def filas_operadores(resultados, opciones, seleccionado, estado):
    nombres = dict(opciones)
    operadores = resultados["por_operador"]
    if seleccionado:
        clave = None if seleccionado == SIN_USUARIO else int(seleccionado)
        operadores.setdefault(clave, (ImporteVentas(), ImporteVentas()))
    faltantes = User.objects.in_bulk(
        [pk for pk in operadores if pk is not None and str(pk) not in nombres]
    )
    filas = [
        {
            "nombre": nombres.get(str(pk), nombre_operador(faltantes.get(pk))),
            "vigentes": vigentes,
            "anuladas": anuladas,
        }
        for pk, (vigentes, anuladas) in operadores.items()
    ]
    categoria = "anuladas" if estado == "anulada" else "vigentes"
    return sorted(
        filas, key=lambda fila: (-fila[categoria].total, fila["nombre"].casefold())
    )


def contexto_estadisticas(request, ahora, contexto):
    generado = ahora.astimezone(SANTIAGO)
    hoy = generado.date()
    ventas = ventas_visibles(request.user)
    abonos = (
        PagoCliente.objects.all()
        if request.user.has_perm(fiados.CONSULTAR_CUENTAS)
        else None
    )
    parametros = parametros_heredados(request.GET, hoy)
    form = FiltrosEstadisticas(parametros, ventas, abonos)
    contexto["filtros"] = form
    if not form.is_valid():
        return 400

    datos = form.cleaned_data
    desde, hasta = fechas_periodo(
        datos["periodo"], hoy, datos["fecha_desde"], datos["fecha_hasta"]
    )
    actual = rango(desde, hasta, ahora)
    estado = datos["estado"]
    operador = datos["vendedor"]
    if datos["metodo_pago"]:
        ventas = ventas.filter(metodo_pago=datos["metodo_pago"])
    if datos["modalidad"] == "historica":
        ventas = ventas.filter(modalidad__isnull=True)
    elif datos["modalidad"]:
        ventas = ventas.filter(modalidad=datos["modalidad"])
    ventas = filtrar_operador(ventas, operador)
    resultados = resumir_estadisticas(ventas, desde, hasta, estado, corte=actual.corte)
    operadores = filas_operadores(
        resultados, form.fields["vendedor"].choices, operador, estado
    )
    escala_operadores = escala_barras(
        fila["anuladas" if estado == "anulada" else "vigentes"] for fila in operadores
    )
    filtros = parametros_estadisticas(datos)
    ampliado = filtros.copy()
    ampliado["limite"] = "10" if datos["limite"] == "20" else "20"
    contexto.update(
        desde=desde,
        hasta=hasta,
        rango=actual,
        generado=generado,
        resultados=resultados,
        operadores=operadores,
        escala_operadores=escala_operadores,
        estado=estado,
        operador=dict(form.fields["vendedor"].choices)[operador],
        historial=url_con_filtros(
            "listar_ventas",
            datos,
            desde_estadisticas=filtros.urlencode(),
        ),
        actualizar=url_con_filtros("estadisticas", datos),
        ranking_url=reverse("estadisticas") + "?" + ampliado.urlencode() + "#productos",
        limite=datos["limite"] or "10",
        consulta=filtros.urlencode(),
    )
    ampliar_resultados(contexto, request.user, ventas, abonos, actual, datos)
    if "productos" in contexto:
        form.agregar_categorias_historicas(contexto["productos"]["opciones_categorias"])
    if datos["comparar"]:
        pares = comparables(datos["periodo"], actual, ahora)
        contexto["solicita_comparacion"] = True
        if pares is not None and actual.corte > actual.inicio:
            actual_comparable, previo = pares
            comparacion = resumir_estadisticas(
                ventas,
                previo.desde,
                previo.hasta,
                estado,
                corte=previo.corte,
            )
            comparable = resultados
            nota = ""
            if actual_comparable != actual:
                comparable = resumir_estadisticas(
                    ventas,
                    desde,
                    hasta,
                    estado,
                    corte=actual_comparable.corte,
                )
                nota = " El período actual se recortó al último día comparable."
            elif not actual.parcial and (hasta - desde) != (
                previo.hasta - previo.desde
            ):
                nota = " Se comparan períodos completos de distinta duración."
            if (
                actual_comparable.corte - actual_comparable.inicio
                != previo.corte - previo.inicio
                and not nota
            ):
                nota = " La duración en horas puede variar por el calendario o el cambio de hora."
            clave = "anuladas" if estado == "anulada" else "vigentes"
            a, b = comparable[clave], comparacion[clave]
            contexto.update(
                periodo_previo=previo,
                resultados_previos=comparacion,
                rango_comparable=actual_comparable,
                comparable=comparable,
                nota_comparacion=nota,
                variacion=tasa(a.total - b.total, abs(b.total)),
            )
    presentar_informe(contexto, datos)
    return 200


@never_cache
@permiso_requerido(PERMISO_ESTADISTICAS, administrativo=True)
@permiso_requerido(PERMISO_VENTAS)
@require_safe
def estadisticas(request, formato=None):
    if formato not in {None, "xlsx", "pdf"}:
        raise Http404
    ahora = timezone.now()
    contexto = {"max_dias": MAX_DIAS, "fecha_final_maxima": FECHA_FINAL_MAXIMA}
    try:
        with lectura_coherente():
            estado = contexto_estadisticas(request, ahora, contexto)
    except DatabaseError:
        logger.exception("Error al consultar estadísticas administrativas")
        contexto = {"error_consulta": True}
        estado = 503
    if estado == 200 and formato:
        return exportar_informe(contexto, formato)
    return render(
        request, "inventario/administracion/estadisticas.html", contexto, status=estado
    )


@never_cache
@permiso_requerido(PERMISO_ESTADISTICAS, administrativo=True)
@permiso_requerido(PERMISO_VENTAS)
@require_safe
def acceso_estadisticas_heredado(request):
    parametros = parametros_heredados(
        request.GET, timezone.localdate(timezone=SANTIAGO)
    )
    return redirect(url_con_filtros("estadisticas", parametros))
