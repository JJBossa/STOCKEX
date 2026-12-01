import pytest
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.models import Permission
from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from pytest_django.asserts import assertContains, assertNotContains, assertRedirects

from inventario.models import PreferenciasOperativas

pytestmark = pytest.mark.django_db
CLAVE = "Prueba-local-STK09B1A!"
ERROR_CREDENCIALES = "El usuario o la contraseña son incorrectos."
ERRORES_REQUERIDOS = {
    "username": "Ingresa tu nombre de usuario.",
    "password": "Ingresa tu contraseña.",
}


@pytest.fixture
def vendedor_login(django_user_model):
    usuario = django_user_model.objects.create_user("vendedor-login", password=CLAVE)
    usuario.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="inventario", codename="view_producto"
        )
    )
    return usuario


@pytest.mark.parametrize(
    ("usuario", "clave", "campos"),
    [
        ("", CLAVE, {"username"}),
        ("vendedor-login", "", {"password"}),
        ("", "", {"username", "password"}),
    ],
)
def test_campos_requeridos(client, usuario, clave, campos):
    respuesta = client.post(reverse("login"), {"username": usuario, "password": clave})
    assert respuesta.status_code == 200
    formulario = respuesta.context["form"]
    assert set(formulario.errors) == campos
    for campo in campos:
        assert formulario.errors[campo] == [ERRORES_REQUERIDOS[campo]]
        assertContains(respuesta, f'aria-describedby="id_{campo}_error"')
        assertContains(respuesta, f'id="id_{campo}_error"')
        assertContains(respuesta, ERRORES_REQUERIDOS[campo])
    assertNotContains(respuesta, 'id="stockex-login-error"')
    assert SESSION_KEY not in client.session


def test_error_generico_equivalente_para_credenciales_invalidas(client, vendedor_login):
    intentos = [
        ("usuario-inexistente", CLAVE),
        (vendedor_login.username, "Clave-incorrecta-sintetica!"),
        (vendedor_login.username, CLAVE),
    ]
    for indice, (usuario, clave) in enumerate(intentos):
        if indice == 2:
            vendedor_login.is_active = False
            vendedor_login.save(update_fields=["is_active"])
        respuesta = client.post(
            reverse("login"), {"username": usuario, "password": clave}
        )
        assert respuesta.status_code == 200
        assert respuesta.context["form"].errors == {"__all__": [ERROR_CREDENCIALES]}
        assertContains(respuesta, ERROR_CREDENCIALES, count=1)
        assertNotContains(respuesta, 'aria-invalid="true"')
        assertNotContains(respuesta, 'aria-describedby="stockex-login-error"')
        assertContains(respuesta, f'value="{usuario}"')
        assertContains(respuesta, 'autocomplete="current-password"')
        assertNotContains(respuesta, clave)
        assert SESSION_KEY not in client.session


@pytest.mark.parametrize(
    ("siguiente", "destino"),
    [
        ("/productos/?vista=lista#catalogo", "/productos/?vista=lista#catalogo"),
        ("/usuarios/", "/"),
        ("https://ejemplo.invalid/productos/", "/"),
    ],
)
def test_inicio_sesion_y_next(client, vendedor_login, siguiente, destino):
    ruta = reverse("login")
    assertContains(client.get(ruta, {"next": siguiente}), f'value="{siguiente}"')
    respuesta = client.post(
        ruta,
        {"username": vendedor_login.username, "password": CLAVE, "next": siguiente},
    )
    assertRedirects(respuesta, destino, fetch_redirect_response=False)
    assert client.session[SESSION_KEY] == str(vendedor_login.pk)


def test_pantalla_personalizada_y_loader(client, vendedor_login):
    PreferenciasOperativas.objects.create(
        usuario=vendedor_login,
        pantalla_inicial="productos",
        loader_habilitado=True,
        mensaje_bienvenida="Bienvenida de prueba",
    )
    ruta = reverse("login")
    assertNotContains(client.get(ruta), 'id="stockex-bienvenida"')
    respuesta = client.post(
        ruta, {"username": vendedor_login.username, "password": CLAVE}
    )
    assertRedirects(respuesta, "/productos/", fetch_redirect_response=False)
    bienvenida = client.get(respuesta.url)
    assertContains(bienvenida, 'id="stockex-bienvenida"')
    assertContains(bienvenida, "stockex-bienvenida-spinner")
    assertContains(bienvenida, "Bienvenida de prueba")
    assertNotContains(client.get(respuesta.url), 'id="stockex-bienvenida"')


def test_login_requiere_csrf(vendedor_login):
    navegador = Client(enforce_csrf_checks=True)
    ruta = reverse("login")
    token = navegador.get(ruta).cookies["csrftoken"].value
    datos = {"username": vendedor_login.username, "password": CLAVE}
    assert navegador.post(ruta, datos).status_code == 403
    assert SESSION_KEY not in navegador.session
    respuesta = navegador.post(ruta, {**datos, "csrfmiddlewaretoken": token})
    assertRedirects(respuesta, "/", fetch_redirect_response=False)
    assert navegador.session[SESSION_KEY] == str(vendedor_login.pk)
