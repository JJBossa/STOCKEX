from urllib.parse import urlsplit

from django.urls import Resolver404, resolve, reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .access import PERMISO_ESTADISTICAS, ventas_visibles
from .models import PreferenciasOperativas
from .utils import es_administrador

PANTALLAS = {
    "inicio": (),
    "punto_venta": ("inventario.registrar_venta",),
    "productos": ("inventario.view_producto",),
    "listar_ventas": ("inventario.view_venta",),
}
DESTINOS_NEXT = {
    **PANTALLAS,
    "consultar_producto": ("inventario.view_producto",),
    "caja_gestion": ("inventario.consultar_caja", "inventario.abrir_caja"),
    "caja_supervision": ("inventario.supervisar_cajas",),
    "caja_supervision_detalle": ("inventario.supervisar_cajas",),
    "caja_historial": ("inventario.consultar_cierres_caja",),
    "caja_historial_detalle": ("inventario.consultar_cierres_caja",),
    "fiados_panel": ("inventario.consultar_cuentas_por_cobrar",),
    "fiados_cliente_html": ("inventario.consultar_cuentas_por_cobrar",),
    "fiados_cuenta_html": ("inventario.consultar_cuentas_por_cobrar",),
    "listar_usuarios": ("auth.view_user",),
    "dashboard_usuario": (),
    "mis_favoritos": (),
    "detalle_producto": (),
}
DESTINOS_ADMIN = {"gestionar_categorias"}
RUTAS_ESTADISTICAS = {
    "estadisticas",
    "dashboard",
    "reportes_avanzados",
    "graficos_ventas",
}
CLAVE_BIENVENIDA = "bienvenida_operativa"


def tiene_acceso(usuario, permisos):
    return not permisos or any(usuario.has_perm(permiso) for permiso in permisos)


def pantalla_permitida(usuario, pantalla):
    return pantalla in PANTALLAS and tiene_acceso(usuario, PANTALLAS[pantalla])


def destino_siguiente(request, usuario, siguiente):
    if (
        not siguiente
        or "\\" in siguiente
        or not url_has_allowed_host_and_scheme(
            siguiente,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        )
    ):
        return None
    try:
        url = urlsplit(siguiente)
        if not url.path.startswith("/") or url.path.startswith("//"):
            return None
        ruta = resolve(url.path)
    except (Resolver404, ValueError):
        return None
    nombre = ruta.url_name
    if ruta.namespace == "admin":
        permitido = usuario.is_staff and bool(
            getattr(ruta.func, "admin_site", None) or nombre == "index"
        )
    elif nombre in RUTAS_ESTADISTICAS:
        permitido = es_administrador(usuario) and usuario.has_perms(
            (PERMISO_ESTADISTICAS, "inventario.view_venta")
        )
        url = url._replace(path=reverse("estadisticas"))
    elif nombre in DESTINOS_ADMIN:
        permitido = es_administrador(usuario)
    elif nombre == "detalle_venta":
        permitido = ventas_visibles(usuario).filter(pk=ruta.kwargs["venta_id"]).exists()
    else:
        permitido = nombre in DESTINOS_NEXT and tiene_acceso(
            usuario, DESTINOS_NEXT[nombre]
        )
    if permitido:
        return url._replace(scheme="", netloc="").geturl()
    return None


def saludo_predeterminado(usuario):
    nombre = usuario.first_name.strip() or usuario.get_username()
    return f"Te damos la bienvenida, {nombre}"


def destino_al_entrar(request, usuario, siguiente):
    preferencias = getattr(usuario, "preferencias_operativas", None)
    pantalla = (
        preferencias.pantalla_inicial
        if preferencias
        else PreferenciasOperativas.Pantalla.INICIO
    )
    destino = destino_siguiente(request, usuario, siguiente)
    if destino is None:
        destino = reverse(
            pantalla if pantalla_permitida(usuario, pantalla) else "inicio"
        )
    if preferencias and preferencias.loader_habilitado:
        request.session[CLAVE_BIENVENIDA] = {
            "usuario": usuario.pk,
            "ruta": urlsplit(destino).path,
            "mensaje": preferencias.mensaje_bienvenida
            or saludo_predeterminado(usuario),
        }
    else:
        request.session.pop(CLAVE_BIENVENIDA, None)
    return destino
