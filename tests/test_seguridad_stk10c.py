from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import Permission
from django.db import DatabaseError, connection, connections
from django.test import RequestFactory

from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from django.utils import timezone

from inventario.autenticacion import MAX_INTENTOS, reservar_intento
from inventario.models import IntentoAutenticacion, NotificacionUsuario
from inventario.sesion_web import COOKIE_REFERENCIA

pytestmark = pytest.mark.django_db


def test_limite_de_acceso_compartido_y_expiracion(normal_user):
    instante = timezone.now()
    fabrica = RequestFactory()
    for _ in range(MAX_INTENTOS):
        solicitud = fabrica.post("/login/", REMOTE_ADDR="192.0.2.10")
        with patch("inventario.autenticacion.now", return_value=instante):
            assert (
                authenticate(
                    solicitud, username=normal_user.username, password="errónea"
                )
                is None
            )
    assert IntentoAutenticacion.objects.get().cantidad == MAX_INTENTOS

    with patch("inventario.autenticacion.now", return_value=instante):
        assert (
            authenticate(
                solicitud, username=normal_user.username, password="testpass123"
            )
            is None
        )
        otro_origen = fabrica.post("/login/", REMOTE_ADDR="192.0.2.20")
        assert (
            authenticate(
                otro_origen, username=normal_user.username, password="testpass123"
            )
            == normal_user
        )

    with patch(
        "inventario.autenticacion.now", return_value=instante + timedelta(minutes=5)
    ):
        assert (
            authenticate(
                solicitud, username=normal_user.username, password="testpass123"
            )
            == normal_user
        )


def test_sesion_web_vinculada_al_inicio_autenticado(client, admin_user, normal_user):
    ruta = reverse("verificar_sesion")
    client.force_login(admin_user)
    inicio = client.get(reverse("inicio"))
    assert "no-store" in inicio["Cache-Control"]
    assert "private" in inicio["Cache-Control"]
    from inventario.sesion_web import referencia_sesion

    referencia = referencia_sesion(inicio.wsgi_request)
    assert referencia and referencia != client.session.session_key
    assert (
        client.get(ruta, headers={"X-Stockex-Session": referencia}).status_code == 204
    )
    client.logout()
    assert (
        client.get(ruta, headers={"X-Stockex-Session": referencia}).status_code == 403
    )
    client.force_login(normal_user)
    assert (
        client.get(ruta, headers={"X-Stockex-Session": referencia}).status_code == 403
    )


def test_referencia_visual_cambia_con_cookie_y_no_autentica(normal_user):
    client = Client()
    entrada = client.post(
        reverse("login"), {"username": normal_user.username, "password": "testpass123"}
    )
    cookie = entrada.cookies[COOKIE_REFERENCIA]
    sesion = entrada.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie.value != sesion.value
    assert not cookie["httponly"] and sesion["httponly"]
    for atributo in ("secure", "samesite", "domain", "path", "expires"):
        assert cookie[atributo] == sesion[atributo]

    ruta = reverse("verificar_sesion")
    cabeceras = {"X-Stockex-Session": cookie.value}
    verificada = client.get(ruta, headers=cabeceras)
    assert verificada.status_code == 204 and COOKIE_REFERENCIA not in verificada.cookies
    sin_pestana = client.get(ruta, headers={**cabeceras, "X-Stockex-Tab": ""})
    assert sin_pestana.status_code == 204
    sin_cookie = Client()
    assert (
        sin_cookie.get(
            ruta, headers={**cabeceras, "X-Stockex-Tab": cookie.value}
        ).status_code
        == 403
    )
    sin_cookie.cookies[settings.SESSION_COOKIE_NAME] = "sesion-inexistente"
    assert sin_cookie.get(reverse("inicio"), headers=cabeceras).status_code == 302
    referencia_anterior = client.get(
        ruta, headers={"X-Stockex-Session": "referencia-de-otra-sesion"}
    )
    assert referencia_anterior.status_code == 403
    assert referencia_anterior["X-Stockex-Session-State"] == "invalida"

    salida = client.post(reverse("logout"))
    assert salida.cookies[COOKIE_REFERENCIA]["max-age"] == 0
    assert salida.cookies[settings.SESSION_COOKIE_NAME]["max-age"] == 0


