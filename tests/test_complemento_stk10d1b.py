import json

import pytest
from django.conf import settings
from django.test import Client, override_settings
from django.urls import reverse

from inventario.models import (
    Almacen,
    NotificacionUsuario,
    Proveedor,
    StockAlmacen,
    Transferencia,
)

pytestmark = pytest.mark.django_db


def test_cookie_django_autoriza_en_el_arranque_vigente(admin_user):
    login = reverse("login")
    datos = {"username": admin_user.username, "password": "testpass123"}
    navegador = Client()
    clientes = {
        ruta: Client()
        for ruta in (
            reverse("inicio"),
            reverse("api:producto-list"),
            reverse("admin:index"),
        )
    }
    with override_settings(STOCKEX_WEB_BOOT_ID="arranque-1"):
        respuesta = navegador.post(login, datos)
        cookie = respuesta.cookies[settings.SESSION_COOKIE_NAME]
        assert cookie["max-age"] == cookie["expires"] == ""
        assert "X-Stockex-Tab" not in respuesta
        otra_pestana = Client()
        otra_pestana.cookies[settings.SESSION_COOKIE_NAME] = cookie.value
        assert otra_pestana.get(reverse("inicio")).status_code == 200
        assert otra_pestana.get(reverse("api:producto-list")).status_code == 200
        for ruta, cliente in clientes.items():
            assert cliente.post(login, datos).status_code == 302
            assert cliente.get(ruta).status_code == 200

    with override_settings(STOCKEX_WEB_BOOT_ID="arranque-2"):
        for ruta, cliente in clientes.items():
            fallo = cliente.get(ruta)
            assert fallo.status_code == (403 if ruta.startswith("/api/") else 302)
            assert "no-store" in fallo["Cache-Control"]
            assert fallo.cookies[settings.SESSION_COOKIE_NAME]["max-age"] == 0
        assert navegador.get(reverse("verificar_sesion")).status_code == 403
        entrada = navegador.post(login, datos)
        assert entrada.cookies[settings.SESSION_COOKIE_NAME].value != cookie.value
        assert navegador.get(reverse("inicio")).status_code == 200


def test_transferencia_mantiene_lineas_y_valida_todo_el_envio(
    client, admin_user, producto
):
    client.force_login(admin_user)
    origen = Almacen.objects.create(nombre="Origen sintético", codigo="O")
    destino = Almacen.objects.create(nombre="Destino sintético", codigo="D")
    StockAlmacen.objects.create(almacen=origen, producto=producto, cantidad=4)
    ruta = reverse("crear_transferencia")
    linea = {"producto_id": str(producto.pk), "cantidad": 3}
    datos = {
        "almacen_origen": origen.pk,
        "almacen_destino": destino.pk,
        "notas": "Nota sintética",
    }

    for cambios, campo in (
        (
            {"almacen_destino": origen.pk, "items": json.dumps([linea])},
            "almacen_destino",
        ),
        (
            {"items": json.dumps([linea, {**linea, "producto_id": producto.pk}])},
            "items",
        ),
        ({"items": json.dumps([{**linea, "cantidad": True}])}, "items"),
        ({"items": json.dumps([{**linea, "cantidad": 5}])}, "items"),
        ({"items": "[]"}, "items"),
    ):
        respuesta = client.post(ruta, {**datos, **cambios})
        formulario = respuesta.context["form"]
        assert campo in formulario.errors
        assert formulario["notas"].value() == "Nota sintética"
        if cambios["items"] not in ("[]", json.dumps([{**linea, "cantidad": True}])):
            assert len(formulario.lineas) == 1
            assert formulario.lineas[0]["producto_id"] == str(producto.pk)
        assert not Transferencia.objects.exists()

    respuesta = client.post(ruta, {**datos, "items": json.dumps([linea])})
    assert respuesta.status_code == 302
    assert Transferencia.objects.get().items.get().cantidad == 3
    assert StockAlmacen.objects.get().cantidad == 4


def test_edicion_rechazada_conserva_la_instancia_y_no_liga_el_alta(client, admin_user):
    client.force_login(admin_user)
    proveedor = Proveedor.objects.create(nombre="Proveedor sintético")
    otro = Proveedor.objects.create(nombre="Otro proveedor sintético")
    ruta = reverse("gestionar_proveedores")
    datos = {"editar": "1", "proveedor_id": proveedor.pk, "nombre": "Nombre corregido"}
    respuesta = client.post(ruta, {**datos, "email": "inválido"})
    assert respuesta.status_code == 200
    assert respuesta.context["edicion_id"] == proveedor.pk
    assert not respuesta.context["form"].is_bound
    formularios = dict(respuesta.context["formularios_edicion"])
    assert formularios[proveedor]["email"].errors
    assert formularios[proveedor]["nombre"].value() == datos["nombre"]
    assert not formularios[otro].is_bound
    assert (
        client.post(ruta, {**datos, "email": "proveedor@example.test"}).status_code
        == 302
    )
    assert Proveedor.objects.count() == 2
    proveedor.refresh_from_db()
    assert proveedor.nombre == datos["nombre"]


def test_notificaciones_repetidas_devuelven_conteo_y_respetan_aislamiento(
    client, admin_user, normal_user
):
    client.force_login(normal_user)
    primera, _ = [
        NotificacionUsuario.objects.create(
            usuario=normal_user, titulo=titulo, tipo="stock_bajo", mensaje="Sintética"
        )
        for titulo in ("Primera", "Segunda")
    ]
    ajena = NotificacionUsuario.objects.create(
        usuario=admin_user, titulo="Ajena", tipo="stock_bajo", mensaje="Sintética"
    )
    ruta = reverse("marcar_notificacion_leida", args=[primera.pk])
    for _ in range(2):
        assert client.post(ruta).json() == {"success": True, "total": 1}
    for _ in range(2):
        respuesta = client.post(reverse("marcar_todas_leidas"))
        assert respuesta.json() == {"success": True, "total": 0}
    ajena.refresh_from_db()
    assert not ajena.leida
