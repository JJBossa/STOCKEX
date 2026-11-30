import json
import logging
from datetime import datetime, timezone
from secrets import randbelow
from unicodedata import normalize

from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.db.models import F
from django.utils.crypto import salted_hmac
from django.utils.timezone import now

from .models import IntentoAutenticacion

VENTANA_SEGUNDOS = 300
MAX_INTENTOS = 10
logger = logging.getLogger(__name__)


def reservar_intento(request, nombre):
    instante = now()
    ventana = int(instante.timestamp()) // VENTANA_SEGUNDOS
    origen = request.META.get("REMOTE_ADDR", "")
    identidad = normalize("NFKC", nombre[:512]).casefold().strip()
    datos = json.dumps([origen, identidad, ventana], ensure_ascii=True)
    clave = salted_hmac("stockex.acceso.v1", datos, algorithm="sha256").hexdigest()
    vence = datetime.fromtimestamp((ventana + 1) * VENTANA_SEGUNDOS, tz=timezone.utc)
    intentos = IntentoAutenticacion.objects
    _, creado = intentos.get_or_create(clave=clave, defaults={"vence_en": vence})
    if randbelow(64) == 0:
        intentos.filter(vence_en__lte=instante).delete()
    if creado or intentos.filter(clave=clave, cantidad__lt=MAX_INTENTOS).update(
        cantidad=F("cantidad") + 1
    ):
        return clave
    return None


class AutenticacionStockex(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        clave = None
        if request is not None and isinstance(username, str) and password is not None:
            try:
                clave = reservar_intento(request, username)
            except OperationalError as error:
                raise PermissionDenied from error
            if clave is None:
                raise PermissionDenied
        usuario = super().authenticate(request, username, password, **kwargs)
        if usuario is None:
            raise PermissionDenied
        if clave:
            try:
                IntentoAutenticacion.objects.filter(clave=clave, cantidad__gt=0).update(
                    cantidad=F("cantidad") - 1
                )
            except OperationalError:
                logger.warning("No se pudo liberar el cupo de autenticación.")
        return usuario
