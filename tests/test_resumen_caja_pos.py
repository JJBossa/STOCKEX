from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier, Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.auth.models import Permission
from django.db import connection, connections, transaction
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inventario.anulacion_ventas import anular_venta
from inventario.caja import cerrar_caja
from inventario.models import Cliente, Venta
from inventario.registro_ventas import registrar_venta
from inventario.resumen_caja_pos import ResumenCajaInestable, resumen_caja_pos
from inventario.sesion_web import CLAVE_ARRANQUE, referencia_sesion
from tests.cliente_web import ClienteWeb

from .test_caja import abrir, datos_cierre, movimiento, post, rapida
from .test_fiados import fiar, pagar

pytestmark = pytest.mark.django_db


def referencia(client):
    return referencia_sesion(
        SimpleNamespace(
            user=SimpleNamespace(
                is_authenticated=settings.SESSION_COOKIE_NAME in client.cookies
            ),
            session=client.session,
        )
    )


def consultar(client, parametros=None, **headers):
    return client.get(
        reverse("pos_resumen_caja"),
        parametros,
        headers={"X-Stockex-Session": referencia(client), **headers},
    )


@pytest.fixture
def vendedor(normal_user):
    normal_user.user_permissions.add(
        *Permission.objects.filter(
            codename__in=["registrar_venta", "view_venta", "abrir_caja"]
        )
    )
    return normal_user


def test_pos_inicial_y_endpoint_privado_consultan_la_caja_de_la_cuenta(
    client, vendedor
):
    client.force_login(vendedor)
    cabecera = {"X-Stockex-Account": str(vendedor.pk)}
    cerrada = consultar(client, **cabecera)
    assert cerrada.status_code == 200
    assert {"private", "no-store"} <= set(cerrada["Cache-Control"].split(", "))
    assert cerrada.json() | {"consultado_en": None} == {
        "abierta": False,
        "usuario_id": str(vendedor.pk),
        "sesion_caja_id": None,
        "version_resumen": None,
        "consultado_en": None,
        "resumen": None,
    }
    sesion = abrir(vendedor)
    abierta = consultar(client, **cabecera).json()
    assert abierta["sesion_caja_id"] == sesion.pk
    assert abierta["version_resumen"] == str(sesion.version_resumen)
    assert abierta["resumen"] == {
        "total": "0",
        "cantidad": 0,
        "pagos": {
            "efectivo": "0",
            "tarjeta": "0",
            "transferencia": "0",
            "credito": "0",
        },
        "recientes": [],
    }
    pagina = client.get(reverse("punto_venta"))
    assert pagina.context["resumen_caja"]["resumen"] == abierta["resumen"]
    assert b'id="pos-resumen-inicial"' in pagina.content
    assert client.post(reverse("pos_resumen_caja")).status_code == 405
    with CaptureQueriesContext(connection) as consultas:
        resumen_caja_pos(vendedor)
    assert len(consultas) == 4
    assert all("FOR UPDATE" not in q["sql"] for q in consultas.captured_queries)


def test_ventas_confirmadas_y_anuladas_conciliadas_sin_movimientos(
    client, admin_user, producto
):
    sesion = abrir(admin_user, inicial=50_000)
    client.force_login(admin_user)
    rapido = {
        "modalidad": "rapida",
        "metodo_pago": "efectivo",
        "monto": 10_000,
        "monto_recibido": 20_000,
    }
    clave = str(uuid4())
    efectivo = post(client, "registrar_venta_pos", rapido, clave=clave)
    assert efectivo.status_code == 201 and efectivo.json()["cambio"] == 10_000
    producto.precio = 8000
    producto.save(update_fields=["precio"])
    tarjeta = post(
        client,
        "registrar_venta_pos",
        {
            "modalidad": "detallada",
            "metodo_pago": "tarjeta",
            "items": [
                {"producto_id": producto.pk, "cantidad": 1, "precio_visto": 8000}
            ],
        },
    )
    assert tarjeta.status_code == 201, tarjeta.json()
    rapida(admin_user, metodo_pago="transferencia", monto=6000)
    _, deuda = fiar(
        admin_user, Cliente.objects.create(nombre="Cliente sintético"), 4000
    )
    assert pagar(admin_user, deuda, 2000).registro.pk
    movimiento(admin_user, sesion, importe=900)
    movimiento(admin_user, sesion, importe=300, tipo="retiro")
    resumen = consultar(client).json()["resumen"]
    assert resumen["total"] == "28000" and resumen["cantidad"] == 4
    assert resumen["pagos"] == {
        "efectivo": "10000",
        "tarjeta": "8000",
        "transferencia": "6000",
        "credito": "4000",
    }
    assert len(resumen["recientes"]) == 4
    recuperada = post(client, "registrar_venta_pos", rapido, clave=clave)
    assert recuperada.status_code == 200 and recuperada.json()["repetida"]
    assert recuperada.json()["id"] == efectivo.json()["id"]
    assert (
        post(client, "registrar_venta_pos", {**rapido, "monto": 0}).status_code == 400
    )
    assert consultar(client).json()["resumen"] == resumen

    anular_venta(admin_user, tarjeta.json()["id"], "Venta sintética duplicada")
    ajustado = consultar(client).json()["resumen"]
    assert ajustado["total"] == "20000" and ajustado["cantidad"] == 3
    assert ajustado["pagos"]["tarjeta"] == "0"
    anulada = next(v for v in ajustado["recientes"] if v["id"] == tarjeta.json()["id"])
    assert anulada["cancelada"] and anulada["total"] == "8000"
    assert set(anulada) == {
        "id",
        "numero_venta",
        "fecha",
        "metodo",
        "total",
        "cancelada",
    }


