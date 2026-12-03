from django import template
from django.conf import settings

from ..preferencias_operativas import CLAVE_BIENVENIDA
from ..soporte_opciones import RUTAS_MODULO

register = template.Library()

SECCIONES = {
    "soporte_admin": ("Mesa de ayuda", ("soporte_admin", "soporte_detalle_admin")),
    "soporte": ("Ayuda de STOCKEX", ("soporte_",)),
    "inicio": ("Inicio", ("inicio",)),
    "estadisticas": ("Inteligencia comercial", ("estadisticas",)),
    "pos": ("Punto de venta", ("punto_venta",)),
    "ventas": ("Historial de ventas", ("listar_ventas", "detalle_venta")),
    "caja": ("Caja", ("caja_",)),
    "fiados": ("Fiados", ("fiados_",)),
    "productos": (
        "Productos",
        (
            "productos",
            "consultar_producto",
            "agregar_producto",
            "editar_producto",
            "eliminar_producto",
            "detalle_producto",
            "importar_productos_excel",
            "historial_precios",
            "imprimir_etiquetas",
            "imprimir_lista_precios",
        ),
    ),
    "clientes": (
        "Clientes",
        (
            "listar_clientes",
            "crear_cliente",
            "detalle_cliente",
            "editar_cliente",
            "eliminar_cliente",
            "posibles_duplicados",
            "comparar_clientes",
            "consolidar_cliente",
        ),
    ),
    "movimientos": (
        "Movimientos de stock",
        ("listar_movimientos", "registrar_movimiento_stock"),
    ),
    "almacenes": ("Almacenes", ("almacen", "transferencia")),
    "compras": (
        "Órdenes de compra",
        ("listar_ordenes_compra", "orden_compra", "recibir_mercancia"),
    ),
    "cotizaciones": ("Cotizaciones", ("cotizacion",)),
    "proveedores": ("Proveedores", ("gestionar_proveedores",)),
    "facturas": ("Facturas", ("factura",)),
    "reportes": (
        "Reportes programados",
        (
            "reportes_avanzados",
            "graficos_ventas",
            "reporte_programado",
            "listar_reportes_programados",
        ),
    ),
    "ajustes": ("Ajustes de inventario", ("ajuste",)),
    "devoluciones": ("Devoluciones", ("devolucion",)),
    "exportaciones": (
        "Exportación avanzada",
        ("exportacion_avanzada", "exportar_datos_avanzado"),
    ),
    "auditoria": (
        "Registros de auditoría",
        ("listar_logs", "detalle_log", "exportar_logs"),
    ),
    "mantenimiento": (
        "Mantenimiento financiero",
        ("mantenimiento_financiero", "limpieza_"),
    ),
    "notificaciones": ("Notificaciones", ("centro_notificaciones",)),
    "dashboard": ("Dashboard", ("dashboard",)),
    "usuarios": (
        "Usuarios",
        (
            "listar_usuarios",
            "crear_usuario",
            "editar_usuario",
            "resetear_password",
            "eliminar_usuario",
        ),
    ),
    "categorias": ("Categorías", ("gestionar_categorias", "editar_categoria_ajax")),
    "backups": ("Copias de seguridad", ("backup",)),
    "favoritos": ("Mis favoritos", ("mis_favoritos",)),
}


GRUPOS = {
    "gestion": {"productos", "categorias", "clientes", "usuarios"},
    "inventario": {"almacenes", "movimientos", "ajustes"},
    "comercial": {"proveedores", "facturas", "compras", "devoluciones"},
    "avanzada": {"reportes", "exportaciones", "auditoria", "backups", "mantenimiento"},
}


@register.simple_tag
def seccion_stockex(resolver_match, es_administrador=False):
    ruta = getattr(resolver_match, "url_name", "") or ""
    for clave, (titulo, nombres) in SECCIONES.items():
        if any(nombre in ruta for nombre in nombres):
            if clave == "ventas" and not es_administrador:
                titulo = "Mis ventas"
            grupo = next(
                (grupo for grupo, claves in GRUPOS.items() if clave in claves), ""
            )
            return {
                "clave": clave,
                "titulo": titulo,
                "ruta": ruta,
                "grupo": grupo,
                "modulo_soporte": clave if clave in RUTAS_MODULO else "",
            }
    return {"clave": "", "titulo": "STOCKEX", "ruta": ruta}


@register.simple_tag
def bienvenida_stockex(request):
    if getattr(request, "method", None) != "GET" or not request.user.is_authenticated:
        return None
    bienvenida = request.session.get(CLAVE_BIENVENIDA)
    if (
        bienvenida
        and bienvenida["usuario"] == request.user.pk
        and bienvenida["ruta"] == request.path
    ):
        request.session.pop(CLAVE_BIENVENIDA)
        return bienvenida
    return None


@register.simple_tag
def referencia_sesion_web(request):
    from inventario.sesion_web import referencia_sesion

    return referencia_sesion(request)


@register.simple_tag
def clave_recuperacion_web(usuario):
    from django.utils.crypto import salted_hmac

    return salted_hmac(
        "stockex.recuperacion-web.v1",
        f"{usuario.pk}:{usuario.date_joined.isoformat()}",
        algorithm="sha256",
    ).hexdigest()


@register.simple_tag
def correo_documentos_activo():
    return settings.CORREO_CIERRE.documentos_habilitados
