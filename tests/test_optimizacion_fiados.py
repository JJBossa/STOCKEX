from uuid import uuid4

import pytest
from django.contrib.admin.models import CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Group, Permission
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inventario.models import Cliente, Cotizacion, CuentaPorCobrar, PagoCliente, Venta
from inventario.views_panel_fiados import hoy_chile
from tests.cliente_web import ClienteWeb

from .test_caja import abrir, post
from .test_caja_concurrencia import competir
from .test_fiados import fiar, pagar

pytestmark = pytest.mark.django_db


def panel(client, **filtros):
    return client.get(reverse("fiados_panel"), filtros)


def fichas(respuesta):
    return {cliente.pk: cliente for cliente in respuesta.context["pagina"]}


def cliente_html(cliente):
    return reverse("fiados_cliente_html", args=[cliente.pk])


def archivo(cliente, *, archivar=True):
    nombre = "fiados_archivar" if archivar else "fiados_restaurar"
    return reverse(nombre, args=[cliente.pk])


def inconsistencia(cliente):
    return CuentaPorCobrar.objects.create(
        cliente=cliente,
        estado="pagado",
        monto_total=80,
        monto_pagado=80,
        fecha_emision=hoy_chile(),
    )


def test_estados_cuentas_y_fragmento_consolidados(client, admin_user, caja_abierta):
    principal = Cliente.objects.create(nombre="María Titular")
    vinculada = Cliente.objects.create(nombre="Alias de María")
    _, primera = fiar(admin_user, vinculada, 500)
    vinculada.principal, vinculada.activo = principal, False
    vinculada.save(update_fields=["principal", "activo"])
    _, segunda = fiar(admin_user, principal, 250)
    sin_historial = Cliente.objects.create(nombre="Sin historial")
    conciliacion = Cliente.objects.create(nombre="Saldo inconsistente")
    inconsistencia(conciliacion)
    client.force_login(admin_user)
    assert set(fichas(panel(client))) == {principal.pk, conciliacion.pk}
    resultado = fichas(panel(client, q="Alias", orden="saldo"))[principal.pk]
    assert resultado.saldo == 750 and resultado.pendientes == 2
    assert not fichas(panel(client, estado="saldados"))
    assert sin_historial.pk in fichas(panel(client, estado="todos"))
    por_conciliar = client.get(cliente_html(conciliacion))
    assert por_conciliar.context["estado"] == "por_conciliar"
    assert not por_conciliar.context["hay_cuentas_para_abonar"]

    consulta = reverse("fiados_pendientes", args=[principal.pk])
    disponibles = client.get(consulta, {"pagables": "1"}).json()
    assert disponibles["sesion_caja_id"] == caja_abierta.pk
    assert {c["id"]: c["saldo"] for c in disponibles["cuentas"]} == {
        primera.pk: 500,
        segunda.pk: 250,
    }
    clave = str(uuid4())
    datos = {"metodo_pago": "transferencia", "importe": 200}
    assert (
        post(client, "fiados_abonar", datos, primera.pk, clave=clave).status_code == 201
    )
    assert (
        post(client, "fiados_abonar", datos, primera.pk, clave=clave).status_code == 200
    )
    fragmento = panel(client, fragmento="abono", q="Alias")
    assert "no-store" in fragmento["Cache-Control"]
    assert b"fiados-indicadores" in fragmento.content
    assert fichas(fragmento)[principal.pk].saldo == 550
    assert fichas(fragmento)[principal.pk].parciales
    assert post(client, "fiados_abonar", datos, segunda.pk).status_code == 201
    assert (
        post(client, "fiados_abonar", datos, segunda.pk).json()["error"]
        == "abono_supera_saldo"
    )
    pagar(admin_user, primera, 300)
    pagar(admin_user, segunda, 50)
    assert set(fichas(panel(client))) == {conciliacion.pk}
    assert set(fichas(panel(client, estado="saldados"))) == {principal.pk}
    assert len(client.get(cliente_html(principal)).context["pagos"]) == 4
    fiar(admin_user, principal, 100)
    assert principal.pk in fichas(panel(client))
    assert PagoCliente.objects.count() == 4


