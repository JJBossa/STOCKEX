import re
from datetime import timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.models import Count, F, Q
from django.urls import reverse
from django.utils import timezone

from .models import NotificacionUsuario
from .models_soporte import (
    AccionSoporte,
    AdjuntoSoporte,
    CupoSoporte,
    EventoSoporte,
    IncidenciaSoporte,
)
from .soporte_almacenamiento import AlmacenamientoSoporteError, obtener_almacenamiento
from .soporte_opciones import (
    ADMINISTRAR,
    PROPIAS,
    RUTAS_MODULO,
    TRANSICIONES,
    Estado,
    Evento,
)

PLAZO_ENVIO = timedelta(days=7)
PLAZO_LIMPIEZA = timedelta(days=8)
MAX_REPORTES_DIA = 8
MAX_INTENTOS = 12
MAX_RESPUESTAS_DIA = 30
SAL_ENVIO = "stockex.soporte.envio.v1"
CHILE = ZoneInfo("America/Santiago")
MSG_ALMACENAMIENTO = (
    "No pudimos confirmar las fotografías. Reintenta con las mismas imágenes o elige "
    "Enviar sin fotografías para registrar el problema."
)


class ErrorSoporte(Exception):
    def __init__(self, mensaje, *, status=422, sin_fotos=False):
        self.mensaje = mensaje
        self.status = status
        self.sin_fotos = sin_fotos
        super().__init__(mensaje)


def emitir_envio(usuario, origen):
    return signing.dumps([usuario.pk, uuid4().hex, origen], salt=SAL_ENVIO)


def identificar_envio(usuario, token):
    try:
        propietario, clave, origen = signing.loads(
            token, salt=SAL_ENVIO, max_age=PLAZO_ENVIO
        )
        if propietario == usuario.pk:
            return UUID(clave), origen
    except (signing.BadSignature, ValueError):
        pass
    raise ValidationError(
        "Este formulario venció o pertenece a otra cuenta. Abre uno nuevo."
    )


def contexto_tecnico(request, origen):
    agente = request.headers.get("User-Agent", "")[:512]
    navegadores = (
        ("Edg", "Edge"),
        ("OPR", "Opera"),
        ("Firefox", "Firefox"),
        ("FxiOS", "Firefox"),
        ("Chrome", "Chrome"),
        ("CriOS", "Chrome"),
        ("Safari", "Safari"),
    )
    sistemas = ("Android", "iPhone", "iPad", "Windows", "Mac OS", "Linux", "CrOS")
    contexto = {}
    navegador = next(
        (nombre for clave, nombre in navegadores if f"{clave}/" in agente), ""
    )
    sistema = next((s for s in sistemas if s in agente), "")
    if navegador:
        contexto["navegador"] = navegador
    if sistema:
        contexto["sistema"] = {
            "iPhone": "iOS",
            "iPad": "iPadOS",
            "CrOS": "ChromeOS",
        }.get(sistema, sistema)
    if origen in RUTAS_MODULO:
        contexto["ruta"] = reverse(RUTAS_MODULO[origen])
    version = settings.SOPORTE_VERSION_STOCKEX
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,39}", version):
        contexto["version"] = version
    return contexto


def _bloquear_incidencia(pk):
    queryset = IncidenciaSoporte.objects.filter(pk=pk)
    if connection.vendor == "sqlite":
        # SQLite has no row locks. Obtain its write lock before reading the row.
        queryset.update(intentos_adjuntos=F("intentos_adjuntos"))
    return queryset.select_for_update().get()


def reservar_incidencia(usuario, clave, datos, contexto):
    existente = IncidenciaSoporte.objects.filter(
        creador=usuario, clave_envio=clave
    ).first()
    if existente:
        return existente
    dia = timezone.localdate(timezone=CHILE)
    with transaction.atomic():
        CupoSoporte.objects.get_or_create(usuario=usuario, defaults={"dia": dia})
        cupos = CupoSoporte.objects.filter(usuario=usuario)
        if connection.vendor == "sqlite":
            cupos.update(usados=F("usados"))
        cupo = cupos.select_for_update().get()
        existente = IncidenciaSoporte.objects.filter(
            creador=usuario, clave_envio=clave
        ).first()
        if existente:
            return existente
        usados = cupo.usados if cupo.dia == dia else 0
        if usados >= MAX_REPORTES_DIA:
            raise ErrorSoporte(
                "Alcanzaste el máximo de 8 reportes nuevos por día.", status=429
            )
        cupos.update(dia=dia, usados=usados + 1)
        return IncidenciaSoporte.objects.create(
            creador=usuario, clave_envio=clave, contexto=contexto, **datos
        )


