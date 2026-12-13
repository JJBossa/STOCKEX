from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from shutil import which
from subprocess import check_output
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.db import DatabaseError, close_old_connections, connection
from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from django.utils import timezone

from inventario import cotizaciones
from inventario.models import (
    Cliente,
    Cotizacion,
    CuentaPorCobrar,
    ItemCotizacion,
    MovimientoCaja,
    MovimientoStock,
    Producto,
    SesionCaja,
    Venta,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def vendedor(normal_user):
    call_command("crear_grupos_permisos", verbosity=0)
    normal_user.groups.add(Group.objects.get(name="Vendedor"))
    return normal_user


def solicitud(producto, **extra):
    return {
        "cliente_nombre": "Persona sintética & <b>literal</b>",
        "fecha_vencimiento": timezone.localdate().isoformat(),
        "items": [
            {"producto_id": producto.pk, "cantidad": 2, "precio": 1, "nombre": "Otro"}
        ],
        "descuento": "0",
        "notas": "Observación <i>literal</i> & té",
        "subtotal": 1,
        "total": 1,
        **extra,
    }


def enviar(client, usuario, datos, clave=None, **headers):
    return client.post(
        reverse("crear_cotizacion"),
        datos,
        content_type="application/json",
        headers={
            "Idempotency-Key": str(clave or uuid4()),
            "X-Stockex-Account": str(usuario.pk),
            **headers,
        },
    )


def test_catalogo_reintento_aislamiento_y_ausencia_de_efectos(
    client, vendedor, admin_user, producto
):
    producto.stock = 0
    producto.save(update_fields=["stock"])
    client.force_login(vendedor)
    clave = uuid4()
    datos = solicitud(producto)
    primera = enviar(client, vendedor, datos, clave)
    assert primera.status_code == 201
    fila = Cotizacion.objects.get()
    assert primera.json()["total"] == 20_000
    assert fila.cliente_id is None and fila.usuario_id == vendedor.pk
    item = fila.items.get()
    assert (item.nombre_producto, item.precio_unitario, item.subtotal) == (
        producto.nombre,
        10_000,
        20_000,
    )
    assert not any(
        modelo.objects.exists()
        for modelo in (
            Cliente,
            SesionCaja,
            MovimientoCaja,
            MovimientoStock,
            Venta,
            CuentaPorCobrar,
        )
    )
    producto.refresh_from_db()
    assert producto.stock == 0
    Producto.objects.filter(pk=producto.pk).update(precio=19_000, activo=False)
    repetida = enviar(client, vendedor, datos, clave)
    assert repetida.status_code == 200
    assert repetida.json()["cotizacion_id"] == fila.pk
    assert repetida.json()["total"] == 20_000 and repetida.json()["repetida"]
    assert (
        enviar(client, vendedor, {**datos, "notas": "Otras"}, clave).status_code == 409
    )
    assert Cotizacion.objects.count() == ItemCotizacion.objects.count() == 1

    ajena = Cotizacion.objects.create(
        usuario=admin_user, fecha_vencimiento=timezone.localdate()
    )
    assert (
        ajena.numero_cotizacion
        not in client.get(reverse("listar_cotizaciones")).content.decode()
    )
    for ruta in ("detalle_cotizacion", "imprimir_cotizacion", "api:cotizacion-detail"):
        assert client.get(reverse(ruta, args=[ajena.pk])).status_code == 404
        assert client.get(reverse(ruta, args=[fila.pk])).status_code == 200
    assert (
        client.get(reverse("api:cotizacion-list"), {"usuario": admin_user.pk}).json()[
            "count"
        ]
        == 0
    )
    assert (
        client.post(
            reverse("api:cotizacion-list"), {}, content_type="application/json"
        ).status_code
        == 405
    )
    assert (
        client.patch(
            reverse("api:cotizacion-detail", args=[fila.pk]),
            {},
            content_type="application/json",
        ).status_code
        == 403
    )
    assert (
        client.post(
            reverse("convertir_cotizacion_en_venta", args=[fila.pk])
        ).status_code
        == 423
    )
    vendedor.is_staff = True
    vendedor.save(update_fields=["is_staff"])
    assert (
        client.get(
            reverse("admin:inventario_cotizacion_change", args=[ajena.pk])
        ).status_code
        == 403
    )

    client.force_login(admin_user)
    respuesta = client.get(reverse("listar_cotizaciones")).content.decode()
    assert fila.numero_cotizacion in respuesta and ajena.numero_cotizacion in respuesta
    assert (
        client.get(
            reverse("admin:inventario_cotizacion_change", args=[fila.pk])
        ).status_code
        == 200
    )
    assert (
        client.post(reverse("admin:inventario_cotizacion_add"), {}).status_code == 403
    )


@pytest.mark.parametrize(
    "cambio",
    [
        {"descuento": "-1"},
        {"descuento": "20001"},
        {"descuento": "1.5"},
        {"descuento": "NaN"},
        {"fecha_vencimiento": "2026-02-30"},
        {"fecha_vencimiento": "2000-01-01"},
        {"cliente_id": 900000},
        {"cliente_nombre": ""},
        {"cliente_nombre": "\ud800"},
        {"cliente_email": "invalido"},
        {"items": []},
        {"items": [1]},
        {"items": [{"producto_id": 900000, "cantidad": 1}]},
        {"items": [{"producto_id": True, "cantidad": 1}]},
    ],
)
def test_rechaza_datos_invalidos_sin_residuos(client, admin_user, producto, cambio):
    client.force_login(admin_user)
    assert enviar(client, admin_user, solicitud(producto, **cambio)).status_code == 400
    assert not Cotizacion.objects.exists() and not ItemCotizacion.objects.exists()


@pytest.mark.parametrize("cantidad", [0, -1, True, 1.2, "2", 10000])
def test_rechaza_cantidades_invalidas(client, vendedor, producto, cantidad):
    client.force_login(vendedor)
    datos = solicitud(
        producto, items=[{"producto_id": producto.pk, "cantidad": cantidad}]
    )
    assert enviar(client, vendedor, datos).status_code == 400
    assert not Cotizacion.objects.exists()


def test_cliente_descuentos_revocacion_y_csrf(vendedor, admin_user, producto):
    client = Client(enforce_csrf_checks=True)
    client.force_login(vendedor)
    csrf = {
        "X-CSRFToken": client.get(reverse("crear_cotizacion"))
        .cookies["csrftoken"]
        .value
    }
    cliente = Cliente.objects.create(nombre="Comercio sintético")
    inactivo = Cliente.objects.create(nombre="Comercio inactivo", activo=False)
    ruta = reverse("buscar_clientes_cotizacion")
    assert client.get(ruta, {"q": "Comercio"}).json()["clientes"] == [
        {"id": cliente.pk, "nombre": cliente.nombre, "rut": cliente.rut}
    ]
    datos = solicitud(producto, cliente_id=cliente.pk, descuento=200)
    assert enviar(client, vendedor, datos).status_code == 403
    assert enviar(client, vendedor, datos, **csrf).status_code == 403
    assert (
        enviar(
            client, vendedor, datos, **{**csrf, "X-Stockex-Account": str(admin_user.pk)}
        ).status_code
        == 403
    )
    assert (
        enviar(
            client,
            vendedor,
            {**datos, "cliente_id": inactivo.pk, "descuento": 0},
            **csrf,
        ).status_code
        == 400
    )
    Producto.objects.filter(pk=producto.pk).update(activo=False)
    assert (
        enviar(client, vendedor, {**datos, "descuento": 0}, **csrf).status_code == 400
    )
    assert not Cotizacion.objects.exists()
    Producto.objects.filter(pk=producto.pk).update(activo=True, precio=12345)
    client.force_login(admin_user)
    csrf["X-CSRFToken"] = (
        client.get(reverse("crear_cotizacion")).cookies["csrftoken"].value
    )
    resultado = enviar(client, admin_user, datos, **csrf)
    assert resultado.status_code == 201 and resultado.json()["total"] == 24490
    fila = Cotizacion.objects.get()
    assert (fila.cliente, fila.cliente_nombre, fila.descuento) == (
        cliente,
        cliente.nombre,
        200,
    )
    client.force_login(vendedor)
    Group.objects.get(name="Vendedor").permissions.remove(
        *Permission.objects.filter(codename__in=["add_cotizacion", "view_cotizacion"])
    )
    for nombre in (
        "crear_cotizacion",
        "listar_cotizaciones",
        "buscar_clientes_cotizacion",
        "api:cotizacion-list",
    ):
        assert client.get(reverse(nombre)).status_code == 403


def test_reversion_atomica_y_error_sin_detalle(client, vendedor, producto, monkeypatch):
    client.force_login(vendedor)

    def fallar(_items):
        raise DatabaseError("detalle interno sintético")

    with monkeypatch.context() as m:
        m.setattr(ItemCotizacion.objects, "bulk_create", fallar)
        clave = uuid4()
        error = enviar(client, vendedor, solicitud(producto), clave)
        assert error.status_code == 503
        assert "detalle interno" not in error.content.decode()
        assert not Cotizacion.objects.exists()
    assert enviar(client, vendedor, solicitud(producto), clave).status_code == 201


def test_vigencia_fecha_santiago_y_busqueda(client, vendedor, producto):
    client.force_login(vendedor)
    resultado = enviar(client, vendedor, solicitud(producto))
    assert resultado.status_code == 201
    fila = Cotizacion.objects.get()
    assert not fila.esta_vencida
    hoy = timezone.localdate()
    url = reverse("listar_cotizaciones")
    assert (
        fila.numero_cotizacion in client.get(url, {"fecha_hasta": hoy}).content.decode()
    )
    Cotizacion.objects.filter(pk=fila.pk).update(
        fecha_vencimiento=hoy - timedelta(days=1)
    )
    assert (
        fila.numero_cotizacion
        not in client.get(url, {"estado": "pendiente"}).content.decode()
    )
    assert (
        fila.numero_cotizacion
        in client.get(url, {"estado": "vencida"}).content.decode()
    )
    assert client.get(url, {"fecha_hasta": "2026-02-30"}).status_code == 200


@pytest.mark.parametrize(
    "tipo,ancho,alto", [("a4", 595.276, 841.89), ("termica", 226.772, 850.394)]
)
def test_pdf_multipagina_texto_y_dimensiones(
    client, vendedor, tipo, ancho, alto, tmp_path
):
    if not which("pdftotext") or not which("pdfinfo"):
        pytest.skip("Requiere las utilidades de Poppler")
    client.force_login(vendedor)
    cliente = "Comercio sintético <b>literal</b> & té"
    fila = Cotizacion.objects.create(
        usuario=vendedor,
        cliente_nombre=cliente,
        fecha_vencimiento=timezone.localdate(),
        subtotal=123400,
        total=122400,
        descuento=1000,
        notas="<i>Nota literal</i> & final de notas",
    )
    ItemCotizacion.objects.bulk_create(
        [
            ItemCotizacion(
                cotizacion=fila,
                nombre_producto=f"Línea {i:03d} " + "Ñandú " * 27,
                cantidad=1,
                precio_unitario=1234,
                subtotal=1234,
            )
            for i in range(100)
        ]
    )
    respuesta = client.get(
        reverse("imprimir_cotizacion", args=[fila.pk]), {"tipo": tipo, "descargar": 1}
    )
    assert respuesta.status_code == 200 and respuesta["Content-Disposition"].startswith(
        "attachment;"
    )
    pdf: Path = tmp_path / "cotizacion.pdf"
    pdf.write_bytes(b"".join(respuesta.streaming_content))
    info = check_output(["pdfinfo", str(pdf)], text=True)
    paginas = next(
        linea.split()[-1] for linea in info.splitlines() if linea.startswith("Pages:")
    )
    assert int(paginas) > 1
    dimensiones = next(
        linea.split() for linea in info.splitlines() if linea.startswith("Page size:")
    )
    assert float(dimensiones[2]) == pytest.approx(ancho, abs=0.01)
    assert float(dimensiones[4]) == pytest.approx(alto, abs=0.01)
    salida = check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
    assert "<b>literal</b> & té" in salida
    assert "<i>Nota literal</i> & final de notas" in salida
    assert "Línea 000" in salida and "Línea 099" in salida
    assert "$122.400" in salida and "$1.000" in salida


@pytest.mark.django_db(transaction=True)
def test_cotizaciones_concurrentes_postgresql(producto):
    if connection.vendor != "postgresql":
        pytest.skip("Requiere PostgreSQL y transacciones independientes")
    call_command("crear_grupos_permisos", verbosity=0)
    grupo = Group.objects.get(name="Vendedor")
    vendedores = [
        User.objects.create_user(nombre)
        for nombre in ("cotizacion-ana", "cotizacion-luis")
    ]
    grupo.user_set.add(*vendedores)
    clave = uuid4()
    datos, lineas = cotizaciones.interpretar(solicitud(producto))
    barrera = Barrier(3, timeout=10)

    def registrar(pk):
        close_old_connections()
        try:
            vendedor = User.objects.get(pk=pk)
            barrera.wait()
            fila, repetida = cotizaciones.registrar(vendedor, clave, datos, lineas)
            return fila.pk, repetida
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=3) as ejecutor:
        primero, duplicado, independiente = ejecutor.map(
            registrar, (vendedores[0].pk, vendedores[0].pk, vendedores[1].pk)
        )
    assert primero[0] == duplicado[0] != independiente[0]
    assert sorted([primero[1], duplicado[1]]) == [False, True] and not independiente[1]
    assert Cotizacion.objects.count() == ItemCotizacion.objects.count() == 2
    assert len(set(Cotizacion.objects.values_list("numero_cotizacion", flat=True))) == 2
    assert not Venta.objects.exists() and not SesionCaja.objects.exists()


