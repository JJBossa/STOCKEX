from datetime import datetime, timezone
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from django.conf import settings as ajustes
from django.contrib.auth.models import AnonymousUser
from django.core.management import call_command
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.test import Client, RequestFactory
from django.urls import reverse

from control_stock.origen_publico import origen_publico_desde_entorno
from inventario.correo_documentos import mensaje_documento
from inventario.mensaje_cierre import mensaje_cierre
from inventario.models import EnvioCierreCaja

RENDER = "https://stockex-3wjf.onrender.com"
PERSONALIZADO = "https://stockex.example.com"
MARCA = "branding/stk-brand-01/"
LOGO = MARCA + "stockex-logo-dark.png"
ICO = MARCA + "stockex-favicon.ico"


@pytest.mark.parametrize(
    ("entorno", "esperado"),
    [
        ({"RENDER_EXTERNAL_URL": RENDER + "/"}, RENDER),
        ({"STOCKEX_PUBLIC_ORIGIN": "  ", "RENDER_EXTERNAL_URL": RENDER}, RENDER),
        (
            {
                "STOCKEX_PUBLIC_ORIGIN": " HTTPS://STOCKEX.EXAMPLE.COM/ ",
                "RENDER_EXTERNAL_URL": RENDER,
            },
            PERSONALIZADO,
        ),
        ({"STOCKEX_PUBLIC_ORIGIN": PERSONALIZADO}, PERSONALIZADO),
        ({}, ""),
        ({"RENDER_EXTERNAL_URL": "http://stockex-3wjf.onrender.com"}, ""),
    ],
)
def test_origen_publico_desde_entorno(entorno, esperado):
    assert origen_publico_desde_entorno(entorno) == esperado


@pytest.mark.parametrize(
    "origen",
    [
        "//stockex.example.com",
        "http://stockex.example.com",
        "https://usuario:clave@stockex.example.com",
        "https://stockex.example.com/acceso",
        "https://stockex.example.com/?",
        "https://stockex.example.com/#marca",
        "https://stockex.example.com:65536",
        "https://stockex.example.com\n.otro.example.com",
        "https://localhost",
        "https://192.168.10.1",
        "https://stockex.local",
    ],
)
def test_origen_publico_invalido_no_renderiza_url_de_respaldo(origen):
    assert not origen_publico_desde_entorno(
        {"STOCKEX_PUBLIC_ORIGIN": origen, "RENDER_EXTERNAL_URL": RENDER}
    )


def correos_de_prueba():
    momento = datetime(2026, 12, 2, 18, tzinfo=timezone.utc)
    sesion = SimpleNamespace(
        pk=17,
        resumen_cierre={},
        abierta_en=momento,
        cerrada_en=momento,
        propietario_id=None,
        observaciones_cierre="",
        efectivo_contado=0,
    )
    yield mensaje_cierre(
        SimpleNamespace(
            pk=1,
            comercio="La Previa",
            responsable_apertura="Vendedor",
            responsable_cierre="Vendedor",
            sesion=sesion,
        )
    )
    for tipo in (
        EnvioCierreCaja.TipoDocumento.COTIZACION,
        EnvioCierreCaja.TipoDocumento.VENTA,
    ):
        yield mensaje_documento(
            EnvioCierreCaja(
                pk=1,
                comercio="La Previa",
                documento_id=5,
                numero_documento="PRUEBA-05",
                tipo_documento=tipo,
                pdf=b"%PDF-1.4 prueba",
            )
        )


@pytest.mark.parametrize(
    "entorno",
    [
        {"RENDER_EXTERNAL_URL": RENDER},
        {"STOCKEX_PUBLIC_ORIGIN": PERSONALIZADO + "/", "RENDER_EXTERNAL_URL": RENDER},
        {},
        {
            "STOCKEX_PUBLIC_ORIGIN": "http://stockex.example.com",
            "RENDER_EXTERNAL_URL": RENDER,
        },
    ],
)
def test_marca_en_cierre_cotizacion_y_comprobante(settings, entorno):
    settings.STOCKEX_PUBLIC_ORIGIN = origen = origen_publico_desde_entorno(entorno)
    for mensaje in correos_de_prueba():
        html = mensaje["html"]
        assert "La Previa" in html
        assert "La Previa" in mensaje["texto"] and "STOCKEX" in mensaje["texto"]
        assert "https://" not in mensaje["texto"]
        if origen:
            assert f'src="{origen}/static/{LOGO}"' in html
            assert 'alt="STOCKEX"' in html
        else:
            assert "<img" not in html
            assert ">STOCKEX</strong>" in html


