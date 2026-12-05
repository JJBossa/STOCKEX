"""
Vistas para sistema de notificaciones en tiempo real
"""

from django.shortcuts import get_object_or_404, render
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, QueryDict
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import Resolver404, resolve, reverse
from django.db.models import Q, F
from django.utils import timezone
from django.utils.html import format_html
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit
from .models import NotificacionUsuario, CuentaPorCobrar, OrdenCompra, Producto
from .models_soporte import IncidenciaSoporte
from .utils import es_administrador
from .soporte_opciones import ADMINISTRAR, PROPIAS

DESTINOS_NOTIFICACIONES = frozenset(
    {
        "inicio",
        "dashboard",
        "dashboard_usuario",
        "productos",
        "fiados_panel",
        "listar_cuentas_cobrar",
        "listar_ordenes_compra",
        "listar_ventas",
        "listar_cotizaciones",
        "caja_gestion",
        "soporte_ayuda",
        "soporte_propios",
        "soporte_admin",
        "centro_notificaciones",
    }
)
PARAMETRO_APERTURA = "aviso_abierto"
MARCADOR_APERTURA = '<meta name="stockex-notificacion-abierta">'
OBJETOS_NOTIFICACIONES = {
    "consultar_producto": (Producto, "producto_id"),
    "detalle_producto": (Producto, "producto_id"),
    "fiados_cuenta_html": (CuentaPorCobrar, "cuenta_id"),
    "detalle_cuenta_cobrar": (CuentaPorCobrar, "cuenta_id"),
    "detalle_orden_compra": (OrdenCompra, "orden_id"),
    "soporte_detalle": (IncidenciaSoporte, "pk"),
    "soporte_detalle_admin": (IncidenciaSoporte, "pk"),
}


def _resolver_destino(url):
    if (
        not url.startswith("/")
        or url.startswith("//")
        or "\\" in url
        or any(ord(caracter) < 32 for caracter in url)
        or not url_has_allowed_host_and_scheme(url, allowed_hosts=set())
    ):
        return None
    ruta = unquote(urlsplit(url).path)
    if ruta.startswith("//") or "\\" in ruta:
        return None
    try:
        return resolve(ruta)
    except Resolver404:
        return None


def _destinos_notificaciones(notificaciones):
    por_modelo = {}
    for notificacion in notificaciones:
        url = notificacion.url_relacionada or ""
        ruta = _resolver_destino(url)
        notificacion.destino = ""
        if ruta is None:
            continue
        if ruta.url_name in DESTINOS_NOTIFICACIONES:
            notificacion.destino = url
        elif objeto := OBJETOS_NOTIFICACIONES.get(ruta.url_name):
            modelo, argumento = objeto
            por_modelo.setdefault(modelo, []).append(
                (notificacion, ruta.kwargs[argumento])
            )
    for modelo, entradas in por_modelo.items():
        # PostgreSQL admite hasta bigint en estos identificadores.
        ids = {pk for _, pk in entradas if not isinstance(pk, int) or pk <= 2**63 - 1}
        existentes = set(modelo.objects.filter(pk__in=ids).values_list("pk", flat=True))
        for notificacion, pk in entradas:
            if pk in existentes:
                notificacion.destino = notificacion.url_relacionada
    for notificacion in notificaciones:
        if not notificacion.destino:
            notificacion.enlace = reverse(
                "detalle_notificacion", args=[notificacion.pk]
            )
            continue
        url = urlsplit(notificacion.destino)
        parametros = [
            (clave, valor)
            for clave, valor in parse_qsl(url.query, keep_blank_values=True)
            if clave != PARAMETRO_APERTURA
        ]
        parametros.append((PARAMETRO_APERTURA, notificacion.pk))
        notificacion.enlace = url._replace(query=urlencode(parametros)).geturl()
    return notificaciones


@login_required
@require_safe
@never_cache
def detalle_notificacion(request, notificacion_id):
    notificacion = get_object_or_404(
        notificaciones_visibles(request.user), pk=notificacion_id
    )
    if not notificacion.leida:
        request.stockex_notificacion_abierta = notificacion.pk
    return render(
        request, "inventario/detalle_notificacion.html", {"notificacion": notificacion}
    )


