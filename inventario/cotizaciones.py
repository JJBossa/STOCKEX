import hashlib
import json
from decimal import Decimal

from django import forms
from django.db import IntegrityError, transaction
from django.utils import timezone

from .historial_ventas import SANTIAGO
from .models import Cliente, Cotizacion, ItemCotizacion, Producto
from .utils import es_administrador

PERMISO_DESCUENTO = "inventario.aplicar_descuento_cotizacion"
PERMISOS_CREAR = ("inventario.add_cotizacion", "inventario.view_producto")
MAX_LINEAS = 100
MAX_CANTIDAD = 9999
MAX_ID = 2**63 - 1
MAX_SUBTOTAL_LINEA = 10**10 - 1
MAX_TOTAL = 10**12 - 1


class DatosCotizacion(forms.Form):
    cliente_id = forms.IntegerField(required=False, min_value=1, max_value=MAX_ID)
    cliente_nombre = forms.CharField(required=False, max_length=200)
    cliente_contacto = forms.CharField(required=False, max_length=200)
    cliente_telefono = forms.CharField(required=False, max_length=50)
    cliente_email = forms.EmailField(required=False, max_length=254)
    fecha_vencimiento = forms.DateField(input_formats=["%Y-%m-%d"])
    notas = forms.CharField(required=False, max_length=2000)
    descuento = forms.DecimalField(
        required=False, min_value=0, max_digits=12, decimal_places=0
    )

    def clean(self):
        datos = super().clean()
        if not datos.get("cliente_id") and not datos.get("cliente_nombre"):
            self.add_error(
                "cliente_nombre", "Selecciona un cliente o escribe su nombre."
            )
        if datos.get("cliente_id"):
            datos["cliente_nombre"] = ""
        datos["descuento"] = datos.get("descuento") or Decimal(0)
        return datos


class ErrorCotizacion(Exception):
    def __init__(self, mensaje, estado=400):
        self.mensaje = mensaje
        self.estado = estado


def visibles(usuario):
    cotizaciones = Cotizacion.objects.all()
    if not es_administrador(usuario):
        cotizaciones = cotizaciones.filter(usuario=usuario)
    return cotizaciones


def validar_lineas(lineas):
    if not isinstance(lineas, list) or not 1 <= len(lineas) <= MAX_LINEAS:
        raise ErrorCotizacion(f"Agrega entre 1 y {MAX_LINEAS} productos.")
    cantidades = {}
    for linea in lineas:
        if not isinstance(linea, dict):
            raise ErrorCotizacion("Comprueba los productos de la cotización.")
        producto_id, cantidad = linea.get("producto_id"), linea.get("cantidad")
        if type(producto_id) is not int or not 1 <= producto_id <= MAX_ID:
            raise ErrorCotizacion("Selecciona productos válidos.")
        if type(cantidad) is not int or not 1 <= cantidad <= MAX_CANTIDAD:
            raise ErrorCotizacion(
                f"Ingresa cantidades enteras entre 1 y {MAX_CANTIDAD}."
            )
        if producto_id in cantidades:
            raise ErrorCotizacion("Combina las cantidades de un mismo producto.")
        cantidades[producto_id] = cantidad
    return cantidades


def interpretar(cuerpo):
    if not isinstance(cuerpo, dict):
        raise ErrorCotizacion("Comprueba los datos de la cotización.")
    for campo in DatosCotizacion.base_fields:
        valor = cuerpo.get(campo)
        tipos = (str, int) if campo in {"cliente_id", "descuento"} else (str,)
        if valor is not None and type(valor) not in tipos:
            raise ErrorCotizacion("Comprueba los datos de la cotización.")
        if isinstance(valor, str):
            try:
                valor.encode("utf-8")
            except UnicodeEncodeError as error:
                raise ErrorCotizacion("Ingresa texto válido.") from error
    formulario = DatosCotizacion(cuerpo)
    if not formulario.is_valid():
        raise ErrorCotizacion(
            " ".join(errores[0] for errores in formulario.errors.values())
        )
    return formulario.cleaned_data, validar_lineas(cuerpo.get("items"))