@pytest.mark.parametrize(
    ("static_url", "origen_estatico"),
    [
        ("https://cdn.example.com/estaticos/", "https://cdn.example.com/estaticos/"),
        ("http://cdn.example.com/estaticos/", ""),
        ("//cdn.example.com/estaticos/", ""),
    ],
)
def test_logo_respeta_configuracion_https_de_estaticos(
    settings, static_url, origen_estatico
):
    settings.STOCKEX_PUBLIC_ORIGIN = PERSONALIZADO
    settings.STATIC_URL = static_url
    html = render_to_string("marca/correo.html")
    if origen_estatico:
        assert f'src="{origen_estatico}{LOGO}"' in html
    else:
        assert "<img" not in html and ">STOCKEX</strong>" in html


def test_el_host_de_la_peticion_no_determina_el_logo(settings):
    settings.STOCKEX_PUBLIC_ORIGIN = ""
    solicitud = RequestFactory().get(
        "/",
        headers={"Host": "otro.example.com", "X-Forwarded-Host": "proxy.example.com"},
    )
    solicitud.user = AnonymousUser()
    html = render_to_string("marca/correo.html", request=solicitud)
    assert "<img" not in html and ">STOCKEX</strong>" in html


@pytest.mark.parametrize("solo_huellas", [False, True])
def test_iconos_publicos_con_collectstatic(
    settings, tmp_path, client, admin_user, solo_huellas
):
    settings.DEBUG = False
    settings.STATIC_ROOT = tmp_path
    settings.STOCKEX_PUBLIC_ORIGIN = PERSONALIZADO
    if solo_huellas:
        settings.STORAGES = {
            **settings.STORAGES,
            "staticfiles": {
                "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
            },
        }
        settings.WHITENOISE_KEEP_ONLY_HASHED_FILES = True
    call_command("collectstatic", verbosity=0, interactive=False)
    ico = static(ICO)
    logo = static(LOGO)
    if solo_huellas:
        assert ico != "/static/" + ICO and logo != "/static/" + LOGO

    anonimo = Client()
    client.force_login(admin_user)
    sin_credencial = Client()
    sin_credencial.cookies.update(client.cookies)
    assert ajustes.SESSION_COOKIE_NAME in sin_credencial.cookies
    privado = reverse("inicio")
    assert client.get(privado, secure=True).status_code == 200
    for visitante in (anonimo, sin_credencial):
        respuesta = visitante.get(privado, secure=True)
        assert respuesta.status_code == 302 and respuesta.url.startswith(
            reverse("login")
        )
    respuesta_api = sin_credencial.get(
        reverse("verificar_sesion"), secure=True, headers={"Sec-Fetch-Mode": "cors"}
    )
    assert respuesta_api.status_code == 403

    for visitante in (anonimo, client, sin_credencial):
        for recarga in ({}, {"Cache-Control": "no-cache", "Pragma": "no-cache"}):
            manifiesto = visitante.get(
                reverse("marca_manifest"),
                secure=True,
                headers={
                    **recarga,
                    "Sec-Fetch-Mode": "cors",
                    "Sec-Fetch-Dest": "manifest",
                },
            )
            assert manifiesto.status_code == 200
            assert manifiesto.headers["Content-Type"] == "application/manifest+json"
            rutas = {
                f"{n}x{n}": static(MARCA + f"stockex-icon-{n}.png") for n in (192, 512)
            }
            assert {i["sizes"]: i["src"] for i in manifiesto.json()["icons"]} == rutas

            favicon = visitante.get(
                reverse("marca_favicon"),
                secure=True,
                headers={
                    **recarga,
                    "Sec-Fetch-Mode": "no-cors",
                    "Sec-Fetch-Dest": "image",
                },
                follow=True,
            )
            assert favicon.redirect_chain == [(ico, 302)]
            assert favicon.status_code == 200
            assert favicon.headers["Content-Type"] == "image/x-icon"
            pngs = [
                *rutas.values(),
                static(MARCA + "stockex-favicon-16x16.png"),
                static(MARCA + "stockex-favicon-32x32.png"),
                static(MARCA + "stockex-apple-touch-icon.png"),
            ]
            for ruta in pngs:
                respuesta = visitante.get(ruta, secure=True, headers=recarga)
                assert respuesta.status_code == 200
                assert respuesta.headers["Content-Type"] == "image/png"

    html = render_to_string("marca/correo.html")
    assert f'src="{PERSONALIZADO}{logo}"' in html
    recurso_correo = anonimo.get(urlsplit(PERSONALIZADO + logo).path, secure=True)
    assert recurso_correo.status_code == 200
    assert recurso_correo.headers["Content-Type"] == "image/png"
