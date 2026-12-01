import hmac
import json
import re
from datetime import datetime, timedelta, timezone as utc

from django.conf import settings
from django.db import OperationalError
from django.http import HttpResponse, JsonResponse
from django.http.request import UnreadablePostError
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_POST

from . import caja, correo_cierre, correo_documentos
from .access import permiso_requerido
from .bloqueo_caja import sqlite_ocupado
from .mensaje_cierre import mensaje_cierre
from .models import SolicitudCorreoCierre
from .peticion_financiera import constante_invalida, objeto_json, uuid_v4

VENTANA_FIRMA = 300
LIMITE_CUERPO = 4096


def firma_valida(request, secreto, cuerpo, ahora):
    fecha = request.headers.get("X-Stockex-Timestamp", "")
    nonce = request.headers.get("X-Stockex-Nonce", "")
    firma = request.headers.get("X-Stockex-Signature", "")
    try:
        uuid = uuid_v4(nonce)
    except ValueError:
        return None
    if (
        nonce != str(uuid)
        or not re.fullmatch(r"[0-9]{10}", fecha)
        or abs(int(ahora.timestamp()) - int(fecha)) >= VENTANA_FIRMA
        or not re.fullmatch(r"[0-9a-f]{64}", firma)
    ):
        return None
    prefijo = f"POST\n{request.path_info}\n{fecha}\n{nonce}\n".encode("ascii")
    esperada = hmac.digest(secreto.encode("ascii"), prefijo + cuerpo, "sha256").hex()
    if not hmac.compare_digest(firma, esperada):
        return None
    vence = datetime.fromtimestamp(int(fecha), utc.utc) + timedelta(
        seconds=VENTANA_FIRMA
    )
    return uuid, vence


def contrato(operacion, cuerpo):
    datos = json.loads(
        cuerpo.decode("utf-8"),
        object_pairs_hook=objeto_json,
        parse_constant=constante_invalida,
    )
    campos = {
        "reservar": set(),
        "iniciar": {"id", "reserva"},
        "confirmar": {"id", "reserva", "resultado"},
    }[operacion]
    if operacion == "reservar" and isinstance(datos, dict):
        if datos.keys() == {"documentos"} and datos["documentos"] is True:
            return {"documentos": True}
    if not isinstance(datos, dict) or datos.keys() != campos:
        raise ValueError
    if operacion == "reservar":
        return {}
    resultado = datos.get("resultado")
    if operacion == "confirmar" and (
        not isinstance(resultado, str) or resultado not in correo_cierre.RESULTADOS
    ):
        raise ValueError
    params = {"pk": uuid_v4(datos["id"]), "token": uuid_v4(datos["reserva"])}
    if operacion == "confirmar":
        params["codigo"] = resultado
    return params


def procesar(operacion, params, ahora):
    if operacion == "iniciar":
        correo_cierre.iniciar(ahora=ahora, **params)
        return HttpResponse(status=204)
    if operacion == "confirmar":
        correo_cierre.confirmar(ahora=ahora, **params)
        return HttpResponse(status=204)

    SolicitudCorreoCierre.objects.filter(vence_en__lte=ahora).delete()
    envio = correo_cierre.reservar(ahora, **params)
    if envio is None:
        return HttpResponse(status=204)
    if envio.tipo_documento and not correo_documentos.documento_autorizable(envio):
        correo_cierre.confirmar(envio.pk, envio.reserva, "documento", ahora)
        return JsonResponse({"error": "documento_no_disponible"}, status=409)
    try:
        mensaje = (
            correo_documentos.mensaje_documento(envio)
            if envio.tipo_documento
            else mensaje_cierre(envio)
        )
    except (KeyError, TypeError, ValueError):
        correo_cierre.confirmar(envio.pk, envio.reserva, "contenido", ahora)
        return JsonResponse({"error": "contenido_invalido"}, status=409)
    return JsonResponse(
        {
            "id": str(envio.pk),
            "reserva": str(envio.reserva),
            "destinatario": envio.destinatario,
            **mensaje,
        }
    )


@never_cache
@csrf_exempt
@require_POST
def integracion(request, operacion):
    config = settings.CORREO_CIERRE
    if not (config.habilitado or config.documentos_habilitados):
        return JsonResponse({"error": "integracion_deshabilitada"}, status=404)
    if not request.is_secure():
        return JsonResponse({"error": "https_requerido"}, status=403)
    if request.GET:
        return JsonResponse({"error": "solicitud_invalida"}, status=400)
    if request.content_type != "application/json":
        return JsonResponse({"error": "tipo_de_contenido_invalido"}, status=415)
    try:
        cuerpo = request.read(LIMITE_CUERPO + 1)
    except UnreadablePostError:
        return JsonResponse({"error": "solicitud_invalida"}, status=400)
    if len(cuerpo) > LIMITE_CUERPO:
        return JsonResponse({"error": "payload_demasiado_grande"}, status=413)
    ahora = timezone.now()
    autenticacion = firma_valida(request, config.secreto, cuerpo, ahora)
    if autenticacion is None:
        return JsonResponse({"error": "firma_invalida"}, status=401)
    try:
        params = contrato(operacion, cuerpo)
    except (ValueError, RecursionError):
        return JsonResponse({"error": "solicitud_invalida"}, status=400)

    nonce, vence = autenticacion
    try:
        _, creado = SolicitudCorreoCierre.objects.get_or_create(
            nonce=nonce, defaults={"vence_en": vence}
        )
        if not creado:
            return JsonResponse({"error": "solicitud_repetida"}, status=409)
        return procesar(operacion, params, ahora)
    except correo_cierre.ConflictoCorreo:
        return JsonResponse({"error": "reserva_no_vigente"}, status=409)
    except OperationalError as error:
        if not sqlite_ocupado(error):
            raise
        return JsonResponse({"error": "base_ocupada"}, status=503)


def error_operativo(request, mensaje, estado):
    return render(
        request,
        "inventario/caja/error.html",
        {"mensaje": mensaje},
        status=estado,
    )


@never_cache
@permiso_requerido(caja.CONSULTAR_CIERRES)
@permiso_requerido(correo_cierre.CONSULTAR_CORREO)
@permiso_requerido(correo_cierre.RECUPERAR_CORREO)
@require_POST
@csrf_protect
def recuperar(request, sesion_id, envio_id):
    formulario = request.POST
    accion = formulario.get("accion")
    if not (
        request.content_type == "application/x-www-form-urlencoded"
        and all(len(formulario.getlist(campo)) == 1 for campo in formulario)
        and (
            (
                accion == "reintentar"
                and formulario.keys() <= {"accion", "csrfmiddlewaretoken"}
            )
            or (
                accion == "conciliar"
                and formulario.keys() <= {"accion", "csrfmiddlewaretoken", "evidencia"}
                and formulario.get("evidencia") == "confirmada"
            )
        )
    ):
        return error_operativo(request, "Comprueba los datos de recuperación.", 400)
    try:
        caja.consultar_cierre(request.user, sesion_id)
        correo_cierre.recuperar(
            sesion_id, envio_id, accion, request.user, timezone.now()
        )
    except caja.ErrorCaja as error:
        return error_operativo(request, error.datos["mensaje"], error.estado)
    except correo_cierre.ConflictoCorreo:
        return error_operativo(request, "El estado actual impide esta acción.", 409)
    except OperationalError as error:
        if not sqlite_ocupado(error):
            raise
        return error_operativo(request, "La base está ocupada. Vuelve a intentar.", 503)
    return HttpResponse(
        status=303,
        headers={"Location": reverse("caja_historial_detalle", args=[sesion_id])},
    )
