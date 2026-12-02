from urllib.parse import urljoin, urlsplit

from django import template
from django.conf import settings
from django.templatetags.static import static

from control_stock.origen_publico import origen_https

register = template.Library()


@register.simple_tag
def url_logo_correo():
    origen = settings.STOCKEX_PUBLIC_ORIGIN
    if not origen:
        return ""

    ruta = static("branding/stk-brand-01/stockex-logo-dark.png")
    if ruta.startswith("//"):
        return ""
    try:
        url = urljoin(f"{origen}/", ruta)
        destino = urlsplit(url)
    except ValueError:
        return ""
    if not origen_https(f"{destino.scheme}://{destino.netloc}"):
        return ""
    return url
