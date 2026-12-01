"""
Vistas para sistema de notificaciones en tiempo real
"""
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from django.utils.http import url_has_allowed_host_and_scheme
from django.db.models import Q, Count, F
from django.utils import timezone
from datetime import timedelta
from .models import NotificacionUsuario, CuentaPorCobrar, OrdenCompra, Producto
from .utils import es_administrador, logger
from .soporte_opciones import ADMINISTRAR, PROPIAS


def notificaciones_visibles(usuario):
    notificaciones = NotificacionUsuario.objects.filter(usuario=usuario)
    if not usuario.has_perm("inventario.view_cuentaporcobrar"):
        notificaciones = notificaciones.exclude(tipo="cuenta_vencida")
    es_admin = es_administrador(usuario)
    if not es_admin or not usuario.has_perm("inventario.view_ordencompra"):
        notificaciones = notificaciones.exclude(tipo="orden_pendiente")
    if not es_admin or not usuario.has_perm(f"inventario.{ADMINISTRAR}"):
        notificaciones = notificaciones.exclude(tipo="soporte_admin")
    if not usuario.has_perm(f"inventario.{PROPIAS}"):
        notificaciones = notificaciones.exclude(tipo="soporte_propio")
    return notificaciones


@login_required
def centro_notificaciones(request):
    """Centro de notificaciones del usuario"""
    notificaciones = notificaciones_visibles(request.user)
    no_leidas = notificaciones.filter(leida=False).count()
    
    context = {
        'notificaciones': notificaciones.order_by('-fecha', 'leida')[:50],
        'no_leidas': no_leidas,
        'es_admin': es_administrador(request.user)
    }
    
    return render(request, 'inventario/centro_notificaciones.html', context)

@login_required
@require_POST
def marcar_notificacion_leida(request, notificacion_id):
    """Marca una notificación como leída"""
    notificaciones = notificaciones_visibles(request.user)
    if not notificaciones.filter(pk=notificacion_id).update(leida=True):
        return JsonResponse({"error": "Notificación no encontrada"}, status=404)
    return JsonResponse(
        {"success": True, "total": notificaciones.filter(leida=False).count()}
    )


@login_required
@require_POST
def marcar_todas_leidas(request):
    """Marca todas las notificaciones visibles de la cuenta como leídas."""
    pendientes = notificaciones_visibles(request.user).filter(leida=False)
    pendientes.update(leida=True)
    return JsonResponse({"success": True, "total": pendientes.count()})


def _entrada_panel(notificacion):
    url = notificacion.url_relacionada or ""
    autorizada = (
        url.startswith("/")
        and not url.startswith("//")
        and url_has_allowed_host_and_scheme(url, allowed_hosts=set())
    )
    return {
        "id": notificacion.pk,
        "titulo": (
            "Actualización de la mesa de ayuda"
            if notificacion.tipo in ("soporte_admin", "soporte_propio")
            else notificacion.titulo
        ),
        "fecha": notificacion.fecha.isoformat(),
        "leida": notificacion.leida,
        "url": url if autorizada else "",
    }


@login_required
@require_safe
@never_cache
def obtener_notificaciones_api(request):
    """Conserva la respuesta histórica y sirve el contador y panel bajo demanda."""
    visibles = notificaciones_visibles(request.user)
    pendientes = visibles.filter(leida=False)
    vista = request.GET.get("vista")
    if vista == "contador":
        return JsonResponse({"total": pendientes.count()})
    if vista == "panel":
        recientes = visibles.only(
            "id", "tipo", "titulo", "fecha", "leida", "url_relacionada"
        )
        return JsonResponse(
            {
                "total": pendientes.count(),
                "notificaciones": [
                    _entrada_panel(n) for n in recientes.order_by("-fecha", "-pk")[:5]
                ],
            }
        )
    datos = [
        {
            "id": n.id,
            "tipo": n.tipo,
            "titulo": n.titulo,
            "mensaje": n.mensaje,
            "fecha": n.fecha.isoformat(),
            "url": n.url_relacionada or "",
        }
        for n in pendientes.order_by("-fecha")[:10]
    ]
    return JsonResponse({"notificaciones": datos, "total": pendientes.count()})


def crear_notificaciones_automaticas():
    """Crea notificaciones automáticas para eventos del sistema"""
    from django.contrib.auth.models import User

    admins = User.objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(groups__name='Administrador')
    ).distinct()
    admins_cuentas = [u for u in admins if u.has_perm('inventario.view_cuentaporcobrar')]
    
    # Notificaciones de cuentas por cobrar vencidas
    cuentas_vencidas = CuentaPorCobrar.objects.filter(
        estado__in=['pendiente', 'parcial'],
        fecha_vencimiento__lt=timezone.now().date()
    )
    
    for cuenta in cuentas_vencidas:
        if cuenta.cliente:
            for admin in admins_cuentas:
                NotificacionUsuario.objects.get_or_create(
                    usuario=admin,
                    tipo='cuenta_vencida',
                    titulo=f'Cuenta por Cobrar Vencida',
                    mensaje=f'La cuenta #{cuenta.id} del cliente {cuenta.cliente.nombre} está vencida',
                    url_relacionada=f'/cuentas-cobrar/{cuenta.id}/',
                    defaults={
                        'leida': False,
                        'datos_adicionales': {'cuenta_id': cuenta.id}
                    }
                )
    
    # Notificaciones de stock bajo
    productos_bajo_stock = Producto.objects.filter(
        activo=True,
        stock__lte=F('stock_minimo'),
        stock__gt=0
    )
    
    for producto in productos_bajo_stock:
        for admin in admins:
            NotificacionUsuario.objects.get_or_create(
                usuario=admin,
                tipo='stock_bajo',
                titulo=f'Stock Bajo: {producto.nombre}',
                mensaje=f'El producto {producto.nombre} tiene stock bajo ({producto.stock} unidades)',
                url_relacionada=f'/producto/{producto.id}/',
                defaults={
                    'leida': False,
                    'datos_adicionales': {'producto_id': producto.id}
                }
            )
    
    # Notificaciones de órdenes de compra pendientes
    ordenes_pendientes = OrdenCompra.objects.filter(
        estado__in=['pendiente', 'parcial']
    )
    
    for orden in ordenes_pendientes:
        for admin in admins:
            NotificacionUsuario.objects.get_or_create(
                usuario=admin,
                tipo='orden_pendiente',
                titulo=f'Orden de Compra Pendiente',
                mensaje=f'La orden #{orden.numero_orden} está pendiente',
                url_relacionada=f'/compras/{orden.id}/',
                defaults={
                    'leida': False,
                    'datos_adicionales': {'orden_id': orden.id}
                }
            )