def test_caja_cruza_medianoche_y_limita_ventas_recientes(client, admin_user, vendedor):
    previa = abrir(admin_user)
    rapida(admin_user, monto=500)
    previa.refresh_from_db()
    cerrar_caja(admin_user, previa.pk, str(uuid4()), datos_cierre(previa, 500))
    activa = abrir(admin_user)
    otra = abrir(vendedor)
    importes = [4000, 100, 200, 300, 400, 500, 600]
    ventas = [rapida(admin_user, monto=monto) for monto in importes]
    antes = datetime(2026, 7, 1, 3, 58, tzinfo=UTC)  # 23:58 del día anterior en Chile.
    despues = datetime(2026, 7, 1, 4, 1, tzinfo=UTC)
    Venta.objects.filter(pk=ventas[0].pk).update(fecha=antes)
    Venta.objects.filter(pk__in=[v.pk for v in ventas[1:]]).update(fecha=despues)
    Venta.objects.create(usuario=admin_user, total=700, sesion_caja=None)
    Venta.objects.create(usuario=vendedor, total=800, sesion_caja=otra)
    Venta.objects.create(usuario=vendedor, total=900, sesion_caja=activa)
    client.force_login(admin_user)
    respuesta = consultar(
        client,
        {"usuario_id": vendedor.pk, "sesion_caja_id": otra.pk},
    ).json()
    assert respuesta["sesion_caja_id"] == activa.pk
    resumen = respuesta["resumen"]
    assert resumen["total"] == str(sum(importes)) and resumen["cantidad"] == len(
        importes
    )
    assert [v["id"] for v in resumen["recientes"]] == [v.pk for v in ventas[::-1][:5]]


def test_historicos_y_enteros_clp_fuera_del_rango_seguro_js(client, admin_user):
    activa = abrir(admin_user)
    importe = 999_999_999_999
    Venta.objects.bulk_create(
        [
            Venta(
                numero_venta=f"Histórica {i}",
                usuario=admin_user,
                sesion_caja=activa,
                metodo_pago="mixto",
                total=importe,
            )
            for i in range(9010)
        ]
    )
    Venta.objects.create(
        usuario=admin_user, sesion_caja=activa, metodo_pago="historico", total=19
    )
    client.force_login(admin_user)
    respuesta = consultar(client)
    resumen = respuesta.json()["resumen"]
    total = importe * 9010 + 19
    assert total > 2**53
    assert resumen["total"] == resumen["pagos"]["otros"] == str(total)
    assert resumen["recientes"][0]["metodo"] == "Otro histórico"
    assert resumen["recientes"][1]["metodo"] == "Mixto"
    assert len(respuesta.content) < 5 * 1024


@pytest.mark.parametrize("permiso", [None, "view_venta", "registrar_venta"])
def test_sin_combinacion_de_permisos_el_resumen_deniega(client, normal_user, permiso):
    if permiso:
        normal_user.user_permissions.add(Permission.objects.get(codename=permiso))
    client.force_login(normal_user)
    assert consultar(client).status_code == 403
    if permiso == "registrar_venta":
        pagina = client.get(reverse("punto_venta"))
        assert pagina.status_code == 200 and b"data-resumen-caja" not in pagina.content


def test_sesion_anonima_inactiva_o_de_otro_arranque(client, vendedor, admin_user):
    assert consultar(client).status_code == 302
    client.force_login(vendedor)
    referencia_anterior = referencia(client)
    client.force_login(admin_user)
    assert (
        consultar(client, **{"X-Stockex-Account": str(vendedor.pk)}).status_code == 403
    )
    cambio = consultar(client, **{"X-Stockex-Session": referencia_anterior})
    assert cambio.status_code == 403 and cambio["X-Stockex-Session-State"] == "invalida"
    assert consultar(client, **{"X-Stockex-Session": ""}).status_code == 403
    sesion = client.session
    sesion[CLAVE_ARRANQUE] = f"otro-{settings.STOCKEX_WEB_BOOT_ID}"
    sesion.save()
    assert consultar(client).status_code == 302
    admin_user.is_active = False
    admin_user.save(update_fields=["is_active"])
    client.force_login(admin_user)
    assert consultar(client).status_code == 302


