"""Atribución de importes y evidencia histórica mediante agregaciones acotadas."""

from django.db import connection
from django.db.models import Count, Exists, OuterRef, Window

from .models import Devolucion, ItemVenta, Producto, Venta

CATEGORIA_DESCONOCIDA = "desconocida"
SIN_CATEGORIA = "sin_categoria"
CATEGORIA_DESCONOCIDA_TEXTO = "Categoría histórica desconocida"
SIN_CATEGORIA_TEXTO = "Sin categoría"
SIN_PRODUCTO = "Ítems históricos sin producto identificable"


def consultas_productos(ventas, categoria, limite):
    """Devuelve cobertura total y agrupaciones. Ningún ítem sale de la base de datos."""
    categoria_id = ItemVenta._meta.get_field("categoria_historica_id").column
    categoria_nombre = ItemVenta._meta.get_field("categoria_historica_nombre").column
    consulta, parametros = (
        ventas.order_by()
        .values_list("id", "subtotal", "descuento", "total", "modalidad")
        .query.sql_with_params()
    )
    tabla_items = connection.ops.quote_name(ItemVenta._meta.db_table)
    tabla_devoluciones = connection.ops.quote_name(Devolucion._meta.db_table)
    seleccion, arg = filtro_categoria(categoria, categoria_id, categoria_nombre)
    # El subtotal conciliado es atribuible íntegramente cuando el descuento es cero.
    # Las devoluciones heredadas no dejaron un asiento de reembolso conciliable.
    sql = f"""
        WITH ventas AS ({consulta}),
        lineas AS (
            SELECT i.id, i.venta_id, i.producto_id, i.cantidad,
                   i.{categoria_id}, i.{categoria_nombre},
                   CAST(i.subtotal AS bigint) AS importe,
                   CASE WHEN i.cantidad BETWEEN 1 AND 1000000 AND
                             i.costo_unitario_historico BETWEEN 0 AND 9999999999 AND
                             i.costo_unitario_historico =
                                 CAST(i.costo_unitario_historico AS bigint)
                        THEN i.cantidad * CAST(i.costo_unitario_historico AS bigint)
                   END AS costo,
                   CASE WHEN i.cantidad BETWEEN 1 AND 1000000 AND
                             i.precio_unitario >= 0 AND
                             i.precio_unitario = CAST(i.precio_unitario AS bigint) AND
                             i.subtotal = i.cantidad * CAST(i.precio_unitario AS bigint)
                        THEN 0 ELSE 1 END AS linea_invalida
            FROM {tabla_items} i JOIN ventas v ON v.id = i.venta_id
            WHERE v.modalidad IS NULL OR v.modalidad <> 'rapida'
        ),
        por_venta AS (
            SELECT v.id, v.total, a.costo, a.incompletas,
                   CASE WHEN a.venta_id IS NOT NULL AND a.invalidas = 0 AND
                             v.total >= 0 AND v.descuento = 0 AND
                             v.total = v.subtotal AND v.subtotal = a.importe AND
                             d.venta_id IS NULL
                        THEN 1 ELSE 0 END AS atribuible
            FROM ventas v
            LEFT JOIN (
                SELECT venta_id, SUM(importe) AS importe, SUM(costo) AS costo,
                       COUNT(*) - COUNT(costo) AS incompletas,
                       SUM(linea_invalida) AS invalidas
                FROM lineas GROUP BY venta_id
            ) a ON a.venta_id = v.id
            LEFT JOIN (
                SELECT DISTINCT venta_id FROM {tabla_devoluciones} WHERE estado = 'procesada'
            ) d ON d.venta_id = v.id
        ),
        seleccion AS (
            SELECT l.id, l.producto_id, l.cantidad, l.importe, l.costo,
                   l.{categoria_id}, l.{categoria_nombre}, v.atribuible
            FROM lineas l JOIN por_venta v ON v.id = l.venta_id
            {seleccion}
        ),
        productos AS (
            SELECT l.producto_id AS clave,
                   MIN(l.id) AS muestra,
                   SUM(CASE WHEN l.cantidad > 0 THEN l.cantidad ELSE 0 END) AS unidades,
                   SUM(l.importe) FILTER (WHERE l.atribuible = 1) AS ingresos,
                   SUM(l.importe) FILTER (WHERE l.atribuible = 1 AND l.costo IS NOT NULL)
                       AS ingresos_con_costo,
                   SUM(l.costo) FILTER (WHERE l.atribuible = 1) AS costo
            FROM seleccion l
            GROUP BY l.producto_id
        ),
        categorias AS (
            SELECT l.{categoria_id} AS clave, l.{categoria_nombre} AS nombre,
                   SUM(l.cantidad) AS unidades, SUM(l.importe) AS ingresos
            FROM seleccion l
            WHERE l.atribuible = 1
            GROUP BY l.{categoria_id}, l.{categoria_nombre}
        ),
        por_unidades AS (
            SELECT * FROM productos WHERE clave IS NOT NULL
            ORDER BY unidades DESC, clave LIMIT %s
        ),
        por_ingresos AS (
            SELECT * FROM productos WHERE ingresos IS NOT NULL AND clave IS NOT NULL
            ORDER BY ingresos DESC, clave LIMIT %s
        ),
        por_utilidad AS (
            SELECT * FROM productos WHERE costo IS NOT NULL AND clave IS NOT NULL
            ORDER BY ingresos_con_costo - costo DESC, clave LIMIT %s
        ),
        categorias_principales AS (
            SELECT clave, nombre, unidades, ingresos,
                   SUM(ingresos) OVER () AS atribuido, COUNT(*) OVER () AS cantidad
            FROM categorias
            ORDER BY ingresos DESC, clave NULLS LAST, nombre NULLS LAST LIMIT %s
        ),
        resumen AS (
            SELECT COUNT(*) FILTER (WHERE incompletas = 0) AS completas,
                   COUNT(*) FILTER (WHERE atribuible = 1 AND incompletas = 0) AS analizables,
                   SUM(total) FILTER (WHERE atribuible = 1 AND incompletas = 0) AS ingreso_analizable,
                   SUM(costo) FILTER (WHERE atribuible = 1 AND incompletas = 0) AS costo_analizable,
                   COALESCE(SUM(total) FILTER (WHERE atribuible = 1), 0) AS atribuido
            FROM por_venta
        ),
        ranking AS (
            SELECT 'unidades' AS tipo, u.* FROM por_unidades u
            UNION ALL SELECT 'ingresos', i.* FROM por_ingresos i
            UNION ALL SELECT 'utilidad', g.* FROM por_utilidad g
        )
        SELECT 'cobertura', CAST(NULL AS bigint), NULL, completas, analizables,
               ingreso_analizable, costo_analizable
        FROM resumen
        UNION ALL
        SELECT 'atribuible', NULL, NULL, NULL, NULL, atribuido, NULL
        FROM resumen
        UNION ALL
        SELECT 'sin_producto', clave, NULL, unidades, ingresos, ingresos_con_costo, costo
        FROM productos WHERE clave IS NULL
        UNION ALL
        SELECT r.tipo, r.clave, i.nombre_producto, r.unidades, r.ingresos, r.ingresos_con_costo, r.costo
        FROM ranking r JOIN {tabla_items} i ON i.id = r.muestra
        UNION ALL
        SELECT 'categorias', clave, nombre, unidades, ingresos, atribuido, cantidad
        FROM categorias_principales
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, (*parametros, *arg, limite, limite, limite, limite))
        return cursor.fetchall()


def filtro_categoria(categoria, columna_id, columna_nombre):
    if categoria == CATEGORIA_DESCONOCIDA:
        return f"WHERE l.{columna_nombre} IS NULL", ()
    if categoria == SIN_CATEGORIA:
        return f"WHERE l.{columna_nombre} = ''", ()
    if categoria:
        return f"WHERE l.{columna_id} = %s", (int(categoria),)
    return "", ()


def productos_sin_detalle(ventas, categoria, limite):
    lineas = ItemVenta.objects.filter(
        venta_id__in=ventas.exclude(modalidad=Venta.Modalidad.RAPIDA).values("pk"),
        producto_id=OuterRef("pk"),
        cantidad__gt=0,
    )
    productos = Producto.objects.filter(activo=True).exclude(Exists(lineas))
    if categoria == CATEGORIA_DESCONOCIDA:
        return [], 0
    if categoria:
        productos = productos.filter(
            categoria_id=None if categoria == SIN_CATEGORIA else categoria
        )
    pagina = list(
        productos.annotate(total=Window(Count("pk")))
        .order_by("nombre", "pk")
        .values_list("pk", "nombre", "total")[:limite]
    )
    return [(pk, nombre) for pk, nombre, _ in pagina], pagina[0][2] if pagina else 0


def analizar_productos(ventas, vigente, categoria, limite, *, ver_catalogo):
    resultado = {
        "completas": 0,
        "cantidad_analizable": 0,
        "importe_analizable": 0,
        "costo": None,
        "atribuido_categoria": 0,
        "atribuido_total": 0,
        "opciones_categorias": {},
        "categorias_omitidas": 0,
        "sin_producto": None,
        "unidades": [],
        "ingresos": [],
        "utilidad": [],
        "categorias": [],
    }
    for (
        tipo,
        clave,
        nombre,
        unidades,
        ingresos,
        con_costo,
        costo,
    ) in consultas_productos(ventas, categoria, limite):
        if tipo == "cobertura":
            resultado.update(
                completas=unidades,
                cantidad_analizable=ingresos,
                importe_analizable=int(con_costo or 0),
                costo=int(costo) if costo is not None else None,
            )
        elif tipo == "atribuible":
            resultado["atribuido_total"] = int(con_costo)
        elif tipo == "categorias":
            if clave is not None:
                resultado["opciones_categorias"].setdefault(str(clave), nombre)
            resultado["categorias"].append(
                (
                    (
                        nombre
                        if nombre
                        else (
                            SIN_CATEGORIA_TEXTO
                            if nombre == ""
                            else CATEGORIA_DESCONOCIDA_TEXTO
                        )
                    ),
                    ingresos,
                )
            )
            resultado["atribuido_categoria"] = int(con_costo)
            resultado["categorias_omitidas"] = costo
        else:
            fila = (clave, nombre or SIN_PRODUCTO, unidades, ingresos, con_costo, costo)
            if tipo == "sin_producto":
                resultado[tipo] = fila
            else:
                resultado[tipo].append(fila)
    resultado["categorias_omitidas"] -= len(resultado["categorias"])
    resultado["unidades"].sort(key=lambda f: (-f[2], f[0]))
    resultado["ingresos"].sort(key=lambda f: (-f[3], f[0]))
    resultado["utilidad"].sort(key=lambda f: (-(f[4] - f[5]), f[0]))
    resultado["categorias"].sort(key=lambda f: (-f[1], f[0]))
    if ver_catalogo:
        resultado["sin_detalle"], resultado["cantidad_sin_detalle"] = (
            productos_sin_detalle(ventas, categoria, limite)
        )
    resultado["importe_no_analizable"] = vigente.total - resultado["importe_analizable"]
    return resultado