def confirmar_destino_notificacion(get_response):
    """Identifica la apertura en el HTML autorizado y servido correctamente."""

    def responder(request):
        respuesta = get_response(request)
        identificador = request.GET.get(PARAMETRO_APERTURA)
        detalle = getattr(request, "stockex_notificacion_abierta", None)
        if (
            not (identificador or detalle)
            or request.method != "GET"
            or respuesta.status_code != 200
            or respuesta.streaming
            or not respuesta.get("Content-Type", "").startswith("text/html")
            or not request.user.is_authenticated
        ):
            return respuesta
        if identificador and identificador.isascii() and identificador.isdecimal():
            if len(identificador) > 19 or not 0 < int(identificador) <= 2**63 - 1:
                return respuesta
            notificacion = (
                notificaciones_visibles(request.user)
                .filter(pk=identificador, leida=False)
                .first()
            )
            if not notificacion:
                return respuesta
            _destinos_notificaciones([notificacion])
            url = urlsplit(notificacion.enlace)
            if unquote(url.path) != request.path or QueryDict(url.query) != request.GET:
                return respuesta
        elif detalle and not identificador:
            identificador = detalle
        else:
            return respuesta
        meta = format_html(
            '<meta name="stockex-notificacion-abierta" content="{}">',
            reverse("marcar_notificacion_leida", args=[identificador]),
        )
        respuesta.content = respuesta.content.replace(
            MARCADOR_APERTURA.encode(respuesta.charset),
            meta.encode(respuesta.charset),
            1,
        )
        return respuesta

    return responder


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
    recientes = _destinos_notificaciones(notificaciones.order_by("-fecha", "-pk")[:50])

    context = {
        "notificaciones": recientes,
        "no_leidas": no_leidas,
        "es_admin": es_administrador(request.user),
    }

    return render(request, "inventario/centro_notificaciones.html", context)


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
    return {
        "id": notificacion.pk,
        "titulo": (
            "Actualización de la mesa de ayuda"
            if notificacion.tipo in ("soporte_admin", "soporte_propio")
            else notificacion.titulo
        ),
        "fecha": notificacion.fecha.isoformat(),
        "leida": notificacion.leida,
        "url": notificacion.destino,
        "enlace": notificacion.enlace,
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
    if vista == "centro":
        lecturas = visibles.order_by("-fecha", "-pk").values_list("pk", "leida")[:50]
        return JsonResponse({"total": pendientes.count(), "lecturas": dict(lecturas)})
    if vista == "panel":
        recientes = visibles.only(
            "id", "tipo", "titulo", "fecha", "leida", "url_relacionada"
        ).order_by("-fecha", "-pk")[:5]
        return JsonResponse(
            {
                "total": pendientes.count(),
                "notificaciones": [
                    _entrada_panel(n) for n in _destinos_notificaciones(recientes)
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
            "url": n.destino,
        }
        for n in _destinos_notificaciones(pendientes.order_by("-fecha")[:10])
    ]
    return JsonResponse({"notificaciones": datos, "total": pendientes.count()})


def crear_notificaciones_automaticas():
    """Crea notificaciones automáticas para eventos del sistema"""
    from django.contrib.auth.models import User

    admins = (
        User.objects.filter(is_active=True)
        .filter(Q(is_superuser=True) | Q(groups__name="Administrador"))
        .distinct()
    )
    admins_cuentas = [
        u for u in admins if u.has_perm("inventario.view_cuentaporcobrar")
    ]

    # Notificaciones de cuentas por cobrar vencidas
    cuentas_vencidas = CuentaPorCobrar.objects.filter(
        estado__in=["pendiente", "parcial"], fecha_vencimiento__lt=timezone.now().date()
    )

    for cuenta in cuentas_vencidas:
        if cuenta.cliente:
            for admin in admins_cuentas:
                NotificacionUsuario.objects.get_or_create(
                    usuario=admin,
                    tipo="cuenta_vencida",
                    titulo="Cuenta por Cobrar Vencida",
                    mensaje=f"La cuenta #{cuenta.id} del cliente {cuenta.cliente.nombre} está vencida",
                    url_relacionada=f"/cuentas-cobrar/{cuenta.id}/",
                    defaults={
                        "leida": False,
                        "datos_adicionales": {"cuenta_id": cuenta.id},
                    },
                )

    # Notificaciones de stock bajo
    productos_bajo_stock = Producto.objects.filter(
        activo=True, stock__lte=F("stock_minimo"), stock__gt=0
    )

    for producto in productos_bajo_stock:
        for admin in admins:
            NotificacionUsuario.objects.get_or_create(
                usuario=admin,
                tipo="stock_bajo",
                titulo=f"Stock Bajo: {producto.nombre}",
                mensaje=f"El producto {producto.nombre} tiene stock bajo ({producto.stock} unidades)",
                url_relacionada=f"/producto/{producto.id}/",
                defaults={
                    "leida": False,
                    "datos_adicionales": {"producto_id": producto.id},
                },
            )

    # Notificaciones de órdenes de compra pendientes
    ordenes_pendientes = OrdenCompra.objects.filter(estado__in=["pendiente", "parcial"])

    for orden in ordenes_pendientes:
        for admin in admins:
            NotificacionUsuario.objects.get_or_create(
                usuario=admin,
                tipo="orden_pendiente",
                titulo="Orden de Compra Pendiente",
                mensaje=f"La orden #{orden.numero_orden} está pendiente",
                url_relacionada=f"/compras/{orden.id}/",
                defaults={"leida": False, "datos_adicionales": {"orden_id": orden.id}},
            )
