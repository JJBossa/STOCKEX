from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


def referencia_sesion(request):
    if not request.user.is_authenticated or not request.session.session_key:
        return ""
    return salted_hmac(
        "stockex.sesion-web.v1", request.session.session_key, algorithm="sha256"
    ).hexdigest()


@never_cache
@require_GET
def verificar_sesion(request):
    referencia = referencia_sesion(request)
    if referencia and constant_time_compare(
        referencia, request.headers.get("X-Stockex-Session", "")
    ):
        return HttpResponse(status=204)
    return HttpResponse(status=403)


class CachePrivadaWeb:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        tipo = respuesta.headers.get("Content-Type", "")
        if (
            tipo.startswith(("text/html", "application/json"))
            or "Content-Disposition" in respuesta.headers
        ) and request.user.is_authenticated:
            add_never_cache_headers(respuesta)
        return respuesta
