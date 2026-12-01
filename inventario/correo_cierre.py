from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.db.models import Case, F, Q, When
from django.utils import timezone

from .correo_documentos import documento_autorizable
from .models import EnvioCierreCaja

Estado = EnvioCierreCaja.Estado
CONSULTAR_CORREO = "inventario.consultar_correo_cierre"
RECUPERAR_CORREO = "inventario.recuperar_correo_cierre"

ERRORES = {
    "cuota": "Cuota de correo agotada.",
    "previo": "El procesador tuvo un fallo antes de enviar.",
    "reserva_vencida": "La reserva venció antes de autorizar el envío.",
    "confirmacion_ausente": "No se recibió confirmación de Gmail.",
    "proveedor": "Gmail no confirmó el resultado del intento.",
    "destino": "El destinatario ya no está autorizado.",
    "contenido": "El resumen de correo requiere revisión técnica.",
    "sin_envio": "El procesador verificó que no invocó Gmail.",
    "documento": "El documento dejó de estar disponible para envío.",
}
RESULTADOS = frozenset({"enviado", "cuota", "previo", "proveedor", "sin_envio"})


class ConflictoCorreo(Exception):
    pass


def encolar_cierre(sesion):
    config = settings.CORREO_CIERRE
    apertura = sesion.abierta_por.get_username()
    cierre = sesion.cerrada_por.get_username()
    EnvioCierreCaja.objects.bulk_create(
        EnvioCierreCaja(
            sesion=sesion,
            destinatario=destino,
            comercio=config.comercio,
            responsable_apertura=apertura,
            responsable_cierre=cierre,
            limite_intentos=config.max_intentos,
        )
        for destino in config.destinatarios
    )


def expirar(envios, ahora):
    vencidos = envios.filter(estado=Estado.PROCESANDO, reserva_hasta__lte=ahora)
    vencidos.filter(envio_autorizado=True).update(
        estado=Estado.INCIERTO, reserva_hasta=None, error="confirmacion_ausente"
    )
    sin_autorizar = vencidos.filter(envio_autorizado=False)
    sin_autorizar.filter(intentos__gte=F("limite_intentos")).update(
        estado=Estado.DEFINITIVO, reserva_hasta=None, error="reserva_vencida"
    )
    sin_autorizar.update(
        estado=Estado.RECUPERABLE,
        reserva_hasta=None,
        proximo_intento=ahora
        + timedelta(minutes=settings.CORREO_CIERRE.reintento_minutos),
        error="reserva_vencida",
    )


def reservar(ahora, documentos=False):
    config = settings.CORREO_CIERRE
    tipos = [""] if config.habilitado else []
    if config.documentos_habilitados and documentos:
        tipos.extend(EnvioCierreCaja.TipoDocumento.values)
    envios = EnvioCierreCaja.objects.filter(tipo_documento__in=tipos)
    expirar(envios, ahora)
    disponibles = envios.filter(
        Q(proximo_intento__isnull=True) | Q(proximo_intento__lte=ahora),
        estado__in=(Estado.PENDIENTE, Estado.RECUPERABLE),
        intentos__lt=F("limite_intentos"),
    )
    destinos = Q(sesion__isnull=True) | Q(destinatario__in=config.destinatarios)
    disponibles.exclude(destinos).update(
        estado=Estado.DEFINITIVO, proximo_intento=None, error="destino"
    )
    orden = ["creado_en", "pk"]
    if len(tipos) > 1:
        orden.insert(0, Case(When(sesion__isnull=False, then=0), default=1))
    # CAS en ambas bases: la lectura no confiere el derecho a procesar.
    for pk in (
        disponibles.filter(destinos).order_by(*orden).values_list("pk", flat=True)[:8]
    ):
        token = uuid4()
        if disponibles.filter(destinos, pk=pk).update(
            reserva=token,
            reserva_hasta=ahora + timedelta(seconds=config.reserva_segundos),
            estado=Estado.PROCESANDO,
            envio_autorizado=False,
            intentos=F("intentos") + 1,
            intento_en=ahora,
            proximo_intento=None,
            error="",
            ultimo_resultado="",
        ):
            return (
                envios.select_related("sesion", "solicitante").defer("pdf").get(pk=pk)
            )
    return None


def iniciar(pk, token, ahora):
    reserva = EnvioCierreCaja.objects.filter(
        pk=pk,
        reserva=token,
        estado=Estado.PROCESANDO,
        reserva_hasta__gt=ahora,
        envio_autorizado=False,
    )
    config = settings.CORREO_CIERRE
    if config.habilitado:
        cierres = reserva.filter(sesion__isnull=False)
        if cierres.filter(destinatario__in=config.destinatarios).update(
            envio_autorizado=True
        ):
            return
        cierres.exclude(destinatario__in=config.destinatarios).update(
            estado=Estado.DEFINITIVO, reserva_hasta=None, error="destino"
        )
    if config.documentos_habilitados:
        documentos = reserva.filter(sesion__isnull=True)
        with transaction.atomic():
            envio = documentos.select_related("solicitante").defer("pdf").first()
            if envio:
                if documento_autorizable(envio, bloquear=True):
                    if documentos.update(envio_autorizado=True):
                        return
                else:
                    documentos.update(
                        estado=Estado.DEFINITIVO, reserva_hasta=None, error="documento"
                    )
    raise ConflictoCorreo


