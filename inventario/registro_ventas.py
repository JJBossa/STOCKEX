import hashlib
import json
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import OuterRef, Subquery

from .bloqueo_caja import bloquear_caja, invalidar_resumen
from .caja import comprobar_clave_vigente, exigir_sesion_esperada, texto
from .codigos_barras import normalizar_codigo
from .fiados import REGISTRAR_FIADO, crear_deuda, fecha_opcional, validar_cliente_fiado
from .models import Categoria, ItemVenta, Producto, RegistroVenta, Venta
from .peticion_financiera import uuid_v4

PERMISO_REGISTRAR_VENTA = "inventario.registrar_venta"
MAX_MONTO = 999_999_999_999
MAX_SUBTOTAL_ITEM = 9_999_999_999
MAX_ID_PRODUCTO = 2**63 - 1
MAX_ITEMS = 100
MAX_CANTIDAD = 1_000_000
METODOS_PAGO = ("efectivo", "tarjeta", "transferencia")


class ErrorRegistroVenta(Exception):
    def __init__(self, codigo, mensaje, *, estado=400, **detalles):
        super().__init__(mensaje)
        self.estado = estado
        self.datos = {"error": codigo, "mensaje": mensaje, **detalles}


@dataclass(frozen=True)
class ResultadoRegistroVenta:
    venta: Venta
    items: list[ItemVenta]
    repetida: bool = False
    cuenta_id: int | None = None


def entero_positivo(valor, campo, maximo):
    if type(valor) is not int or not 1 <= valor <= maximo:
        raise ErrorRegistroVenta(
            "entero_invalido",
            f"{campo} debe ser un entero entre 1 y {maximo}.",
            campo=campo,
        )
    return valor


def normalizar_clave(clave):
    try:
        return uuid_v4(clave)
    except ValueError as error:
        raise ErrorRegistroVenta(
            "clave_invalida", "Envía un UUID v4 en Idempotency-Key."
        ) from error


def normalizar_items(datos):
    if not isinstance(datos, list) or not 1 <= len(datos) <= MAX_ITEMS:
        raise ErrorRegistroVenta(
            "items_invalidos", f"Envía entre 1 y {MAX_ITEMS} productos."
        )
    items = {}
    for item in datos:
        campos = {"producto_id", "cantidad", "precio_visto"}
        if not isinstance(item, dict) or not campos <= item.keys() <= (
            campos | {"codigo_barras"}
        ):
            raise ErrorRegistroVenta(
                "item_invalido",
                "Cada ítem requiere producto_id, cantidad y precio_visto.",
            )
        pk = entero_positivo(item["producto_id"], "producto_id", MAX_ID_PRODUCTO)
        if pk in items:
            raise ErrorRegistroVenta(
                "producto_duplicado",
                "Envía cada producto una sola vez.",
                producto_id=pk,
            )
        items[pk] = (
            entero_positivo(item["cantidad"], "cantidad", MAX_CANTIDAD),
            entero_positivo(item["precio_visto"], "precio_visto", MAX_SUBTOTAL_ITEM),
        )
        if "codigo_barras" in item:
            items[pk] += (normalizar_codigo_observado(item["codigo_barras"]),)
    return dict(sorted(items.items()))


def normalizar_codigo_observado(valor):
    try:
        codigo = normalizar_codigo(valor)
        if codigo:
            return codigo
    except ValidationError:
        pass
    raise ErrorRegistroVenta(
        "item_invalido", "El código de barras observado es inválido."
    )


def verificar_codigos_observados(observados, productos):
    cambiados = [
        pk
        for pk, codigo in observados.items()
        if pk not in productos or productos[pk] != codigo
    ]
    if cambiados:
        raise ErrorRegistroVenta(
            "codigo_barras_cambiado",
            "Cambió la asociación de un código. Revisa las líneas antes de continuar.",
            estado=409,
            producto_ids=cambiados,
        )


def verificar_codigos_carrito(datos):
    if not isinstance(datos, list) or not 1 <= len(datos) <= MAX_ITEMS:
        raise ErrorRegistroVenta(
            "items_invalidos", "Envía los códigos de las líneas escaneadas."
        )
    observados = {}
    for item in datos:
        if not isinstance(item, dict) or item.keys() != {
            "producto_id",
            "codigo_barras",
        }:
            raise ErrorRegistroVenta(
                "item_invalido", "Envía el producto y su código observado."
            )
        pk = entero_positivo(item["producto_id"], "producto_id", MAX_ID_PRODUCTO)
        if pk in observados:
            raise ErrorRegistroVenta(
                "producto_duplicado", "Envía cada producto una sola vez."
            )
        observados[pk] = normalizar_codigo_observado(item["codigo_barras"])
    vigentes = dict(
        Producto.objects.filter(pk__in=observados, activo=True).values_list(
            "pk", "codigo_barras"
        )
    )
    verificar_codigos_observados(observados, vigentes)


