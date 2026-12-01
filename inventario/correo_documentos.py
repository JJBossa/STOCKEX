import re
from base64 import b64encode
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.crypto import salted_hmac
from reportlab.platypus import LayoutError

from . import cotizaciones
from .access import ventas_visibles
from .cotizaciones_pdf import generar_pdf
from .models import CuotaCorreoDocumento, EnvioCierreCaja
from .ventas_pdf import generar_comprobante

Tipo = EnvioCierreCaja.TipoDocumento
Estado = EnvioCierreCaja.Estado
CONSULTAR = "inventario.consultar_correo_documento"
SOLICITAR = "inventario.solicitar_correo_documento"
RECUPERAR = "inventario.recuperar_correo_documento"
MAX_PDF = 512 * 1024
MAX_LINEAS = 300
DIA_CHILENO = ZoneInfo("America/Santiago")
ACTIVOS = (Estado.PENDIENTE, Estado.PROCESANDO, Estado.RECUPERABLE, Estado.INCIERTO)
NOMBRES_PDF = {Tipo.COTIZACION: "cotizacion", Tipo.VENTA: "comprobante-venta"}


class ErrorSolicitud(Exception):
    def __init__(self, mensaje, estado=409):
        super().__init__(mensaje)
        self.estado = estado


class SolicitudYaRegistrada(Exception):
    def __init__(self, envio):
        self.envio = envio


def destinatario_normalizado(direccion):
    direccion = direccion.strip().lower()
    if not re.fullmatch(
        r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+\.[a-z0-9-]+", direccion
    ):
        raise ValidationError("Ingresa una dirección de correo válida.")
    validate_email(direccion)
    return direccion


def documentos_visibles(usuario, tipo):
    if tipo == Tipo.COTIZACION:
        return cotizaciones.visibles(usuario)
    return ventas_visibles(usuario)


def nombre_pdf(tipo, pk):
    return f"{NOMBRES_PDF[tipo]}-{pk}.pdf"


def numero_documento(tipo, documento):
    return documento.numero_venta if tipo == Tipo.VENTA else documento.numero_cotizacion


def correo_inicial(usuario, documento):
    if not usuario.has_perm("inventario.view_cliente"):
        return ""
    cliente = documento.cliente
    direccion = (
        cliente.email
        if cliente and cliente.email
        else getattr(documento, "cliente_email", "")
    )
    try:
        return destinatario_normalizado(direccion or "")
    except ValidationError:
        return ""


def construir_pdf(tipo, documento):
    items = list(documento.items.all()[: MAX_LINEAS + 1])
    if len(items) > MAX_LINEAS:
        raise ErrorSolicitud(
            "El documento supera el límite de líneas para un adjunto.", 413
        )
    try:
        if tipo == Tipo.COTIZACION:
            archivo = generar_pdf(documento, termica=False, items=items)
        else:
            archivo = generar_comprobante(documento, items=items)
    except (LayoutError, ValueError):
        raise ErrorSolicitud(
            "El PDF requiere revisión antes de enviarlo.", 422
        ) from None
    with archivo:
        adjunto = archivo.read(MAX_PDF + 1)
    if len(adjunto) > MAX_PDF:
        raise ErrorSolicitud(
            "El PDF supera 512 KiB. Puedes descargarlo desde el documento.", 413
        )
    return adjunto


def historia(tipo, documento):
    return EnvioCierreCaja.objects.filter(
        tipo_documento=tipo,
        documento_id=documento.pk,
        numero_documento=numero_documento(tipo, documento),
    ).defer("pdf")


def buscar_solicitud(usuario, tipo, pk, clave, destinatario):
    envio = EnvioCierreCaja.objects.defer("pdf").filter(clave_solicitud=clave).first()
    if envio and (
        envio.solicitante_id,
        envio.tipo_documento,
        envio.documento_id,
        envio.destinatario,
    ) != (usuario.pk, tipo, pk, destinatario):
        raise ErrorSolicitud(
            "La solicitud ya corresponde a otro envío. Abre nuevamente el formulario."
        )
    return envio


def limites(usuario, destinatario):
    huella = salted_hmac(
        "stockex.cupo-correo-destino", destinatario, algorithm="sha256"
    ).hexdigest()
    return (("total", 40), (f"usuario:{usuario.pk}", 12), (f"dest:{huella}", 4))


def error_cupo():
    return ErrorSolicitud(
        "Se alcanzó el límite diario de envíos. Vuelve a intentar mañana.", 429
    )


def verificar_cupos(cupos, dia):
    contadores = dict(
        CuotaCorreoDocumento.objects.filter(
            dia=dia, clave__in=[clave for clave, _ in cupos]
        ).values_list("clave", "cantidad")
    )
    if any(contadores.get(clave, 0) >= maximo for clave, maximo in cupos):
        raise error_cupo()