def test_pagina_e_indicadores_con_refresco(client, admin_user, caja_abierta):
    clientes = Cliente.objects.bulk_create(
        [Cliente(nombre=f"Sintético {i:02}") for i in range(31)]
    )
    CuentaPorCobrar.objects.bulk_create(
        [
            CuentaPorCobrar(cliente=cliente, monto_total=50, fecha_emision=hoy_chile())
            for cliente in clientes
        ]
    )
    client.force_login(admin_user)
    with CaptureQueriesContext(connection) as inicial:
        pagina = panel(client, q="Sintético", page=2)
    assert set(fichas(pagina)) == {clientes[-1].pk}
    assert pagina.context["totales"]["saldo"] == 1550
    pagar(admin_user, clientes[-1].cuentas_por_cobrar.get(), 50)
    with CaptureQueriesContext(connection) as refresco:
        respuesta = panel(client, q="Sintético", page=2, fragmento="abono")
    assert respuesta.context["pagina"].number == 1
    assert respuesta.context["totales"]["saldo"] == 1500
    assert respuesta.context["totales"]["clientes"] == 30
    assert len(refresco) <= len(inicial)


def test_archivo_restore_y_reaparicion_sin_desactivar(client, admin_user, caja_abierta):
    cliente = Cliente.objects.create(nombre="Saldado")
    venta, cuenta = fiar(admin_user, cliente, 200)
    abono = pagar(admin_user, cuenta, 200).registro
    client.force_login(admin_user)
    assert client.post(archivo(cliente)).status_code == 400
    for _ in range(2):
        assert client.post(archivo(cliente), {"confirmar": "1"}).status_code == 302
    cliente.refresh_from_db()
    assert cliente.activo and cliente.archivado_fiados
    assert not fichas(panel(client, estado="todos"))
    assert set(fichas(panel(client, estado="archivados"))) == {cliente.pk}
    assert client.get(cliente_html(cliente)).context["archivado"]
    assert (
        client.post(archivo(cliente, archivar=False), {"confirmar": "1"}).status_code
        == 302
    )
    assert set(fichas(panel(client, estado="saldados"))) == {cliente.pk}
    assert client.post(archivo(cliente), {"confirmar": "1"}).status_code == 302
    fiar(admin_user, cliente, 700)
    cliente.refresh_from_db()
    assert not cliente.archivado_fiados
    assert not fichas(panel(client, estado="archivados"))
    assert set(fichas(panel(client))) == {cliente.pk}
    assert Venta.objects.filter(pk=venta.pk).exists()
    assert PagoCliente.objects.filter(pk=abono.pk, cuenta_por_cobrar=cuenta).exists()
    assert (
        LogEntry.objects.filter(
            user=admin_user, action_flag=CHANGE, object_id=cliente.pk
        ).count()
        == 3
    )


def test_archivo_recomprueba_saldo_y_conciliacion(client, admin_user, caja_abierta):
    cliente = Cliente.objects.create(nombre="Con cambio posterior")
    client.force_login(admin_user)
    assert b"Confirmar archivo" in client.get(archivo(cliente)).content
    fiar(admin_user, cliente)
    assert client.post(archivo(cliente), {"confirmar": "1"}).status_code == 409
    historico = Cliente.objects.create(nombre="Por conciliar")
    inconsistencia(historico)
    assert client.post(archivo(historico), {"confirmar": "1"}).status_code == 409
    assert not Cliente.objects.filter(archivado_fiados=True).exists()
    assert not LogEntry.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_archivar_en_concurrencia_con_una_venta_fiada(admin_user):
    sesion = abrir(admin_user)
    cliente = Cliente.objects.create(nombre="Venta concurrente")
    navegador = ClienteWeb()
    navegador.force_login(admin_user)

    def archivar():
        respuesta = navegador.post(archivo(cliente), {"confirmar": "1"})
        return "base_ocupada" if respuesta.status_code == 503 else respuesta.status_code

    _, respuesta = competir(
        lambda: fiar(admin_user, cliente, sesion_id=sesion.pk),
        archivar,
    )
    assert respuesta == 409
    cliente.refresh_from_db()
    assert not cliente.archivado_fiados