def normalizar_venta(datos):
    modalidad = datos.get("modalidad") if isinstance(datos, dict) else None
    if modalidad not in Venta.Modalidad.values:
        raise ErrorRegistroVenta(
            "modalidad_invalida", "Usa la modalidad rapida o detallada."
        )
    campo = "monto" if modalidad == Venta.Modalidad.RAPIDA else "items"
    metodo_pago = datos.get("metodo_pago")
    fiada = metodo_pago == "credito"
    adicionales = {"cliente_id", "fecha_vencimiento", "notas"} if fiada else set()
    if datos.keys() - (
        {"modalidad", "metodo_pago", "monto_recibido", "sesion_caja_id", campo}
        | adicionales
    ):
        raise ErrorRegistroVenta(
            "campos_invalidos", "La solicitud contiene campos no admitidos."
        )
    if not fiada and metodo_pago not in METODOS_PAGO:
        raise ErrorRegistroVenta(
            "metodo_pago_invalido", "Usa efectivo, tarjeta o transferencia."
        )
    recibido = datos.get("monto_recibido")
    if fiada:
        if "monto_recibido" in datos and (type(recibido) is not int or recibido != 0):
            raise ErrorRegistroVenta(
                "abono_inicial_invalido",
                "Las ventas fiadas se registran sin abono inicial.",
            )
        recibido = 0
    elif "monto_recibido" in datos:
        recibido = entero_positivo(recibido, "monto_recibido", MAX_MONTO)
    detalle = (
        entero_positivo(datos.get(campo), campo, MAX_MONTO)
        if campo == "monto"
        else normalizar_items(datos.get(campo))
    )
    normalizados = {
        "modalidad": modalidad,
        "metodo_pago": metodo_pago,
        "monto_recibido": recibido,
        campo: detalle,
    }
    if "sesion_caja_id" in datos:
        normalizados["sesion_caja_id"] = entero_positivo(
            datos["sesion_caja_id"], "sesion_caja_id", MAX_ID_PRODUCTO
        )
    if fiada:
        normalizados.update(
            cliente_id=entero_positivo(
                datos.get("cliente_id"), "cliente_id", MAX_ID_PRODUCTO
            ),
            fecha_vencimiento=fecha_opcional(datos.get("fecha_vencimiento")),
            notas=texto(datos.get("notas", ""), "notas", 0, 500),
        )
    return normalizados


def preparar_items(solicitados):
    productos = {
        producto.pk: producto
        for producto in Producto.objects.filter(pk__in=solicitados)
        .order_by("pk")
        .select_for_update()
        .only(
            "nombre", "precio", "activo", "precio_compra", "categoria", "codigo_barras"
        )
        .annotate(
            categoria_vigente=Subquery(
                Categoria.objects.filter(pk=OuterRef("categoria_id")).values("nombre")
            )
        )
    }
    no_disponibles = [
        pk for pk in solicitados if pk not in productos or not productos[pk].activo
    ]
    if no_disponibles:
        raise ErrorRegistroVenta(
            "productos_no_disponibles",
            "Hay productos inexistentes o inactivos.",
            estado=409,
            producto_ids=no_disponibles,
        )

    observados = {pk: item[2] for pk, item in solicitados.items() if len(item) == 3}
    verificar_codigos_observados(
        observados, {pk: productos[pk].codigo_barras for pk in observados}
    )
    items = []
    precios_cambiados = []
    for pk, (cantidad, precio_visto, *_) in solicitados.items():
        producto = productos[pk]
        precio = producto.precio
        if (
            not precio.is_finite()
            or not 1 <= precio <= MAX_SUBTOTAL_ITEM
            or precio != precio.to_integral_value()
        ):
            raise ErrorRegistroVenta(
                "precio_catalogo_invalido",
                "El precio base de un producto no es un importe positivo entero en CLP.",
                estado=409,
                producto_id=pk,
            )
        precio = int(precio)
        if precio != precio_visto:
            precios_cambiados.append({"producto_id": pk, "precio_vigente": precio})
        costo = producto.precio_compra
        costo_conocido = (
            costo is not None
            and costo.is_finite()
            and 0 < costo <= MAX_SUBTOTAL_ITEM
            and costo == costo.to_integral_value()
        )
        items.append(
            ItemVenta(
                producto=producto,
                nombre_producto=producto.nombre,
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=cantidad * precio,
                costo_unitario_historico=costo if costo_conocido else None,
                categoria_historica_id=producto.categoria_id,
                categoria_historica_nombre=producto.categoria_vigente or "",
                stock_anterior=None,
                stock_despues=None,
            )
        )
    if precios_cambiados:
        raise ErrorRegistroVenta(
            "precio_cambiado",
            "Revisa los precios vigentes y confirma nuevamente la venta.",
            estado=409,
            productos=precios_cambiados,
        )
    for item in items:
        entero_positivo(item.subtotal, "subtotal_item", MAX_SUBTOTAL_ITEM)
    return items


