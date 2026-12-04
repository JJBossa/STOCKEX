from django.conf import settings
from django.contrib.auth import SESSION_KEY, login, logout
from django.contrib.auth.views import redirect_to_login
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.staticfiles import finders
from django.http import FileResponse, HttpResponse, JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

CLAVE_ARRANQUE = "stockex_arranque_web"
COOKIE_REFERENCIA = "stockex_referencia_web"


def iniciar_sesion(request, usuario):
    login(request, usuario)
    request.session[CLAVE_ARRANQUE] = settings.STOCKEX_WEB_BOOT_ID


def referencia_sesion(request):
    if not request.user.is_authenticated or not request.session.session_key:
        return ""
    return salted_hmac(
        "stockex.sesion-web.v1", request.session.session_key, algorithm="sha256"
    ).hexdigest()


class SesionConReferenciaWeb(SessionMiddleware):
    def process_response(self, request, response):
        response = super().process_response(request, response)
        cookie = response.cookies.get(settings.SESSION_COOKIE_NAME)
        if cookie is None:
            return response
        # Solo cambia junto a la cookie de sesión, incluso si llegan respuestas en otro orden.
        referencia = referencia_sesion(request) if cookie.value else ""
        if referencia:
            response.set_cookie(
                COOKIE_REFERENCIA,
                referencia,
                expires=cookie["expires"] or None,
                path=cookie["path"],
                domain=cookie["domain"] or None,
                secure=bool(cookie["secure"]),
                samesite=cookie["samesite"] or None,
            )
        else:
            response.delete_cookie(
                COOKIE_REFERENCIA,
                path=cookie["path"],
                domain=cookie["domain"] or None,
                samesite=cookie["samesite"] or None,
            )
        return response


def sesion_coincide(request):
    referencia = referencia_sesion(request)
    return bool(
        referencia
        and constant_time_compare(
            referencia, request.headers.get("X-Stockex-Session", "")
        )
    )


@never_cache
@require_GET
def verificar_sesion(request):
    if not sesion_coincide(request):
        return HttpResponse(status=403, headers={"X-Stockex-Session-State": "invalida"})
    return HttpResponse(status=204)


@never_cache
@require_GET
def trabajador_sesion_web(request):
    ruta = finders.find("js/trabajador-sesion-web.js")
    return FileResponse(open(ruta, "rb"), content_type="text/javascript")


class CachePrivadaWeb:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tenia_sesion = SESSION_KEY in request.session
        autenticado = request.user.is_authenticated
        revocada = tenia_sesion and (
            not autenticado
            or not request.user.is_active
            or request.session.get(CLAVE_ARRANQUE) != settings.STOCKEX_WEB_BOOT_ID
        )
        if revocada:
            # Django REST Framework recibe un usuario anónimo para SessionAuthentication.
            # JWT y la autenticación HMAC conservan su flujo independiente.
            logout(request)

        respuesta = self.get_response(request)
        if (
            settings.SESSION_COOKIE_NAME in request.COOKIES
            or request.user.is_authenticated
        ):
            add_never_cache_headers(respuesta)
        return respuesta

    def process_view(self, request, view_func, view_args, view_kwargs):
        # También protege el servidor de archivos de desarrollo, que no usa decoradores.
        if request.user.is_authenticated or not request.path.startswith(
            settings.MEDIA_URL
        ):
            return None
        modo = request.headers.get("Sec-Fetch-Mode")
        if request.method in ("GET", "HEAD") and (
            request.headers.get("Sec-Fetch-Dest") == "document"
            or "text/html" in request.headers.get("Accept", "")
            or not modo
        ):
            respuesta = redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        else:
            respuesta = JsonResponse(
                {
                    "error": "Vuelve a iniciar sesión para continuar.",
                    "codigo": "sesion_web",
                },
                status=403,
            )
        add_never_cache_headers(respuesta)
        return respuesta