def test_error_temporal_no_interrumpe_la_venta_ni_la_entrada_al_pos(
    client, admin_user, monkeypatch
):
    sesion = abrir(admin_user)
    client.force_login(admin_user)

    def inestable(_usuario):
        raise ResumenCajaInestable

    monkeypatch.setattr("inventario.views_pos.resumen_caja_pos", inestable)
    assert consultar(client).status_code == 503
    pagina = client.get(reverse("punto_venta"))
    assert pagina.status_code == 200
    assert (
        pagina.context["resumen_caja"] is None
        and pagina.context["sesion_caja_id"] == sesion.pk
    )
    assert (
        post(
            client,
            "registrar_venta_pos",
            {"modalidad": "rapida", "metodo_pago": "efectivo", "monto": 1100},
        ).status_code
        == 201
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("tipo", ["venta", "anulacion", "cambio_caja"])
def test_repite_si_postgresql_confirma_cambios_entre_agregado_y_recientes(
    admin_user, tipo
):
    if connection.vendor != "postgresql":
        pytest.skip("Intercalado entre conexiones PostgreSQL con READ COMMITTED")
    sesion = abrir(admin_user)
    venta = rapida(admin_user, monto=300)
    agregado = Event()
    listo = Event()

    def mutar():
        try:
            assert agregado.wait(8)
            if tipo == "venta":
                return rapida(admin_user, monto=700).pk
            if tipo == "anulacion":
                return anular_venta(admin_user, venta.pk, "Prueba concurrente")
            sesion.refresh_from_db()
            with transaction.atomic():
                cerrar_caja(
                    admin_user, sesion.pk, str(uuid4()), datos_cierre(sesion, 300)
                )
                return abrir(admin_user).pk
        finally:
            listo.set()
            connections.close_all()

    def intercalar(execute, sql, params, many, context):
        resultado = execute(sql, params, many, context)
        if "SUM(" in sql and not agregado.is_set():
            agregado.set()
            assert listo.wait(8), "La lectura pudo bloquear la escritura"
        return resultado

    client = ClienteWeb()
    client.force_login(admin_user)
    with ThreadPoolExecutor(max_workers=1) as pool:
        escritura = pool.submit(mutar)
        with connection.execute_wrapper(intercalar):
            lectura = consultar(client).json()
        cambio = escritura.result(timeout=8)
    resumen = lectura["resumen"]
    if tipo == "venta":
        assert resumen["total"] == "1000" and resumen["cantidad"] == 2
        assert [v["id"] for v in resumen["recientes"]] == [cambio, venta.pk]
    elif tipo == "anulacion":
        assert resumen["total"] == "0" and resumen["cantidad"] == 0
        assert resumen["recientes"][0]["cancelada"]
    else:
        assert lectura["sesion_caja_id"] == cambio != sesion.pk
        assert resumen["total"] == "0" and resumen["recientes"] == []


@pytest.mark.django_db(transaction=True)
def test_registros_simultaneos_y_recuperacion_en_postgresql(admin_user, vendedor):
    if connection.vendor != "postgresql":
        pytest.skip("Competencia real de escrituras en PostgreSQL")
    propia = abrir(admin_user)
    otra = abrir(vendedor)
    simultaneas = Barrier(4, timeout=8)
    clave_recuperacion = str(uuid4())

    def registrar(usuario, caja, monto, clave):
        try:
            simultaneas.wait()
            return registrar_venta(
                usuario,
                clave,
                {
                    "modalidad": "rapida",
                    "metodo_pago": "efectivo",
                    "monto": monto,
                    "sesion_caja_id": caja.pk,
                },
            )
        finally:
            connections.close_all()

    solicitudes = [
        (admin_user, propia, 1000, clave_recuperacion),
        (admin_user, propia, 1000, clave_recuperacion),
        (admin_user, propia, 2500, str(uuid4())),
        (vendedor, otra, 5000, str(uuid4())),
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        trabajos = [pool.submit(registrar, *solicitud) for solicitud in solicitudes]
        primero, reintento, adicional, ajena = [t.result(timeout=12) for t in trabajos]
    assert primero.venta.pk == reintento.venta.pk
    assert primero.repetida != reintento.repetida
    propio = resumen_caja_pos(admin_user)["resumen"]
    assert propio["total"] == "3500" and propio["cantidad"] == 2
    assert {v["id"] for v in propio["recientes"]} == {
        primero.venta.pk,
        adicional.venta.pk,
    }
    consultada = resumen_caja_pos(vendedor)["resumen"]
    assert consultada["total"] == "5000" and consultada["cantidad"] == 1
    assert consultada["recientes"][0]["id"] == ajena.venta.pk
