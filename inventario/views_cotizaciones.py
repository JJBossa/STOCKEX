import logging
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.db.models import Count, Q, Sum
from django.http import FileResponse, JsonResponse, QueryDict
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods, require_safe

from . import cotizaciones
from .access import operaciones_financieras_suspendidas, permiso_requerido
from .busqueda_clientes import clientes_pos
from .cotizaciones_pdf import generar_pdf
from .filtros_fechas import RangoFechas
from .historial_ventas import SANTIAGO
from .models import Cotizacion
from .peticion_financiera import ErrorJSON, comprobar_cuenta, leer_json, uuid_v4
from .utils import es_administrador

logger = logging.getLogger(__name__)
PERMISO_VER = "inventario.view_cotizacion"


class FiltrosCotizacion(RangoFechas):
    estado = forms.ChoiceField(required=False, choices=Cotizacion.ESTADO_CHOICES)
    numero_cotizacion = forms.CharField(required=False, max_length=50)
    cliente = forms.CharField(required=False, max_length=200)


def parametros_cotizaciones(consulta, *, pagina=None):
    """Conserva filtros de cotizaciones en una ruta interna conocida."""
    filtro = FiltrosCotizacion(consulta)
    parametros = QueryDict(mutable=True)
    filtro.is_valid()
    for campo, valor in filtro.cleaned_data.items():
        if valor:
            parametros[campo] = (
                valor.isoformat() if campo.startswith("fecha_") else valor
            )
    pagina = str(pagina) if pagina is not None else consulta.get("page", "")
    if pagina.isascii() and pagina.isdecimal() and 0 < len(pagina) <= 9:
        parametros["page"] = pagina
    return parametros


def url_cotizaciones(ruta, parametros, *args):
    destino = reverse(ruta, args=args)
    return f"{destino}?{parametros.urlencode()}" if parametros else destino


@permiso_requerido("inventario.add_cotizacion")
@require_http_methods(["GET", "HEAD", "POST"])
def crear_cotizacion(request):
    if not request.user.has_perms(cotizaciones.PERMISOS_CREAR):
        raise PermissionDenied
    puede_listar = request.user.has_perm(PERMISO_VER)
    filtros = parametros_cotizaciones(request.GET)
    regreso = url_cotizaciones("listar_cotizaciones", filtros) if puede_listar else ""
    if request.method != "POST":
        origen = "inicio" if request.GET.get("desde") == "inicio" else ""
        cancelar = reverse(origen) if origen else regreso
        hoy = timezone.localdate(timezone=SANTIAGO)
        return render(
            request,
            "inventario/crear_cotizacion.html",
            {
                "regreso": regreso,
                "cancelar": cancelar,
                "url_guardar": url_cotizaciones("crear_cotizacion", filtros),
                "fecha_minima": hoy,
                "fecha_vencimiento_default": hoy + timedelta(days=7),
                "max_lineas": cotizaciones.MAX_LINEAS,
                "max_cantidad": cotizaciones.MAX_CANTIDAD,
                "max_subtotal_linea": cotizaciones.MAX_SUBTOTAL_LINEA,
            },
        )

    if request.headers.get("X-Stockex-Account") != str(request.user.pk):
        raise PermissionDenied
    try:
        clave = uuid_v4(request.headers.get("Idempotency-Key"))
    except ValueError:
        return JsonResponse(
            {"error": "Falta una clave válida de solicitud."}, status=400
        )
    try:
        datos, cantidades = cotizaciones.interpretar(leer_json(request))
        guardada, repetida = cotizaciones.registrar(
            request.user, clave, datos, cantidades
        )
    except ErrorJSON as error:
        return JsonResponse(
            {"error": "Comprueba el formato de la solicitud."}, status=error.estado
        )
    except cotizaciones.ErrorCotizacion as error:
        return JsonResponse({"error": error.mensaje}, status=error.estado)
    except DatabaseError:
        logger.exception("No fue posible confirmar la cotización.")
        return JsonResponse(
            {"error": "Intenta recuperar la cotización con el mismo envío."}, status=503
        )

    resultado = {
        "success": True,
        "cotizacion_id": guardada.pk,
        "numero_cotizacion": guardada.numero_cotizacion,
        "total": int(guardada.total),
        "repetida": repetida,
        "detalle": (
            reverse("detalle_cotizacion", args=[guardada.pk]) if puede_listar else None
        ),
    }
    if regreso and request.headers.get("X-Stockex-Cotizacion-Listado") == "1":
        detalle = url_cotizaciones("detalle_cotizacion", filtros, guardada.pk)
        messages.success(
            request,
            format_html(
                'Cotización {} {}. <a class="alert-link" href="{}">Ver cotización</a>',
                guardada.numero_cotizacion,
                "recuperada" if repetida else "guardada correctamente",
                detalle,
            ),
        )
        resultado["listado"] = regreso
    return JsonResponse(resultado, status=200 if repetida else 201)


