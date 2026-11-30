import logging
from datetime import timedelta

from django import forms
from django.contrib.auth.models import User
from django.db import DatabaseError
from django.db.models import Q
from django.shortcuts import redirect, render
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
from .models import CuentaPorCobrar, PagoCliente

logger = logging.getLogger(__name__)
MAX_DIAS = 3660
PERIODOS = (
    ("hoy", "Hoy"),
    ("ayer", "Ayer"),
    ("semana_actual", "Esta semana"),
    ("mes", "Este mes"),
    ("mes_anterior", "Mes anterior"),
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

    def __init__(self, parametros, ventas, abonos):
        datos = parametros.copy()
        datos.setdefault("periodo", "mes")
        super().__init__(datos, label_suffix="")
        self.fields["vendedor"].choices = opciones_operadores(ventas, abonos)
        self.fields["metodo_pago"].choices = opciones_metodos(ventas)
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.Select):
                campo.widget.attrs["class"] = "form-select"

    def clean(self):
        datos = super().clean()
        if datos.get("periodo") != "personalizado" or self.errors:
            return datos
        desde, hasta = datos.get("fecha_desde"), datos.get("fecha_hasta")
        if not desde or not hasta:
            raise forms.ValidationError(
                "Indica las dos fechas del rango personalizado."
            )
        if hasta < desde:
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


def contexto_estadisticas(request, hoy, contexto):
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
    estado = datos["estado"]
    operador = datos["vendedor"]
    if datos["metodo_pago"]:
        ventas = ventas.filter(metodo_pago=datos["metodo_pago"])
    resultados = resumir_estadisticas(
        filtrar_operador(ventas, operador), desde, hasta, estado
    )
    operadores = filas_operadores(
        resultados, form.fields["vendedor"].choices, operador, estado
    )
    escala_operadores = escala_barras(
        fila["anuladas" if estado == "anulada" else "vigentes"] for fila in operadores
    )
    contexto.update(
        desde=desde,
        hasta=hasta,
        resultados=resultados,
        operadores=operadores,
        escala_operadores=escala_operadores,
        estado=estado,
        operador=dict(form.fields["vendedor"].choices)[operador],
        historial=url_con_filtros(
            "listar_ventas",
            datos,
            desde_estadisticas=parametros_estadisticas(datos).urlencode(),
        ),
    )
    if abonos is not None and estado != "anulada":
        abonos = filtrar_operador(abonos, operador).filter(
            fecha_pago__range=(desde, hasta)
        )
        if datos["metodo_pago"] == "credito":
            abonos = abonos.none()
        elif datos["metodo_pago"]:
            abonos = abonos.filter(metodo_pago=datos["metodo_pago"])
        contexto["abonos"] = fiados.resumen_abonos(
            abonos, fiados.cuentas_auditadas(CuentaPorCobrar.objects.all())
        )
    return 200


@never_cache
@permiso_requerido(PERMISO_ESTADISTICAS, administrativo=True)
@permiso_requerido(PERMISO_VENTAS)
@require_safe
def estadisticas(request):
    hoy = timezone.localdate(timezone=SANTIAGO)
    contexto = {"max_dias": MAX_DIAS, "fecha_final_maxima": FECHA_FINAL_MAXIMA}
    try:
        estado = contexto_estadisticas(request, hoy, contexto)
    except DatabaseError:
        logger.exception("Error al consultar estadísticas administrativas")
        contexto = {"error_consulta": True}
        estado = 503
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