def test_eliminacion_controlada_y_auditoria(client, admin_user, caja_abierta):
    limpio = Cliente.objects.create(nombre="Ficha prescindible")
    cliente = Cliente.objects.create(nombre="Cliente con historial")
    venta, cuenta = fiar(admin_user, cliente, 100)
    abono = pagar(admin_user, cuenta, 100).registro
    cotizado = Cliente.objects.create(nombre="Cliente con cotización")
    cotizacion = Cotizacion.objects.create(
        cliente=cotizado, fecha_vencimiento=hoy_chile()
    )
    client.force_login(admin_user)

    def eliminar(ficha):
        return (
            reverse("eliminar_cliente", args=[ficha.pk])
            + "?origen=fiados&lista=estado%3Dtodos"
        )

    bloqueada = client.get(eliminar(cliente))
    assert b"historial financiero" in bloqueada.content
    assert archivo(cliente).encode() in bloqueada.content
    for ficha in (cliente, cotizado):
        assert client.post(eliminar(ficha), {"confirmar": "1"}).status_code == 302
        assert Cliente.objects.filter(pk=ficha.pk).exists()
    assert client.post(eliminar(limpio)).status_code == 400
    respuesta = client.post(eliminar(limpio), {"confirmar": "1"})
    assert respuesta.url == reverse("fiados_panel") + "?estado=todos"
    assert not Cliente.objects.filter(pk=limpio.pk).exists()
    assert LogEntry.objects.get(action_flag=DELETION).object_id == str(limpio.pk)
    assert Venta.objects.filter(pk=venta.pk, cliente=cliente).exists()
    assert PagoCliente.objects.filter(pk=abono.pk).exists()
    assert Cotizacion.objects.filter(pk=cotizacion.pk, cliente=cotizado).exists()


def test_permisos_y_csrf(client, admin_user, normal_user):
    cliente = Cliente.objects.create(nombre="Acciones administrativas")
    consulta = reverse("fiados_pendientes", args=[cliente.pk])
    eliminar = reverse("eliminar_cliente", args=[cliente.pk])
    vendedor = Group.objects.get_or_create(name="Vendedor")[0]
    vendedor.permissions.remove(
        Permission.objects.get(
            content_type__app_label="inventario", codename="registrar_abono"
        )
    )
    normal_user.groups.add(vendedor)
    normal_user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="inventario",
            codename__in=[
                "consultar_cuentas_por_cobrar",
                "change_cliente",
                "delete_cliente",
            ],
        )
    )
    client.force_login(normal_user)
    assert panel(client, estado="archivados").status_code == 403
    assert client.get(consulta, {"pagables": "1"}).status_code == 403
    assert b"Eliminar cliente" not in client.get(cliente_html(cliente)).content
    for ruta in (eliminar, archivo(cliente), archivo(cliente, archivar=False)):
        assert client.post(ruta, {"confirmar": "1"}).status_code == 403
    navegador = ClienteWeb(enforce_csrf_checks=True)
    navegador.force_login(admin_user)
    for ruta in (eliminar, archivo(cliente), archivo(cliente, archivar=False)):
        assert navegador.post(ruta, {"confirmar": "1"}).status_code == 403
    assert (
        navegador.get(
            consulta, {"pagables": "1"}, headers={"X-Stockex-Account": "000"}
        ).status_code
        == 403
    )
    assert (
        navegador.get(
            reverse("fiados_panel"),
            {"fragmento": "abono"},
            headers={"X-Stockex-Account": "000"},
        ).status_code
        == 403
    )
