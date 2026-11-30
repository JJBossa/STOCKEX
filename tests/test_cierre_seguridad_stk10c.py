from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import BACKEND_SESSION_KEY
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.db import OperationalError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from inventario.autenticacion import MAX_INTENTOS
from inventario.models import (
    Cotizacion,
    Factura,
    IntentoAutenticacion,
    OrdenCompra,
    ProductoFavorito,
    Proveedor,
    Venta,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def operador(normal_user):
    call_command("crear_grupos_permisos", verbosity=0)
    normal_user.groups.add(Group.objects.get(name="Vendedor"))
    return normal_user


@pytest.mark.parametrize(
    ("nombre", "args", "operador_estado", "admin_estado"),
    [
        ("listar_facturas", (), 403, 200),
        ("detalle_factura", (900,), 403, 404),
        ("subir_factura", (), 302, 200),
        ("gestionar_proveedores", (), 403, 200),
        ("listar_cotizaciones", (), 403, 200),
        ("crear_cotizacion", (), 403, 200),
        ("listar_ordenes_compra", (), 403, 200),
        ("detalle_orden_compra", (900,), 403, 404),
        ("crear_orden_compra", (), 302, 200),
        ("listar_almacenes", (), 403, 200),
        ("detalle_almacen", (900,), 403, 404),
        ("listar_ajustes", (), 302, 200),
        ("crear_ajuste", (), 302, 200),
        ("crear_transferencia", (), 403, 200),
        ("detalle_transferencia", (900,), 403, 404),
        ("listar_reportes_programados", (), 302, 200),
        ("reportes_avanzados", (), 403, 302),
        ("exportacion_avanzada", (), 302, 200),
        ("exportar_csv", (), 200, 200),
        ("imprimir_etiquetas", (), 302, 200),
        ("imprimir_lista_precios", (), 200, 200),
        ("gestionar_backups", (), 302, 200),
        ("listar_logs", (), 302, 200),
        ("exportar_logs", (), 403, 200),
        ("mis_favoritos", (), 200, 200),
        ("centro_notificaciones", (), 200, 200),
        ("api:proveedor-list", (), 403, 200),
        ("api:producto-list", (), 200, 200),
        ("api:venta-list", (), 200, 200),
    ],
)
def test_matriz_lecturas(
    client, operador, admin_user, tmp_path, nombre, args, operador_estado, admin_estado
):
    url = reverse(nombre, args=args)
    rest = nombre.startswith("api:")
    assert client.get(url).status_code == (403 if rest else 302)
    client.force_login(operador)
    acceso = client.get(url)
    assert acceso.status_code == operador_estado
    if acceso.status_code == 302:
        assert acceso.url == reverse(
            "listar_ordenes_compra" if nombre == "crear_orden_compra" else "inicio"
        )
    client.force_login(admin_user)
    with patch(
        "inventario.views_backup.Path", return_value=tmp_path / "a" / "b" / "c.py"
    ):
        assert client.get(url).status_code == admin_estado
    type(admin_user).objects.filter(pk=admin_user.pk).update(is_active=False)
    assert client.get(url).status_code == (403 if rest else 302)


@pytest.mark.parametrize(
    ("nombre", "args"),
    [
        ("subir_factura", ()),
        ("gestionar_proveedores", ()),
        ("crear_cotizacion", ()),
        ("crear_orden_compra", ()),
        ("crear_almacen", ()),
        ("crear_ajuste", ()),
        ("crear_transferencia", ()),
        ("completar_transferencia", (900,)),
        ("ejecutar_reporte_ahora", (900,)),
        ("crear_backup", ()),
        ("eliminar_backup", ("sintetica.json",)),
        ("toggle_favorito", (900,)),
        ("marcar_todas_leidas", ()),
        ("api:proveedor-list", ()),
    ],
)
def test_escrituras_secundarias_exigen_csrf(admin_user, nombre, args):
    navegador = Client(enforce_csrf_checks=True)
    navegador.force_login(admin_user)
    assert navegador.post(reverse(nombre, args=args)).status_code == 403


def test_acceso_directo_a_facturas_compras_y_cotizaciones(client, operador, admin_user):
    proveedor = Proveedor.objects.create(nombre="Proveedor sintético")
    factura = Factura.objects.create(proveedor=proveedor, archivo="sintetica.pdf")
    hoy = timezone.localdate()
    orden = OrdenCompra.objects.create(
        proveedor=proveedor, fecha_orden=hoy, fecha_esperada=hoy
    )
    cotizacion = Cotizacion.objects.create(usuario=admin_user, fecha_vencimiento=hoy)
    operador.user_permissions.add(Permission.objects.get(codename="view_cotizacion"))
    client.force_login(operador)
    assert client.get(reverse("detalle_factura", args=[factura.pk])).status_code == 403
    assert (
        client.get(reverse("detalle_orden_compra", args=[orden.pk])).status_code == 403
    )
    assert (
        client.get(reverse("detalle_cotizacion", args=[cotizacion.pk])).status_code
        == 404
    )
    assert (
        client.get(reverse("api:cotizacion-detail", args=[cotizacion.pk])).status_code
        == 404
    )
    client.force_login(admin_user)
    assert client.get(reverse("detalle_factura", args=[factura.pk])).status_code == 200
    assert (
        client.get(reverse("detalle_orden_compra", args=[orden.pk])).status_code == 200
    )
    assert (
        client.get(reverse("detalle_cotizacion", args=[cotizacion.pk])).status_code
        == 200
    )


def test_permisos_revocados_en_proveedores_y_catalogo(client, operador, producto):
    admin = Group.objects.get(name="Administrador")
    operador.groups.add(admin)
    client.force_login(operador)
    ruta = reverse("gestionar_proveedores")
    assert client.get(ruta).status_code == 200
    admin.permissions.remove(Permission.objects.get(codename="add_proveedor"))
    assert client.post(ruta, {"agregar": "1", "nombre": "Rechazado"}).status_code == 403
    assert not Proveedor.objects.exists()
    permiso = Permission.objects.get(codename="view_producto")
    admin.permissions.remove(permiso)
    operador.groups.get(name="Vendedor").permissions.remove(permiso)
    assert client.get(reverse("exportar_csv")).status_code == 403
    assert client.get(reverse("imprimir_lista_precios")).status_code == 403
    assert (
        client.post(reverse("toggle_favorito", args=[producto.pk])).status_code == 403
    )
    assert not ProductoFavorito.objects.exists()


def test_metodos_de_compatibilidad_financiera(client, operador):
    client.force_login(operador)
    assert (
        client.post(
            reverse("procesar_venta"), {}, content_type="application/json"
        ).status_code
        == 423
    )
    assert client.post(
        reverse("api:venta-list"), {}, content_type="application/json"
    ).status_code in (403, 405)
    assert not Venta.objects.exists()


RECORRIDOS = (
    ("login", 200),
    ("admin:login", 200),
    ("api:token_obtain_pair", 401),
)


def autenticar_por(nombre, usuario, clave):
    navegador = Client()
    opciones = {"content_type": "application/json"} if nombre.startswith("api:") else {}
    respuesta = navegador.post(
        reverse(nombre), {"username": usuario, "password": clave}, **opciones
    )
    return navegador, respuesta


@pytest.fixture
def hash_pruebas(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def test_cuota_comun_en_login_admin_y_jwt(hash_pruebas, admin_user):
    instante = timezone.now()
    with patch("inventario.autenticacion.now", return_value=instante):
        for i in range(MAX_INTENTOS):
            nombre, estado = RECORRIDOS[i % len(RECORRIDOS)]
            _, respuesta = autenticar_por(nombre, admin_user.username, "incorrecta")
            assert respuesta.status_code == estado
        assert IntentoAutenticacion.objects.get().cantidad == MAX_INTENTOS
        for nombre, estado in RECORRIDOS:
            navegador, respuesta = autenticar_por(
                nombre, admin_user.username, "testpass123"
            )
            assert respuesta.status_code == estado
            assert BACKEND_SESSION_KEY not in navegador.session
            if nombre.startswith("api:"):
                assert "access" not in respuesta.json()
        assert IntentoAutenticacion.objects.get().cantidad == MAX_INTENTOS

    with patch(
        "inventario.autenticacion.now", return_value=instante + timedelta(minutes=5)
    ):
        for nombre, _ in RECORRIDOS:
            navegador, respuesta = autenticar_por(
                nombre, admin_user.username, "testpass123"
            )
            if nombre.startswith("api:"):
                assert respuesta.status_code == 200 and respuesta.json()["access"]
            else:
                assert respuesta.status_code == 302
                assert (
                    navegador.session[BACKEND_SESSION_KEY]
                    == "inventario.autenticacion.AutenticacionStockex"
                )


@pytest.mark.parametrize(("nombre", "estado"), RECORRIDOS)
def test_cuota_falla_cerrada_y_recupera(hash_pruebas, admin_user, nombre, estado):
    with patch(
        "inventario.autenticacion.reservar_intento", side_effect=OperationalError
    ):
        navegador, respuesta = autenticar_por(
            nombre, admin_user.username, "testpass123"
        )
    assert respuesta.status_code == estado
    assert BACKEND_SESSION_KEY not in navegador.session
    assert not IntentoAutenticacion.objects.exists()
    _, respuesta = autenticar_por(nombre, admin_user.username, "testpass123")
    assert respuesta.status_code == (200 if nombre.startswith("api:") else 302)
    assert IntentoAutenticacion.objects.get().cantidad == 0
