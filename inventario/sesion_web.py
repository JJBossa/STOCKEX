from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.views import redirect_to_login
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.staticfiles import finders
from django.http import FileResponse, HttpResponse, HttpResponseRedirect, JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.encoding import iri_to_uri
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST

CLAVE_ARRANQUE = "stockex_arranque_web"
CABECERA_PESTANA = "X-Stockex-Tab"
COOKIE_REFERENCIA = "stockex_referencia_web"
RUTAS_PUBLICAS = {
    "login",
    "login_administracion",
    "trabajador_sesion_web",
    "traspaso_sesion_web",
    "marca_favicon",
    "marca_manifest",
    "correo_cierre_reservar",
    "correo_cierre_iniciar",
    "correo_cierre_confirmar",
}


def sesion_del_arranque(request):
    return (
        request.session.session_key
        and request.session.get(CLAVE_ARRANQUE) == settings.STOCKEX_WEB_BOOT_ID
    )


def credencial_pestana(request):
    return salted_hmac(
        "stockex.pestana-web.v1",
        f"{settings.STOCKEX_WEB_BOOT_ID}:{request.session.session_key}",
        algorithm="sha256",
    ).hexdigest()


def pestana_autorizada(request):
    return bool(
        request.user.is_authenticated
        and sesion_del_arranque(request)
        and constant_time_compare(
            credencial_pestana(request), request.headers.get(CABECERA_PESTANA, "")
        )
    )


def iniciar_sesion(request, usuario):
    anterior = request.user
    vigente = sesion_del_arranque(request)
    if not vigente or anterior.pk != usuario.pk:
        if anterior.is_authenticated and not vigente:
            request.session.flush()
        login(request, usuario)
        if not request.session.session_key:
            request.session.cycle_key()
        request.session[CLAVE_ARRANQUE] = settings.STOCKEX_WEB_BOOT_ID


def respuesta_entrada(request, destino):
    if request.headers.get("X-Stockex-Worker") == "1":
        respuesta = HttpResponse(
            status=200, headers={"X-Stockex-Next": iri_to_uri(destino)}
        )
    else:
        respuesta = HttpResponseRedirect(destino)
    respuesta[CABECERA_PESTANA] = credencial_pestana(request)
    return respuesta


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


@never_cache
@require_GET
def verificar_sesion(request):
    referencia = referencia_sesion(request)
    if not (
        referencia
        and sesion_del_arranque(request)
        and constant_time_compare(
            referencia, request.headers.get("X-Stockex-Session", "")
        )
    ):
        return HttpResponse(status=403, headers={"X-Stockex-Session-State": "invalida"})
    if not pestana_autorizada(request):
        return HttpResponse(status=403, headers={"X-Stockex-Session-State": "pestana"})
    return HttpResponse(status=204)


@never_cache
@require_GET
def trabajador_sesion_web(request):
    ruta = finders.find("js/trabajador-sesion-web.js")
    return FileResponse(open(ruta, "rb"), content_type="text/javascript")


@sensitive_post_parameters()
@never_cache
@require_POST
def traspaso_sesion_web(request):
    # Un trabajador sin control no puede entregar una navegación autorizada.
    return HttpResponse("Vuelve a la página anterior y vuelve a intentar.", status=400)


class CachePrivadaWeb:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if request.user.is_authenticated:
            add_never_cache_headers(respuesta)
        return respuesta

    def process_view(self, request, view_func, view_args, view_kwargs):
        ruta = request.resolver_match
        if ruta.url_name in RUTAS_PUBLICAS or ruta.url_name == "verificar_sesion":
            return None
        if pestana_autorizada(request):
            return None
        if ruta.namespace == "api":
            # SessionAuthentication omite esta cookie. JWT sigue su flujo normal.
            request.user = AnonymousUser()
            return None
        if not request.user.is_authenticated and not request.path.startswith(
            settings.MEDIA_URL
        ):
            return None
        if request.method in ("GET", "HEAD") and (
            request.headers.get("Sec-Fetch-Dest") == "document"
            or "text/html" in request.headers.get("Accept", "")
            or not request.headers.get("Sec-Fetch-Mode")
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