def test_notificaciones_se_escriben_por_post_con_csrf(admin_user, normal_user):
    propio = NotificacionUsuario.objects.create(
        usuario=normal_user, tipo="stock_bajo", titulo="Sintética", mensaje="Mensaje"
    )
    ajeno = NotificacionUsuario.objects.create(
        usuario=admin_user, tipo="stock_bajo", titulo="Sintética", mensaje="Mensaje"
    )
    client = Client(enforce_csrf_checks=True)
    client.force_login(normal_user)
    client.get(reverse("centro_notificaciones"))
    ruta = reverse("marcar_notificacion_leida", args=[propio.pk])
    assert client.get(ruta).status_code == 405
    assert client.get(reverse("marcar_todas_leidas")).status_code == 405
    assert client.post(ruta).status_code == 403
    headers = {"X-CSRFToken": client.cookies["csrftoken"].value}
    assert (
        client.post(
            reverse("marcar_notificacion_leida", args=[ajeno.pk]), headers=headers
        ).status_code
        == 404
    )
    assert not NotificacionUsuario.objects.filter(leida=True).exists()
    assert client.post(ruta, headers=headers).status_code == 200
    assert list(
        NotificacionUsuario.objects.filter(leida=True).values_list("pk", flat=True)
    ) == [propio.pk]


def test_busquedas_respetan_permiso_revocado_y_ocultan_errores(
    client, normal_user, producto
):
    permiso = Permission.objects.get(codename="view_producto")
    normal_user.user_permissions.add(permiso)
    client.force_login(normal_user)
    consulta = {"q": producto.sku}
    ruta = reverse("buscar_productos_api")
    global_api = reverse("busqueda_global_api")
    assert client.get(ruta, consulta).json()["productos"][0]["id"] == producto.pk
    assert client.get(global_api, consulta).json()["resultados"][0]["id"] == producto.pk
    with patch(
        "inventario.views_api.Producto.objects.filter",
        side_effect=DatabaseError("detalle sintético"),
    ):
        respuesta = client.get(ruta, consulta)
    assert respuesta.status_code == 503
    assert "detalle sintético" not in respuesta.content.decode()
    normal_user.user_permissions.remove(permiso)
    assert client.get(ruta, consulta).status_code == 403
    assert client.get(global_api, consulta).json()["resultados"] == []


@pytest.mark.django_db(transaction=True)
def test_cupo_compartido_entre_conexiones_postgresql():
    if connection.vendor != "postgresql":
        pytest.skip("Requiere conexiones concurrentes de PostgreSQL.")
    instante = timezone.now()
    fabrica = RequestFactory()
    barrera = Barrier(MAX_INTENTOS + 2)

    def reservar(_):
        try:
            solicitud = fabrica.post("/login/", REMOTE_ADDR="192.0.2.10")
            barrera.wait(timeout=10)
            return reservar_intento(solicitud, "cuenta-sintetica")
        finally:
            connections.close_all()

    with patch("inventario.autenticacion.now", return_value=instante):
        with ThreadPoolExecutor(max_workers=MAX_INTENTOS + 2) as equipo:
            reservas = list(equipo.map(reservar, range(MAX_INTENTOS + 2)))
    assert sum(reserva is not None for reserva in reservas) == MAX_INTENTOS
    assert IntentoAutenticacion.objects.get().cantidad == MAX_INTENTOS


def test_transiciones_administrativas_exigen_post_y_csrf(admin_user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin_user)
    for nombre in (
        "aprobar_ajuste",
        "rechazar_ajuste",
        "completar_transferencia",
        "ejecutar_reporte_ahora",
    ):
        ruta = reverse(nombre, args=[1])
        assert client.get(ruta).status_code == 405
        assert client.post(ruta).status_code == 403


def test_cuenta_desactivada_y_sesion_expirada_no_reviven(client, admin_user):
    from django.contrib.sessions.models import Session

    inicio = reverse("inicio")
    client.force_login(admin_user)
    cookie = client.cookies[settings.SESSION_COOKIE_NAME].value
    admin_user.is_active = False
    admin_user.save(update_fields=["is_active"])
    assert client.get(inicio).status_code == 302

    admin_user.is_active = True
    admin_user.save(update_fields=["is_active"])
    client.cookies[settings.SESSION_COOKIE_NAME] = cookie
    assert client.get(inicio).status_code == 302

    client.force_login(admin_user)
    Session.objects.filter(session_key=client.session.session_key).update(
        expire_date=timezone.now() - timedelta(seconds=1)
    )
    assert client.get(reverse("admin:index")).status_code == 302


def test_jwt_no_depende_de_una_cookie_de_otro_arranque(client, admin_user, settings):
    from rest_framework_simplejwt.tokens import AccessToken

    settings.STOCKEX_WEB_BOOT_ID = "antes"
    client.force_login(admin_user)
    token = AccessToken.for_user(admin_user)
    settings.STOCKEX_WEB_BOOT_ID = "después"
    respuesta = client.get(
        reverse("api:producto-list"), headers={"Authorization": f"Bearer {token}"}
    )
    assert respuesta.status_code == 200
    assert "no-store" in respuesta["Cache-Control"]
    assert client.get(reverse("api:producto-list")).status_code == 403
