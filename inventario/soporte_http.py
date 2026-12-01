from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers

from .soporte_imagenes import MAX_CUERPO


class LimiteCargaSoporte:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if (
            request.method == "POST"
            and request.resolver_match.url_name == "soporte_nuevo"
        ):
            try:
                longitud = int(request.META.get("CONTENT_LENGTH") or "0")
            except ValueError:
                longitud = MAX_CUERPO + 1
            if longitud > MAX_CUERPO:
                respuesta = HttpResponse(
                    "La carga es demasiado grande. Selecciona hasta 3 imágenes de 5 MiB cada una.",
                    status=413,
                    content_type="text/plain; charset=utf-8",
                )
                add_never_cache_headers(respuesta)
                return respuesta
        return None
