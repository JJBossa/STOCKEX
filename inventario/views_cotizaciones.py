import logging
from datetime import timedelta

from django import forms
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.db.models import Q, Sum
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from . import cotizaciones
from .access import operaciones_financieras_suspendidas, permiso_requerido
from .busqueda_clientes import clientes_pos
from .cotizaciones_pdf import generar_pdf
from .models import Cotizacion
from .peticion_financiera import ErrorJSON, comprobar_cuenta, leer_json, uuid_v4
from .utils import es_administrador

logger = logging.getLogger(__name__)
PERMISO_VER = "inventario.view_cotizacion"


@permiso_requerido("inventario.add_cotizacion")
@require_http_methods(["GET", "HEAD", "POST"])
def crear_cotizacion(request):
    if not request.user.has_perms(cotizaciones.PERMISOS_CREAR):
        raise PermissionDenied
    if request.method != "POST":
        hoy = timezone.localdate()
        return render(
            request,
            "inventario/crear_cotizacion.html",
            {
                "fecha_minima": hoy,
                "fecha_vencimiento_default": hoy + timedelta(days=7),
                "max_lineas": cotizaciones.MAX_LINEAS,
                "max_cantidad": cotizaciones.MAX_CANTIDAD,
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
            reverse("detalle_cotizacion", args=[guardada.pk])
            if request.user.has_perm(PERMISO_VER)
            else None
        ),
    }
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


class FiltrosCotizacion(forms.Form):
    estado = forms.ChoiceField(required=False, choices=Cotizacion.ESTADO_CHOICES)
    fecha_desde = forms.DateField(required=False, input_formats=["%Y-%m-%d"])
    fecha_hasta = forms.DateField(required=False, input_formats=["%Y-%m-%d"])
    numero_cotizacion = forms.CharField(required=False, max_length=50)
    cliente = forms.CharField(required=False, max_length=200)

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("fecha_desde"), datos.get("fecha_hasta")
        if desde and hasta and desde > hasta:
            raise forms.ValidationError(
                "La fecha final debe ser igual o posterior a la inicial."
            )
        return datos


@permiso_requerido(PERMISO_VER)
@require_safe
def listar_cotizaciones(request):
    filas = (
        cotizaciones.visibles(request.user)
        .select_related("usuario")
        .prefetch_related("items")
        .order_by("-fecha_creacion", "-pk")
    )
    filtro = FiltrosCotizacion(request.GET)
    if filtro.is_valid():
        datos = filtro.cleaned_data
        estado = datos["estado"]
        expirada = Q(
            estado__in=("pendiente", "aprobada"),
            fecha_vencimiento__lt=timezone.localdate(),
        )
        if estado == "vencida":
            filas = filas.filter(Q(estado="vencida") | expirada)
        elif estado:
            filas = filas.filter(estado=estado).exclude(expirada)
        if datos["fecha_desde"]:
            filas = filas.filter(fecha_creacion__date__gte=datos["fecha_desde"])
        if datos["fecha_hasta"]:
            filas = filas.filter(fecha_creacion__date__lte=datos["fecha_hasta"])
        if datos["numero_cotizacion"]:
            filas = filas.filter(
                numero_cotizacion__icontains=datos["numero_cotizacion"]
            )
        if datos["cliente"]:
            filas = filas.filter(cliente_nombre__icontains=datos["cliente"])
    else:
        filas = filas.none()
    total = filas.aggregate(importe=Sum("total", default=0))["importe"]
    pagina = Paginator(filas, 30).get_page(request.GET.get("page"))
    consulta = request.GET.copy()
    consulta.pop("page", None)
    return render(
        request,
        "inventario/listar_cotizaciones.html",
        {
            "cotizaciones": pagina,
            "filtro": filtro,
            "total_cotizado": total,
            "consulta": consulta.urlencode(),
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
        {"cotizacion": guardada, "items": guardada.items.all()},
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
