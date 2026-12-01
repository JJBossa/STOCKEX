import re
from dataclasses import dataclass, field

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_email


@dataclass(frozen=True)
class ConfigCorreoCierre:
    habilitado: bool = False
    destinatarios: tuple[str, ...] = ()
    comercio: str = "La Previa"
    proveedor: str = "apps_script"
    secreto: str = field(default="", repr=False)
    max_intentos: int = 5
    reserva_segundos: int = 600
    reintento_minutos: int = 30
    documentos_habilitados: bool = False


def correo_cierre_desde_entorno(entorno):
    def leer(campo, defecto):
        return entorno.get(f"CIERRE_CORREO_{campo}", defecto)

    def limite(campo, defecto, minimo, maximo):
        valor = leer(campo, str(defecto))
        if not re.fullmatch(r"[0-9]{1,5}", valor) or not minimo <= int(valor) <= maximo:
            raise ImproperlyConfigured(f"CIERRE_CORREO_{campo} fuera de rango.")
        return int(valor)

    activar = leer("HABILITADO", "false").strip().lower()
    documentos = entorno.get("DOCUMENTOS_CORREO_HABILITADO", "false").strip().lower()
    if activar not in {"true", "false"}:
        raise ImproperlyConfigured("CIERRE_CORREO_HABILITADO debe ser true o false.")
    if documentos not in {"true", "false"}:
        raise ImproperlyConfigured(
            "DOCUMENTOS_CORREO_HABILITADO debe ser true o false."
        )
    if activar == documentos == "false":
        return ConfigCorreoCierre()

    destinatarios = tuple(
        dict.fromkeys(
            direccion.strip().lower()
            for direccion in leer("DESTINATARIOS", "").split(",")
        )
    )
    if activar == "false":
        destinatarios = ()
    try:
        if len(destinatarios) > 10:
            raise ValidationError("Demasiados destinatarios.")
        for direccion in destinatarios:
            if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~@-]{1,254}", direccion):
                raise ValidationError("Formato inválido.")
            validate_email(direccion)
            if "." not in direccion.rsplit("@", 1)[-1]:
                raise ValidationError("Se requiere un dominio completo.")
    except ValidationError:
        raise ImproperlyConfigured("CIERRE_CORREO_DESTINATARIOS inválido.") from None

    comercio = leer("COMERCIO", "La Previa").strip()
    proveedor = leer("PROVEEDOR", "apps_script")
    secreto = leer("SECRETO", "")
    if not 1 <= len(comercio) <= 80 or not comercio.isprintable():
        raise ImproperlyConfigured("CIERRE_CORREO_COMERCIO inválido.")
    if proveedor != "apps_script":
        raise ImproperlyConfigured("CIERRE_CORREO_PROVEEDOR inválido.")
    if not re.fullmatch(r"[0-9a-f]{64}", secreto):
        raise ImproperlyConfigured(
            "CIERRE_CORREO_SECRETO requiere 64 dígitos hexadecimales."
        )

    return ConfigCorreoCierre(
        habilitado=activar == "true",
        documentos_habilitados=documentos == "true",
        destinatarios=destinatarios,
        comercio=comercio,
        proveedor=proveedor,
        secreto=secreto,
        max_intentos=limite("MAX_INTENTOS", 5, 1, 10),
        reserva_segundos=limite("RESERVA_SEGUNDOS", 600, 120, 3600),
        reintento_minutos=limite("REINTENTO_MINUTOS", 30, 15, 1440),
    )
