import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass

from django.core.cache import cache
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import F
from django.utils import timezone

from .lectura_productos_excel import CatalogoExcel, ErrorFila, FilaProducto
from .models import Categoria, ImportacionProductos, Producto


class ConflictoImportacion(Exception):
    pass


class ImportacionOcupada(ConflictoImportacion):
    pass


@dataclass(frozen=True)
class Resumen:
    validas: int
    nuevos: int
    actualizados: int
    sin_cambios: int
    precio_un_peso: tuple[FilaProducto, ...]
    sin_categoria: int
    errores: tuple[ErrorFila, ...]


@dataclass
class Plan:
    resumen: Resumen
    version: str
    productos: dict[str, Producto]
    categorias: dict[str, Categoria]
    pendientes: list[FilaProducto]


def requiere_cambio(fila, producto, categorias):
    categoria = categorias.get(fila.categoria)
    if fila.categoria and categoria is None:
        return True
    return (
        producto.nombre != fila.nombre
        or producto.precio != fila.precio
        or producto.categoria_id != (categoria.pk if categoria else None)
    )


def planificar(catalogo: CatalogoExcel, *, bloquear=False):
    productos = Producto.objects.order_by("pk")
    categorias = Categoria.objects.order_by("pk")
    if bloquear:
        productos = productos.select_for_update()
        categorias = categorias.select_for_update()
    productos = productos.in_bulk(
        sorted(fila.sku for fila in catalogo.filas), field_name="sku"
    )
    nombres = sorted({fila.categoria for fila in catalogo.filas if fila.categoria})
    categorias = categorias.in_bulk(nombres, field_name="nombre")
    estado = [
        [
            (sku, prod.pk, prod.nombre, str(prod.precio), prod.categoria_id)
            for sku, prod in sorted(productos.items())
        ],
        [(nombre, categoria.pk) for nombre, categoria in sorted(categorias.items())],
    ]
    version = hashlib.sha256(json.dumps(estado, sort_keys=True).encode()).hexdigest()
    nuevos, actualizados, pendientes = 0, 0, []
    for fila in catalogo.filas:
        producto = productos.get(fila.sku)
        if producto is None:
            nuevos += 1
            pendientes.append(fila)
        elif requiere_cambio(fila, producto, categorias):
            actualizados += 1
            pendientes.append(fila)
    resumen = Resumen(
        validas=len(catalogo.filas),
        nuevos=nuevos,
        actualizados=actualizados,
        sin_cambios=len(catalogo.filas) - len(pendientes),
        precio_un_peso=tuple(fila for fila in catalogo.filas if fila.precio == 1),
        sin_categoria=sum(fila.categoria is None for fila in catalogo.filas),
        errores=catalogo.errores,
    )
    return Plan(resumen, version, productos, categorias, pendientes)


def bloquear_catalogo():
    """Serializa importadores antes de leer el estado dentro de la transacción."""
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [0x53544B5F3032])
    elif connection.vendor == "sqlite":
        # Inicia la transacción de escritura sin cambiar filas ni ejecutar señales.
        Producto.objects.filter(pk__isnull=True).update(stock=F("stock"))
    else:
        raise ConflictoImportacion("Este motor no está admitido para la importación.")


@contextmanager
def transaccion_importacion():
    try:
        with transaction.atomic():
            bloquear_catalogo()
            yield
    except IntegrityError as error:
        raise ConflictoImportacion(
            "Un conflicto de integridad impidió importar. Revisa el catálogo."
        ) from error
    except OperationalError as error:
        causa = error.__cause__
        if getattr(causa, "sqlite_errorname", "").startswith(
            ("SQLITE_BUSY", "SQLITE_LOCKED")
        ) or (getattr(causa, "pgcode", None) in {"40001", "40P01", "55P03"}):
            raise ImportacionOcupada(
                "El catálogo está ocupado. Consulta el comprobante antes de volver a confirmar."
            ) from error
        raise


def aplicar_plan(plan, usuario):
    if plan.pendientes:
        guardar_productos(plan, usuario)
        transaction.on_commit(
            lambda: cache.delete_many(["categorias_list", "stats_inicio_global"]),
            robust=True,
        )


def preparar_confirmacion(catalogo, version):
    if catalogo.errores:
        raise ConflictoImportacion("Corrige las filas con errores antes de confirmar.")
    plan = planificar(catalogo, bloquear=True)
    if version is not None and version != plan.version and plan.pendientes:
        raise ConflictoImportacion("El catálogo cambió. Genera una vista previa nueva.")
    return plan


def importar(catalogo: CatalogoExcel, *, version=None, usuario=None):
    with transaccion_importacion():
        plan = preparar_confirmacion(catalogo, version)
        aplicar_plan(plan, usuario)
        return plan.resumen


def confirmar_importacion(catalogo, *, version, usuario, operacion_id):
    with transaccion_importacion():
        operacion = ImportacionProductos.objects.get(
            pk=operacion_id, responsable=usuario
        )
        if operacion.resumen is not None or operacion.rechazo:
            return operacion
        if operacion.vence_en <= timezone.now():
            operacion.rechazo = (
                "La vista previa venció. Genera una nueva antes de importar."
            )
            operacion.save(update_fields=["rechazo"])
            return operacion
        try:
            plan = preparar_confirmacion(catalogo, version)
        except ConflictoImportacion as error:
            operacion.rechazo = str(error)
            operacion.save(update_fields=["rechazo"])
            return operacion

        aplicar_plan(plan, usuario)
        resumen = plan.resumen
        operacion.resumen = {
            "validas": resumen.validas,
            "nuevos": resumen.nuevos,
            "actualizados": resumen.actualizados,
            "sin_cambios": resumen.sin_cambios,
            "precio_un_peso_total": len(resumen.precio_un_peso),
            "precio_un_peso": [
                {"sku": fila.sku, "fila": fila.fila}
                for fila in resumen.precio_un_peso[:20]
            ],
            "sin_categoria": resumen.sin_categoria,
        }
        operacion.save(update_fields=["resumen"])
        return operacion


def guardar_productos(plan, usuario):
    faltantes = sorted(
        {
            fila.categoria
            for fila in plan.pendientes
            if fila.categoria and fila.categoria not in plan.categorias
        }
    )
    categorias = Categoria.objects.bulk_create(
        [Categoria(nombre=nombre) for nombre in faltantes]
    )
    plan.categorias.update((categoria.nombre, categoria) for categoria in categorias)
    for fila in plan.pendientes:
        categoria = plan.categorias.get(fila.categoria)
        producto = plan.productos.get(fila.sku)
        if producto is None:
            Producto.objects.create(
                sku=fila.sku,
                nombre=fila.nombre,
                categoria=categoria,
                precio=fila.precio,
                stock=0,
                precio_compra=0,
            )
            continue
        producto.nombre = fila.nombre
        producto.categoria = categoria
        producto.precio = fila.precio
        producto._request_user = usuario
        producto.save(
            update_fields=["nombre", "categoria", "precio", "fecha_actualizacion"]
        )