def registrar_intento(pk):
    incidencia = IncidenciaSoporte.objects.filter(pk=pk, publicada__isnull=True)
    if (
        not incidencia.filter(intentos_adjuntos__lt=MAX_INTENTOS).update(
            intentos_adjuntos=F("intentos_adjuntos") + 1
        )
        and incidencia.exists()
    ):
        raise ErrorSoporte(
            "Alcanzaste el límite de intentos para estas fotos. Puedes enviar el reporte sin fotografías.",
            status=429,
            sin_fotos=True,
        )


@transaction.atomic
def preparar_adjuntos(pk, imagenes, proveedor):
    incidencia = _bloquear_incidencia(pk)
    if incidencia.publicada:
        return
    anteriores = list(incidencia.adjuntos.order_by("orden"))
    resumenes = [imagen.resumen for imagen in imagenes]
    if anteriores:
        if [(a.proveedor, a.sha256) for a in anteriores] != [
            (proveedor.nombre, resumen) for resumen in resumenes
        ]:
            raise ErrorSoporte(MSG_ALMACENAMIENTO, status=409, sin_fotos=True)
        return
    AdjuntoSoporte.objects.bulk_create(
        [
            AdjuntoSoporte(
                incidencia=incidencia,
                orden=orden,
                proveedor=proveedor.nombre,
                mime=imagen.mime,
                bytes=len(imagen.contenido),
                sha256=resumen,
            )
            for orden, (imagen, resumen) in enumerate(zip(imagenes, resumenes), start=1)
        ]
    )


def _notificar(incidencia, *, destinatarios, tipo, titulo):
    vista = "soporte_detalle_admin" if tipo == "soporte_admin" else "soporte_detalle"
    url = reverse(vista, args=[incidencia.pk])
    NotificacionUsuario.objects.bulk_create(
        [
            NotificacionUsuario(
                usuario_id=usuario,
                tipo=tipo,
                titulo=titulo,
                mensaje=f"Incidencia {incidencia.pk}",
                url_relacionada=url,
            )
            for usuario in destinatarios
        ]
    )


def _notificar_admins(incidencia, titulo):
    permiso = {"content_type__app_label": "inventario", "codename": ADMINISTRAR}
    destinatarios = (
        get_user_model()
        .objects.filter(is_active=True)
        .exclude(pk=incidencia.creador_id)
        .filter(Q(is_superuser=True) | Q(groups__name="Administrador"))
        .filter(
            Q(is_superuser=True)
            | Q(
                **{
                    f"user_permissions__{campo}": valor
                    for campo, valor in permiso.items()
                }
            )
            | Q(
                **{
                    f"groups__permissions__{campo}": valor
                    for campo, valor in permiso.items()
                }
            )
        )
        .order_by()
        .values_list("pk", flat=True)
        .distinct()
    )
    _notificar(
        incidencia, destinatarios=destinatarios, tipo="soporte_admin", titulo=titulo
    )


def _notificar_vendedor(incidencia, titulo):
    vendedor = incidencia.creador
    if vendedor.has_perm(f"inventario.{PROPIAS}"):
        _notificar(
            incidencia,
            destinatarios=[vendedor.pk],
            tipo="soporte_propio",
            titulo=titulo,
        )


@transaction.atomic
def publicar_incidencia(pk, datos, imagenes, proveedor, *, sin_fotos):
    incidencia = _bloquear_incidencia(pk)
    if incidencia.publicada:
        return incidencia
    adjuntos = incidencia.adjuntos.order_by("orden")
    if sin_fotos:
        adjuntos.update(descartado=True)
    elif imagenes:
        # The manifest was committed before entering this transaction.
        manifiesto = list(adjuntos)
        for adjunto, imagen in zip(manifiesto, imagenes, strict=True):
            if adjunto.confirmado:
                continue
            try:
                proveedor.guardar(adjunto.objeto, imagen)
            except AlmacenamientoSoporteError:
                return None
            adjunto.confirmado = True
            adjunto.save(update_fields=["confirmado"])
    elif adjuntos.exists():
        raise ErrorSoporte(MSG_ALMACENAMIENTO, status=409, sin_fotos=True)
    for campo, valor in datos.items():
        setattr(incidencia, campo, valor)
    incidencia.publicada = timezone.now()
    incidencia.save(update_fields=[*datos, "publicada"])
    EventoSoporte.objects.create(
        incidencia=incidencia, tipo=Evento.CREACION, autor_id=incidencia.creador_id
    )
    _notificar_admins(incidencia, "Nuevo reporte de soporte")
    return incidencia


def _crear_evento(incidencia, autor, tipo, **datos):
    EventoSoporte.objects.create(incidencia=incidencia, autor=autor, tipo=tipo, **datos)


