from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import DomainNameValidator, URLValidator

validar_url_https = URLValidator(schemes=["https"])
validar_dominio = DomainNameValidator()


def origen_https(valor):
    valor = valor.strip()
    try:
        validar_url_https(valor)
        url = urlsplit(valor)
        validar_dominio(url.hostname)
        puerto = url.port
    except (ValidationError, ValueError):
        return ""

    if (
        url.username is not None
        or url.path not in ("", "/")
        or "?" in valor
        or "#" in valor
        or puerto == 0
        or url.hostname.rstrip(".").endswith((".localhost", ".local", ".internal"))
    ):
        return ""
    return f"https://{url.netloc.lower()}"


def origen_publico_desde_entorno(entorno):
    explicito = entorno.get("STOCKEX_PUBLIC_ORIGIN", "").strip()
    return origen_https(explicito or entorno.get("RENDER_EXTERNAL_URL", ""))