def consumir_cupos(cupos, dia):
    for clave, maximo in cupos:
        CuotaCorreoDocumento.objects.get_or_create(clave=clave, defaults={"dia": dia})
        contador = CuotaCorreoDocumento.objects.filter(clave=clave)
        contador.filter(dia__lt=dia).update(dia=dia, cantidad=0)
        if not contador.filter(dia=dia, cantidad__lt=maximo).update(
            cantidad=F("cantidad") + 1
        ):
            raise error_cupo()


def verificar_envio_anterior(envios, deliberado):
    if envios.filter(estado__in=ACTIVOS).exists():
        raise ErrorSolicitud(
            "Ya existe un envío en curso o por verificar para este destinatario."
        )
    if not deliberado and envios.exists():
        raise ErrorSolicitud(
            "Este destinatario ya tiene un envío. Confirma si deseas crear uno nuevo."
        )


def encolar(usuario, tipo, documento, clave, destinatario, deliberado, ahora):
    anterior = buscar_solicitud(usuario, tipo, documento.pk, clave, destinatario)
    if anterior:
        return anterior
    config = settings.CORREO_CIERRE
    if not config.documentos_habilitados:
        raise ErrorSolicitud("El envío de documentos está deshabilitado.", 503)
    if tipo == Tipo.VENTA and documento.cancelada:
        raise ErrorSolicitud(
            "Una venta anulada conserva su historial y no admite envíos."
        )
    envios = historia(tipo, documento).filter(destinatario=destinatario)
    dia = timezone.localdate(ahora, DIA_CHILENO)
    cupos = limites(usuario, destinatario)
    try:
        verificar_envio_anterior(envios, deliberado)
        verificar_cupos(cupos, dia)
        adjunto = construir_pdf(tipo, documento)
        with transaction.atomic():
            consumir_cupos(cupos, dia)
            anterior = buscar_solicitud(
                usuario, tipo, documento.pk, clave, destinatario
            )
            if anterior:
                raise SolicitudYaRegistrada(anterior)
            verificar_envio_anterior(envios, deliberado)
            return EnvioCierreCaja.objects.create(
                tipo_documento=tipo,
                documento_id=documento.pk,
                numero_documento=numero_documento(tipo, documento),
                destinatario=destinatario,
                solicitante=usuario,
                clave_solicitud=clave,
                pdf=adjunto,
                comercio=config.comercio,
                limite_intentos=config.max_intentos,
            )
    except SolicitudYaRegistrada as repeticion:
        return repeticion.envio
    except ErrorSolicitud:
        anterior = buscar_solicitud(usuario, tipo, documento.pk, clave, destinatario)
        if anterior:
            return anterior
        raise


def documento_autorizable(envio, *, bloquear=False):
    usuario = envio.solicitante
    if (
        not usuario
        or not usuario.is_active
        or not usuario.has_perms((CONSULTAR, SOLICITAR))
    ):
        return False
    tipo = envio.tipo_documento
    if tipo == Tipo.COTIZACION and not usuario.has_perm("inventario.view_cotizacion"):
        return False
    documentos = documentos_visibles(usuario, tipo)
    if bloquear:
        documentos = documentos.select_for_update()
    if tipo == Tipo.VENTA:
        documentos = documentos.filter(cancelada=False)
    campo_numero = "numero_venta" if tipo == Tipo.VENTA else "numero_cotizacion"
    return documentos.filter(
        pk=envio.documento_id, **{campo_numero: envio.numero_documento}
    ).exists()


def mensaje_documento(envio):
    datos = bytes(envio.pdf)
    if not datos.startswith(b"%PDF-") or len(datos) > MAX_PDF:
        raise ValueError("pdf")
    etiqueta = envio.get_tipo_documento_display()
    referencia = " ".join(
        "".join(
            caracter
            for caracter in envio.numero_documento
            if caracter.isprintable() or caracter.isspace()
        ).split()
    ) or str(envio.documento_id)
    contexto = {"envio": envio, "etiqueta": etiqueta, "referencia": referencia}
    return {
        "asunto": f"[STOCKEX] {etiqueta} #{referencia}",
        "texto": (
            f"{envio.comercio}\n\nAdjuntamos el documento {etiqueta} #{referencia} en PDF.\n"
            f"Referencia de envío: {envio.pk}\nSTOCKEX"
        ),
        "html": render_to_string("inventario/correo/documento.html", contexto),
        "archivo": {
            "nombre": nombre_pdf(envio.tipo_documento, envio.documento_id),
            "pdf": b64encode(datos).decode("ascii"),
        },
    }