def _cambiar(incidencia, autor, campo, tipo, valor):
    anterior = getattr(incidencia, campo)
    if anterior != valor:
        _crear_evento(incidencia, autor, tipo, anterior=anterior, siguiente=valor)
        setattr(incidencia, campo, valor)


@transaction.atomic
def actuar(pk, autor, datos, *, administracion):
    incidencia = _bloquear_incidencia(pk)
    _, nueva = AccionSoporte.objects.get_or_create(
        incidencia=incidencia, autor=autor, clave=datos["operacion"]
    )
    if not nueva:
        return
    texto = datos["texto"]
    if incidencia.estado == Estado.CERRADO:
        raise ErrorSoporte("El reporte está cerrado.", status=409)
    if administracion:
        estado = datos.get("estado") or incidencia.estado
        prioridad = datos.get("prioridad") or incidencia.prioridad
        if (
            estado != incidencia.estado
            and estado not in TRANSICIONES[incidencia.estado]
        ):
            raise ErrorSoporte(
                "El estado cambió. Revisa el historial y vuelve a intentar.", status=409
            )
        rechazar = datos.get("rechazar_reapertura")
        if rechazar:
            if not incidencia.reapertura_pendiente or estado != Estado.RESUELTO:
                raise ErrorSoporte(
                    "Ya no hay una reapertura pendiente para rechazar.", status=409
                )
            if not texto:
                raise ErrorSoporte(
                    "Explica al vendedor por qué el reporte sigue resuelto."
                )
            incidencia.reapertura_pendiente = False
            _crear_evento(incidencia, autor, Evento.NO_REABRIR, texto=texto)
        elif texto:
            _crear_evento(incidencia, autor, Evento.RESPUESTA, texto=texto)
        cambio_estado = estado != incidencia.estado
        if cambio_estado:
            incidencia.reapertura_pendiente = False
        _cambiar(incidencia, autor, "estado", Evento.ESTADO, estado)
        _cambiar(incidencia, autor, "prioridad", Evento.PRIORIDAD, prioridad)
        if cambio_estado:
            titulo = {
                Estado.ESPERA: "Soporte solicita más información",
                Estado.RESUELTO: "Tu reporte fue resuelto",
                Estado.CERRADO: "Tu reporte fue cerrado",
                Estado.REVISION: "Tu reporte está en revisión",
            }[estado]
            _notificar_vendedor(incidencia, titulo)
        elif texto:
            _notificar_vendedor(incidencia, "Soporte respondió a tu reporte")
    else:
        inicio = timezone.localtime(timezone=CHILE).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        if (
            incidencia.historial.filter(autor=autor, fecha__gte=inicio)
            .exclude(tipo=Evento.CREACION)
            .count()
            >= MAX_RESPUESTAS_DIA
        ):
            raise ErrorSoporte(
                "Alcanzaste el límite diario de respuestas para este reporte.",
                status=429,
            )
        if datos.get("reabrir"):
            if incidencia.estado != Estado.RESUELTO or incidencia.reapertura_pendiente:
                raise ErrorSoporte(
                    "Este reporte ya tiene una solicitud o cambió de estado.",
                    status=409,
                )
            incidencia.reapertura_pendiente = True
            _crear_evento(incidencia, autor, Evento.REAPERTURA, texto=texto)
            _notificar_admins(incidencia, "Un vendedor solicita reabrir un reporte")
        else:
            if incidencia.estado == Estado.RESUELTO:
                raise ErrorSoporte(
                    "Solicita la reapertura para agregar información a un reporte resuelto.",
                    status=409,
                )
            _crear_evento(incidencia, autor, Evento.RESPUESTA, texto=texto)
            if incidencia.estado == Estado.ESPERA:
                _cambiar(incidencia, autor, "estado", Evento.ESTADO, Estado.REVISION)
            _notificar_admins(incidencia, "Un vendedor agregó información a su reporte")
    incidencia.save(update_fields=["estado", "prioridad", "reapertura_pendiente"])


def conteos_estados(queryset):
    return queryset.aggregate(
        **{
            estado.value: Count("pk", filter=Q(estado=estado))
            for estado in Estado
            if estado != Estado.CERRADO
        }
    )


@transaction.atomic
def limpiar_envio(pk, corte):
    incidencia = _bloquear_incidencia(pk)
    abandonada = not incidencia.publicada and incidencia.creada < corte
    adjuntos = (
        incidencia.adjuntos.all()
        if abandonada
        else incidencia.adjuntos.filter(descartado=True)
    )
    for adjunto in adjuntos:
        obtener_almacenamiento(adjunto.proveedor).borrar(adjunto.objeto)
    adjuntos.delete()
    if abandonada:
        incidencia.delete()
