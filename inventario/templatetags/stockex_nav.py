from django import template

register = template.Library()

SECCIONES = {
    "inicio": ("Inicio", ("inicio",)),
    "pos": ("Punto de venta", ("punto_venta",)),
    "ventas": ("Historial de ventas", ("listar_ventas", "detalle_venta")),
    "caja": ("Caja", ("caja_",)),
    "fiados": ("Fiados", ("fiados_",)),
    "productos": (
        "Productos",
        (
            "agregar_producto",
            "editar_producto",
            "eliminar_producto",
            "detalle_producto",
            "importar_productos_excel",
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
        ),
    ),
    "movimientos": (
        "Movimientos",
        ("listar_movimientos", "registrar_movimiento_stock"),
    ),
    "almacenes": ("Almacenes", ("almacen", "transferencia")),
    "compras": (
        "Compras",
        ("listar_ordenes_compra", "orden_compra", "recibir_mercancia"),
    ),
    "cotizaciones": ("Cotizaciones", ("cotizacion",)),
    "proveedores": ("Proveedores", ("gestionar_proveedores",)),
    "facturas": ("Facturas", ("factura",)),
    "reportes": (
        "Reportes",
        (
            "reportes_avanzados",
            "graficos_ventas",
            "reporte_programado",
            "listar_reportes_programados",
        ),
    ),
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
    "categorias": ("Categorías", ("gestionar_categorias",)),
    "backups": ("Copias de seguridad", ("gestionar_backups",)),
    "favoritos": ("Mis favoritos", ("mis_favoritos",)),
}


@register.simple_tag
def seccion_stockex(resolver_match):
    ruta = getattr(resolver_match, "url_name", "") or ""
    for clave, (titulo, nombres) in SECCIONES.items():
        if any(nombre in ruta for nombre in nombres):
            return {"clave": clave, "titulo": titulo, "ruta": ruta}
    return {"clave": "", "titulo": "STOCKEX", "ruta": ruta}
