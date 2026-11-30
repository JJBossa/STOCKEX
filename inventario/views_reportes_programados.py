"""
Vistas para reportes programados por email
"""

import logging

from django.core.exceptions import PermissionDenied
from django.db import DatabaseError
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.core.paginator import Paginator
from .forms_reportes import FormularioReporte
from .models import ReporteProgramado
from .utils import es_administrador

logger = logging.getLogger(__name__)


@login_required
def listar_reportes_programados(request):
    """Lista todos los reportes programados"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para acceder a esta sección.")
        return redirect("inicio")
    if not request.user.has_perm("inventario.view_reporteprogramado"):
        raise PermissionDenied

    reportes = (
        ReporteProgramado.objects.all().select_related("creado_por").order_by("nombre")
    )

    # Filtros
    activo = request.GET.get("activo", "")
    tipo = request.GET.get("tipo", "")

    if activo == "si":
        reportes = reportes.filter(activo=True)
    elif activo == "no":
        reportes = reportes.filter(activo=False)

    if tipo:
        reportes = reportes.filter(tipo_reporte=tipo)

    # Paginación
    paginator = Paginator(reportes, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    context = {
        "page_obj": page_obj,
        "activo": activo,
        "tipo": tipo,
        "es_admin": True,
    }
    return render(request, "inventario/listar_reportes_programados.html", context)


@login_required
def crear_reporte_programado(request):
    """Crear un nuevo reporte programado"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para realizar esta acción.")
        return redirect("inicio")
    if not request.user.has_perm("inventario.add_reporteprogramado"):
        raise PermissionDenied

    return guardar_definicion(request)


@login_required
def detalle_reporte_programado(request, reporte_id):
    """Detalle de un reporte programado"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para acceder a esta sección.")
        return redirect("inicio")
    if not request.user.has_perm("inventario.view_reporteprogramado"):
        raise PermissionDenied

    reporte = get_object_or_404(
        ReporteProgramado.objects.select_related("creado_por"), id=reporte_id
    )

    context = {
        "reporte": reporte,
        "es_admin": True,
    }
    return render(request, "inventario/detalle_reporte_programado.html", context)


@login_required
def editar_reporte_programado(request, reporte_id):
    """Editar un reporte programado"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para realizar esta acción.")
        return redirect("inicio")
    if not request.user.has_perm("inventario.change_reporteprogramado"):
        raise PermissionDenied

    reporte = get_object_or_404(ReporteProgramado, id=reporte_id)

    return guardar_definicion(request, reporte)


def guardar_definicion(request, reporte=None):
    editando = reporte is not None
    formulario = FormularioReporte(
        request.POST if request.method == "POST" else None, instance=reporte
    )
    if formulario.is_valid():
        reporte = formulario.save(commit=False)
        if not editando:
            reporte.creado_por = request.user
        try:
            reporte.proximo_envio = reporte.calcular_proximo_envio()
        except ValueError:
            formulario.add_error(
                "dia_mes",
                "La próxima fecha estimada no existe. Elige otro día del mes.",
            )
        else:
            try:
                reporte.save()
            except DatabaseError:
                logger.exception(
                    "No se confirmó la escritura de la definición del reporte."
                )
                formulario.add_error(
                    None,
                    "No pudimos confirmar el guardado. Consulta el listado de reportes antes de reenviar.",
                )
            else:
                messages.success(request, "Definición del reporte guardada.")
                return redirect("detalle_reporte_programado", reporte_id=reporte.pk)

    plantilla = "editar_reporte_programado" if editando else "crear_reporte_programado"
    return render(
        request,
        f"inventario/{plantilla}.html",
        {"reporte": reporte, "formulario": formulario, "es_admin": True},
    )


@login_required
def eliminar_reporte_programado(request, reporte_id):
    """Eliminar un reporte programado"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para realizar esta acción.")
        return redirect("inicio")
    if not request.user.has_perm("inventario.delete_reporteprogramado"):
        raise PermissionDenied

    reporte = get_object_or_404(ReporteProgramado, id=reporte_id)

    if request.method == "POST":
        nombre = reporte.nombre
        reporte.delete()
        messages.success(
            request, f'Reporte programado "{nombre}" eliminado exitosamente.'
        )
        return redirect("listar_reportes_programados")

    context = {
        "reporte": reporte,
        "es_admin": True,
    }
    return render(request, "inventario/eliminar_reporte_programado.html", context)


@login_required
@require_POST
def ejecutar_reporte_ahora(request, reporte_id):
    """Ejecutar un reporte programado inmediatamente"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para realizar esta acción.")
        return redirect("inicio")
    if not request.user.has_perm("inventario.view_reporteprogramado"):
        raise PermissionDenied

    get_object_or_404(ReporteProgramado, id=reporte_id)
    return JsonResponse(
        {"error": "El envío de reportes programados está suspendido."}, status=423
    )