def recuperar(guardada, huella):
    if guardada.huella_solicitud != huella:
        raise ErrorCotizacion("Esta clave ya corresponde a otra cotización.", 409)
    return guardada, True


def registrar(usuario, clave, datos, cantidades):
    huella = hashlib.sha256(
        json.dumps([datos, cantidades], default=str, sort_keys=True).encode("utf-8")
    ).hexdigest()
    por_clave = Cotizacion.objects.filter(usuario=usuario, clave_solicitud=clave)
    try:
        with transaction.atomic():
            guardada = por_clave.first()
            if guardada:
                return recuperar(guardada, huella)
            return guardar(usuario, clave, huella, datos, cantidades), False
    except (IntegrityError, ErrorCotizacion):
        # Una solicitud concurrente puede haber guardado la cotización mientras
        # esta validaba el catálogo o esperaba el índice único. La lectura ocurre
        # después de cerrar la transacción que falló.
        guardada = por_clave.first()
        if guardada:
            return recuperar(guardada, huella)
        raise


def guardar(usuario, clave, huella, datos, cantidades):
    if datos["fecha_vencimiento"] < timezone.localdate(timezone=SANTIAGO):
        raise ErrorCotizacion("La vigencia debe terminar hoy o en una fecha futura.")
    descuento = datos["descuento"]
    if descuento and not usuario.has_perm(PERMISO_DESCUENTO):
        raise ErrorCotizacion(
            "Tu cuenta no tiene permiso para aplicar descuentos.", 403
        )

    cliente_id = datos["cliente_id"]
    nombre = datos["cliente_nombre"]
    if cliente_id:
        cliente = (
            Cliente.objects.select_for_update()
            .filter(pk=cliente_id, activo=True)
            .first()
        )
        if not cliente:
            raise ErrorCotizacion("Selecciona un cliente activo.")
        nombre = cliente.nombre

    productos = (
        Producto.objects.select_for_update()
        .filter(pk__in=cantidades, activo=True)
        .only("nombre", "precio")
        .order_by("pk")
    )
    por_id = {producto.pk: producto for producto in productos}
    if len(por_id) != len(cantidades):
        raise ErrorCotizacion("Uno o más productos ya no están disponibles.")
    items = []
    subtotal = Decimal(0)
    for producto_id, cantidad in cantidades.items():
        producto = por_id[producto_id]
        importe = producto.precio * cantidad
        if not 0 < importe <= MAX_SUBTOTAL_LINEA:
            raise ErrorCotizacion(
                "Comprueba los precios del catálogo y las cantidades."
            )
        items.append(
            ItemCotizacion(
                producto_id=producto_id,
                nombre_producto=producto.nombre,
                cantidad=cantidad,
                precio_unitario=producto.precio,
                subtotal=importe,
            )
        )
        subtotal += importe
    if subtotal > MAX_TOTAL:
        raise ErrorCotizacion("El subtotal supera el importe permitido.")
    if descuento > subtotal:
        raise ErrorCotizacion("El descuento no puede ser mayor que el subtotal.")

    guardada = Cotizacion.objects.create(
        usuario=usuario,
        cliente_id=cliente_id,
        cliente_nombre=nombre,
        cliente_contacto=datos["cliente_contacto"] or None,
        cliente_telefono=datos["cliente_telefono"] or None,
        cliente_email=datos["cliente_email"] or None,
        fecha_vencimiento=datos["fecha_vencimiento"],
        notas=datos["notas"] or None,
        subtotal=subtotal,
        descuento=descuento,
        total=subtotal - descuento,
        clave_solicitud=clave,
        huella_solicitud=huella,
    )
    for item in items:
        item.cotizacion_id = guardada.pk
    ItemCotizacion.objects.bulk_create(items)
    return guardada