def test_flujo_de_lista_preserva_filtros_y_ofrece_detalle(client, vendedor, producto):
    client.force_login(vendedor)
    crear = reverse("crear_cotizacion")
    listado = reverse("listar_cotizaciones")
    contexto = "cliente=Persona&estado=pendiente&page=2"
    url = crear + "?" + contexto + "&next=https://example.invalid"
    formulario = client.get(url)
    assert (
        formulario.context["regreso"]
        == listado + "?estado=pendiente&cliente=Persona&page=2"
    )
    assert formulario.context["cancelar"] == formulario.context["regreso"]
    desde_inicio = client.get(crear, {"desde": "inicio"})
    assert desde_inicio.context["cancelar"] == reverse("inicio")
    clave = str(uuid4())
    cabeceras = {
        "X-Stockex-Account": str(vendedor.pk),
        "X-Stockex-Cotizacion-Listado": "1",
        "Idempotency-Key": clave,
    }
    respuesta = client.post(
        url, solicitud(producto), content_type="application/json", headers=cabeceras
    )
    assert respuesta.status_code == 201
    resultados = client.get(respuesta.json()["listado"])
    assert resultados.context["cotizaciones"].number == 1
    assert b"guardada correctamente" in resultados.content
    assert b"example.invalid" not in resultados.content
    assert b">Ver cotizaci" in resultados.content
    detalle = client.get(respuesta.json()["detalle"] + "?" + contexto)
    assert detalle.context["regreso"] == formulario.context["regreso"]
    recuperada = client.post(
        url, solicitud(producto), content_type="application/json", headers=cabeceras
    )
    assert recuperada.status_code == 200 and Cotizacion.objects.count() == 1