@permiso_requerido("inventario.add_cotizacion")
@require_safe
def buscar_clientes_cotizacion(request):
    if not request.user.has_perms(cotizaciones.PERMISOS_CREAR):
        raise PermissionDenied
    comprobar_cuenta(request)
    consulta = request.GET.get("q", "").strip()
    if len(consulta) > 100 or "\x00" in consulta:
        return JsonResponse({"error": "Consulta inválida."}, status=400)
    clientes = clientes_pos(consulta) if len(consulta) >= 2 else []
    return JsonResponse({"clientes": clientes})


@permiso_requerido(PERMISO_VER)
@require_safe
def listar_cotizaciones(request):
    filas = cotizaciones.visibles(request.user)
    filtro = FiltrosCotizacion(request.GET)
    if filtro.is_valid():
        datos = filtro.cleaned_data
        estado = datos["estado"]
        expirada = Q(
            estado__in=("pendiente", "aprobada"),
            fecha_vencimiento__lt=timezone.localdate(timezone=SANTIAGO),
        )
        if estado == "vencida":
            filas = filas.filter(Q(estado="vencida") | expirada)
        elif estado:
            filas = filas.filter(estado=estado).exclude(expirada)
        filas = filtro.filtrar(filas, "fecha_creacion")
        if datos["numero_cotizacion"]:
            filas = filas.filter(
                numero_cotizacion__icontains=datos["numero_cotizacion"]
            )
        if datos["cliente"]:
            filas = filas.filter(cliente_nombre__icontains=datos["cliente"])
    else:
        filas = filas.none()
    totales = filas.aggregate(importe=Sum("total", default=0), cantidad=Count("pk"))
    resultados = (
        filas.select_related("usuario")
        .annotate(cantidad_productos=Count("items"))
        .order_by("-fecha_creacion", "-pk")
    )
    paginador = Paginator(resultados, 30)
    paginador.count = totales["cantidad"]
    pagina = paginador.get_page(request.GET.get("page"))
    parametros = parametros_cotizaciones(request.GET, pagina=pagina.number)
    consulta = parametros.copy()
    consulta.pop("page", None)
    return render(
        request,
        "inventario/listar_cotizaciones.html",
        {
            "cotizaciones": pagina,
            "filtro": filtro,
            "total_cotizado": totales["importe"],
            "consulta": consulta.urlencode(),
            "filtros_actuales": "?" + parametros.urlencode(),
            "url_crear": url_cotizaciones("crear_cotizacion", parametros),
            "es_admin": es_administrador(request.user),
        },
    )


@permiso_requerido(PERMISO_VER)
@require_safe
def detalle_cotizacion(request, cotizacion_id):
    guardada = get_object_or_404(
        cotizaciones.visibles(request.user).select_related("usuario"), pk=cotizacion_id
    )
    return render(
        request,
        "inventario/detalle_cotizacion.html",
        {
            "cotizacion": guardada,
            "items": guardada.items.all(),
            "regreso": url_cotizaciones(
                "listar_cotizaciones", parametros_cotizaciones(request.GET)
            ),
        },
    )


@permiso_requerido(PERMISO_VER)
@require_safe
def imprimir_cotizacion(request, cotizacion_id):
    guardada = get_object_or_404(
        cotizaciones.visibles(request.user).select_related("usuario"), pk=cotizacion_id
    )
    tipo = request.GET.get("tipo", "termica")
    if tipo not in {"a4", "termica"}:
        return JsonResponse(
            {"error": "Formato de cotización no disponible."}, status=400
        )
    return FileResponse(
        generar_pdf(guardada, termica=tipo == "termica"),
        filename=f"cotizacion_{tipo}_{guardada.pk}.pdf",
        as_attachment=request.GET.get("descargar") == "1",
        content_type="application/pdf",
    )


@permiso_requerido("inventario.view_venta")
def convertir_cotizacion_en_venta(request, cotizacion_id):
    return operaciones_financieras_suspendidas()