def resultado(envio, codigo, ahora):
    if codigo == "enviado":
        return {"estado": Estado.ENVIADO, "confirmado_en": ahora, "error": ""}
    if codigo == "proveedor":
        return {"estado": Estado.INCIERTO, "error": codigo}
    if envio.intentos >= envio.limite_intentos or codigo in {"contenido", "documento"}:
        return {"estado": Estado.DEFINITIVO, "error": codigo}
    base = settings.CORREO_CIERRE.reintento_minutos
    demora = min(
        max(base * 2 ** min(envio.intentos - 1, 8), 60 if codigo == "cuota" else base),
        1440,
    )
    return {
        "estado": Estado.RECUPERABLE,
        "error": codigo,
        "proximo_intento": ahora + timedelta(minutes=demora),
    }


def confirmar(pk, token, codigo, ahora):
    envios = EnvioCierreCaja.objects.filter(pk=pk, reserva=token).defer("pdf")
    for _ in range(2):
        envio = envios.first()
        if envio is None:
            break
        if envio.ultimo_resultado == codigo or (
            envio.estado == Estado.ENVIADO and codigo == "enviado"
        ):
            return
        if envio.estado not in (Estado.PROCESANDO, Estado.INCIERTO):
            break
        if codigo != "sin_envio" and envio.envio_autorizado != (
            codigo in {"enviado", "proveedor"}
        ):
            break
        if (
            envio.estado == Estado.INCIERTO
            and envio.ultimo_resultado
            and codigo != "enviado"
        ):
            break
        if envios.filter(
            estado=envio.estado,
            envio_autorizado=envio.envio_autorizado,
            ultimo_resultado=envio.ultimo_resultado,
        ).update(
            reserva_hasta=None,
            ultimo_resultado=codigo,
            envio_autorizado=envio.envio_autorizado and codigo != "sin_envio",
            **resultado(envio, codigo, ahora),
        ):
            return
    raise ConflictoCorreo


def recuperar(sesion_id, pk, accion, usuario, ahora):
    config = settings.CORREO_CIERRE
    envios = EnvioCierreCaja.objects.filter(sesion_id=sesion_id, pk=pk)
    destinos = config.destinatarios if config.habilitado else ()
    recuperar_envios(envios, accion, usuario, ahora, Q(destinatario__in=destinos))


def recuperar_envios(envios, accion, usuario, ahora, reintentables):
    expirar(envios, ahora)
    if accion == "reintentar":
        actualizados = envios.filter(
            reintentables,
            estado=Estado.DEFINITIVO,
            envio_autorizado=False,
        ).update(
            estado=Estado.PENDIENTE,
            proximo_intento=None,
            reserva=None,
            error="",
            ultimo_resultado="",
            limite_intentos=F("intentos") + 1,
            recuperado_por=usuario,
            recuperado_en=ahora,
            recuperacion=accion,
        )
    elif accion == "conciliar":
        actualizados = envios.filter(estado=Estado.INCIERTO).update(
            estado=Estado.ENVIADO,
            confirmado_en=ahora,
            error="",
            recuperado_por=usuario,
            recuperado_en=ahora,
            recuperacion=accion,
        )
    else:
        actualizados = 0
    if not actualizados:
        raise ConflictoCorreo


def contexto_envios(sesion, usuario):
    config = settings.CORREO_CIERRE
    ahora = timezone.now()
    puede_recuperar = usuario.has_perm(RECUPERAR_CORREO)
    envios = list(sesion.envios_cierre.order_by("destinatario"))
    for envio in envios:
        estado_visible(envio, ahora)
        envio.reintentar = (
            puede_recuperar
            and config.habilitado
            and envio.estado == Estado.DEFINITIVO
            and not envio.envio_autorizado
            and envio.destinatario in config.destinatarios
        )
        envio.conciliar = puede_recuperar and envio.estado == Estado.INCIERTO
    return {
        "habilitado": config.habilitado,
        "envios": envios,
    }


def estado_visible(envio, ahora):
    if envio.estado == Estado.PROCESANDO and envio.reserva_hasta <= ahora:
        if envio.envio_autorizado:
            envio.estado, envio.error = Estado.INCIERTO, "confirmacion_ausente"
        else:
            envio.estado = (
                Estado.DEFINITIVO
                if envio.intentos >= envio.limite_intentos
                else Estado.RECUPERABLE
            )
            envio.error = "reserva_vencida"
    envio.mensaje_error = ERRORES.get(envio.error, "")