def validar_pago(metodo_pago, recibido, total):
    if recibido is None:
        recibido = total
    if metodo_pago == "efectivo":
        if recibido < total:
            raise ErrorRegistroVenta(
                "efectivo_insuficiente", "El efectivo recibido es menor que el total."
            )
    elif recibido != total:
        raise ErrorRegistroVenta(
            "monto_pago_inexacto", "El monto recibido debe coincidir con el total."
        )
    return recibido, recibido - total


def registrar_venta(usuario, clave, datos):
    """Registra una venta o recupera la operación original de la misma clave."""
    if not usuario.is_authenticated or not usuario.has_perm(PERMISO_REGISTRAR_VENTA):
        raise PermissionDenied
    fiada = isinstance(datos, dict) and datos.get("metodo_pago") == "credito"
    if fiada and not usuario.has_perm(REGISTRAR_FIADO):
        raise PermissionDenied
    clave = normalizar_clave(clave)
    datos = normalizar_venta(datos)
    huella = hashlib.sha256(
        json.dumps(datos, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    modalidad = datos["modalidad"]

    with transaction.atomic():
        bloquear_caja()
        comprobar_clave_vigente("venta", usuario.pk, clave)
        anterior = (
            RegistroVenta.objects.select_related("venta")
            .filter(usuario=usuario, clave=clave)
            .first()
        )
        if anterior is not None:
            return recuperar_venta(anterior, huella, fiada)
        registro = RegistroVenta.objects.create(
            usuario=usuario, clave=clave, huella=huella
        )
        sesion_id = exigir_sesion_esperada(usuario, datos.get("sesion_caja_id"))
        items = (
            preparar_items(datos["items"])
            if modalidad == Venta.Modalidad.DETALLADA
            else []
        )
        total = (
            datos.get("monto")
            if modalidad == Venta.Modalidad.RAPIDA
            else sum(i.subtotal for i in items)
        )
        entero_positivo(total, "total", MAX_MONTO)
        cliente = validar_cliente_fiado(datos["cliente_id"], total) if fiada else None
        recibido, cambio = (
            (0, 0)
            if fiada
            else validar_pago(datos["metodo_pago"], datos["monto_recibido"], total)
        )
        venta = Venta.objects.create(
            usuario=usuario,
            sesion_caja_id=sesion_id,
            modalidad=modalidad,
            subtotal=total,
            total=total,
            metodo_pago=datos["metodo_pago"],
            monto_recibido=recibido,
            cambio=cambio,
            es_credito=fiada,
            cliente=cliente,
        )
        if items:
            for item in items:
                item.venta = venta
            ItemVenta.objects.bulk_create(items)
        cuenta_id = crear_deuda(venta, datos).pk if fiada else None
        registro.venta = venta
        registro.save(update_fields=["venta"])
        invalidar_resumen(sesion_id)
        return ResultadoRegistroVenta(venta, items, cuenta_id=cuenta_id)


def recuperar_venta(anterior, huella, fiada):
    if anterior.venta_id is None:
        raise ErrorRegistroVenta(
            "clave_en_conflicto",
            "La clave requiere revisión antes de reutilizarse.",
            estado=409,
        )
    if anterior.huella != huella:
        raise ErrorRegistroVenta(
            "clave_en_conflicto",
            "La clave ya se usó para una solicitud diferente.",
            estado=409,
        )
    venta = anterior.venta
    items = (
        list(venta.items.all()) if venta.modalidad == Venta.Modalidad.DETALLADA else []
    )
    cuenta_id = venta.cuenta_por_cobrar.get(fiado_seguro=True).pk if fiada else None
    return ResultadoRegistroVenta(venta, items, repetida=True, cuenta_id=cuenta_id)
