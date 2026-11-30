"""
Vistas para gestión de compras (órdenes de compra)
"""

from django.core.exceptions import PermissionDenied
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.core.paginator import Paginator
from .access import operaciones_financieras_suspendidas, permiso_requerido
from .models import OrdenCompra, Proveedor
from .utils import es_administrador


@permiso_requerido("inventario.view_ordencompra", administrativo=True)
def listar_ordenes_compra(request):
    """Lista todas las órdenes de compra"""
    ordenes = OrdenCompra.objects.all().select_related("proveedor", "usuario")

    # Filtros
    estado = request.GET.get("estado", "")
    if estado:
        ordenes = ordenes.filter(estado=estado)

    proveedor_id = request.GET.get("proveedor", "")
    if proveedor_id.isascii() and proveedor_id.isdecimal() and len(proveedor_id) <= 10:
        ordenes = ordenes.filter(proveedor_id=proveedor_id)

    # Búsqueda
    query = request.GET.get("q", "").strip()
    if query:
        ordenes = ordenes.filter(
            Q(numero_orden__icontains=query) | Q(proveedor__nombre__icontains=query)
        )

    # Ordenamiento
    orden = request.GET.get("orden", "-fecha_creacion")
    if orden not in {
        "fecha_orden",
        "-fecha_orden",
        "fecha_creacion",
        "-fecha_creacion",
        "total",
        "-total",
    }:
        orden = "-fecha_creacion"
    ordenes = ordenes.order_by(orden, "-pk")

    # Paginación
    paginator = Paginator(ordenes, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    proveedores = Proveedor.objects.all().order_by("nombre")

    context = {
        "ordenes": page_obj,
        "query": query,
        "estado": estado,
        "proveedor_id": proveedor_id,
        "proveedores": proveedores,
        "es_admin": es_administrador(request.user),
    }

    return render(request, "inventario/listar_ordenes_compra.html", context)


@login_required
def crear_orden_compra(request):
    """Crear una nueva orden de compra"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para realizar esta acción.")
        return redirect("listar_ordenes_compra")
    if not request.user.has_perm("inventario.view_ordencompra"):
        raise PermissionDenied

    return acceso_compra_suspendido(request)


@permiso_requerido("inventario.view_ordencompra", administrativo=True)
def detalle_orden_compra(request, orden_id):
    """Detalle de una orden de compra"""
    orden = get_object_or_404(
        OrdenCompra.objects.select_related("proveedor", "usuario"), id=orden_id
    )
    items = orden.items.all().select_related("producto")
    recepciones = orden.recepciones.all().select_related("almacen", "usuario")

    context = {
        "orden": orden,
        "items": items,
        "recepciones": recepciones,
        "es_admin": es_administrador(request.user),
    }

    return render(request, "inventario/detalle_orden_compra.html", context)


@login_required
def recibir_mercancia(request, orden_id):
    """Recibir mercancía de una orden de compra"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para realizar esta acción.")
        return redirect("listar_ordenes_compra")
    if not request.user.has_perm("inventario.view_ordencompra"):
        raise PermissionDenied

    get_object_or_404(OrdenCompra, id=orden_id)
    return acceso_compra_suspendido(request)


def acceso_compra_suspendido(request):
    if request.method == "POST":
        return operaciones_financieras_suspendidas()
    return render(request, "inventario/compras_suspendidas.html")
