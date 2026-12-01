import hashlib
import json
from io import StringIO
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from django.utils import timezone

from inventario import anulacion_ventas, caja, fiados, registro_ventas
from inventario.models import Cliente, CuentaPorCobrar, PagoCliente, SesionCaja, Venta

from .test_caja import abrir, datos_cierre, post, rapida
from .test_caja_concurrencia import competir

pytestmark = pytest.mark.django_db


@pytest.fixture
def vendedores():
    call_command("crear_grupos_permisos", stdout=StringIO())
    grupo = Group.objects.get(name="Vendedor")
    usuarios = [User.objects.create_user(f"turno-sintetico-{letra}") for letra in "ab"]
    for usuario in usuarios:
        usuario.groups.add(grupo)
    return usuarios


def enviar(client, ruta, datos, *args, clave=None):
    return client.post(
        reverse(ruta, args=args),
        datos,
        content_type="application/json",
        headers={"Idempotency-Key": clave or str(uuid4())},
    )


def solicitud(sesion, monto=900, metodo="efectivo", **campos):
    return {
        "sesion_caja_id": sesion.pk,
        "modalidad": "rapida",
        "metodo_pago": metodo,
        "monto": monto,
        **campos,
    }


def test_jornadas_aisladas_con_credito_y_abonos_compartidos(
    client, vendedores, admin_user, normal_user, producto
):
    a, b = vendedores
    sa, sb = abrir(a, 1000), abrir(b, 2000)
    usuarios = [Client(), Client()]
    titular = Cliente.objects.create(nombre="Titular sintético", limite_credito=1800)
    producto.stock = 0
    producto.save(update_fields=["stock"])
    ventas = []
    for web, vendedor, sesion, ajena in zip(usuarios, vendedores, (sa, sb), (sb, sa)):
        web.force_login(vendedor)
        assert post(web, "caja_abrir", {"efectivo_inicial": 0}).status_code == 409
        assert web.get(reverse("pos_estado_caja")).json()["sesion_caja_id"] == sesion.pk
        assert (
            web.get(reverse("caja_activa")).json()["sesion"]["propietario_id"]
            == vendedor.pk
        )
        assert (
            web.get(reverse("caja_listado_movimientos", args=[ajena.pk])).status_code
            == 404
        )
        assert (
            web.get(reverse("caja_supervision_detalle", args=[ajena.pk])).status_code
            == 403
        )
        assert (
            post(web, "caja_cerrar", datos_cierre(ajena), ajena.pk).status_code == 404
        )
        datos = {"tipo": "ingreso", "importe": 300, "motivo": "Fondo sintético"}
        assert post(web, "caja_movimiento", datos, ajena.pk).status_code == 404
        assert post(web, "caja_movimiento", datos, sesion.pk).status_code == 201
        assert (
            post(
                web,
                "caja_movimiento",
                {**datos, "tipo": "retiro", "importe": 100},
                sesion.pk,
            ).status_code
            == 201
        )
        assert (
            enviar(web, "registrar_venta_pos", solicitud(ajena)).json()["error"]
            == "sesion_cambiada"
        )

        efectivo = enviar(web, "registrar_venta_pos", solicitud(sesion))
        assert efectivo.status_code == 201
        ventas.append(efectivo.json()["id"])
        assert (
            enviar(
                web, "registrar_venta_pos", solicitud(sesion, 1200, "transferencia")
            ).status_code
            == 201
        )
        detallada = {
            "sesion_caja_id": sesion.pk,
            "modalidad": "detallada",
            "metodo_pago": "tarjeta",
            "items": [
                {"producto_id": producto.pk, "precio_visto": 10000, "cantidad": 1}
            ],
        }
        assert enviar(web, "registrar_venta_pos", detallada).status_code == 201
        fiado = enviar(
            web,
            "registrar_venta_pos",
            solicitud(sesion, 800, "credito", cliente_id=titular.pk),
        )
        assert fiado.status_code == 201
        assert fiado.json()["monto_recibido"] == 0
    assert Venta.objects.filter(usuario=a, sesion_caja=sa).count() == 4
    assert Venta.objects.filter(usuario=b, sesion_caja=sb).count() == 4
    producto.refresh_from_db()
    assert producto.stock == 0
    assert titular.saldo_pendiente == 1600
    base = CuentaPorCobrar.objects.get(venta__sesion_caja=sa)
    assert (
        enviar(
            usuarios[0],
            "registrar_venta_pos",
            solicitud(sa, 300, "credito", cliente_id=titular.pk),
        ).json()["error"]
        == "limite_credito_excedido"
    )

    abono = {"sesion_caja_id": sb.pk, "importe": 300, "metodo_pago": "efectivo"}
    recibo = enviar(usuarios[1], "fiados_abonar", abono, base.pk)
    assert recibo.status_code == 201
    assert (
        PagoCliente.objects.filter(
            usuario=b, sesion_caja=sb, cuenta_por_cobrar=base
        ).count()
        == 1
    )
    assert titular.saldo_pendiente == 1300
    assert caja.consultar_caja(a)[1]["efectivo_esperado"] == 2100
    assert caja.consultar_caja(b)[1]["efectivo_esperado"] == 3400
    client.force_login(normal_user)
    assert client.get(reverse("caja_supervision")).status_code == 403
    assert client.get(reverse("pos_estado_caja")).status_code == 403

    client.force_login(admin_user)
    assert {
        s.pk for s in client.get(reverse("caja_supervision")).context["sesiones"]
    } == {sa.pk, sb.pk}
    panel = client.get(reverse("caja_supervision_detalle", args=[sb.pk]))
    assert panel.context["resumen"]["efectivo_esperado"] == 3400
    assert (
        "<form"
        not in panel.content.decode()
        .split('class="caja-vista">', 1)[1]
        .split("</main>", 1)[0]
    )
    assert post(client, "caja_cerrar", datos_cierre(sa), sa.pk).status_code == 404
    sc = abrir(admin_user)
    assert enviar(client, "registrar_venta_pos", solicitud(sc)).status_code == 201
    anulacion_ventas.anular_venta(admin_user, ventas[0], "Corrección sintética")
    assert caja.consultar_caja(a)[1]["efectivo_esperado"] == 1200
    assert caja.consultar_caja(b)[1]["efectivo_esperado"] == 3400
    assert caja.consultar_caja(admin_user)[1]["efectivo_esperado"] == 900
    sa.refresh_from_db()
    cierre = post(usuarios[0], "caja_cerrar", datos_cierre(sa, 1200), sa.pk)
    assert (
        cierre.status_code == 201
        and cierre.json()["resumen"]["efectivo_esperado"] == 1200
    )
    assert (
        enviar(usuarios[1], "registrar_venta_pos", solicitud(sb, 50)).status_code == 201
    )
    assert caja.consultar_caja(b)[1]["efectivo_esperado"] == 3450
    assert (
        enviar(usuarios[0], "registrar_venta_pos", solicitud(sa)).json()["error"]
        == "caja_no_abierta"
    )


def test_sesion_obsoleta_y_reintento_de_venta_y_abono(client, vendedores, producto):
    a, b = vendedores
    client.force_login(a)
    inicial, ajena = abrir(a), abrir(b)
    titular = Cliente.objects.create(nombre="Titular de recuperación")
    venta = solicitud(inicial, 1000, "credito", cliente_id=titular.pk)
    clave_v, clave_a = str(uuid4()), str(uuid4())
    intento_v = enviar(client, "registrar_venta_pos", venta, clave=clave_v)
    cuenta = intento_v.json()["cuenta_id"]
    abono = {"importe": 200, "metodo_pago": "efectivo", "sesion_caja_id": inicial.pk}
    intento_a = enviar(client, "fiados_abonar", abono, cuenta, clave=clave_a)
    assert intento_v.status_code == intento_a.status_code == 201
    inicial.refresh_from_db()
    assert (
        post(client, "caja_cerrar", datos_cierre(inicial, 200), inicial.pk).status_code
        == 201
    )
    siguiente = abrir(a)
    detalle = {
        "sesion_caja_id": inicial.pk,
        "modalidad": "detallada",
        "metodo_pago": "transferencia",
        "items": [{"producto_id": producto.pk, "precio_visto": 10000, "cantidad": 1}],
    }
    assert (
        enviar(client, "registrar_venta_pos", detalle).json()["error"]
        == "sesion_cambiada"
    )
    for ruta, original, clave, args in (
        ("registrar_venta_pos", venta, clave_v, ()),
        ("fiados_abonar", abono, clave_a, (cuenta,)),
    ):
        respuesta = enviar(client, ruta, original, *args, clave=clave)
        assert (
            respuesta.status_code == 200
            and respuesta.json()["sesion_caja_id"] == inicial.pk
        )
        vieja = enviar(client, ruta, original, *args)
        assert vieja.status_code == 409
        assert (
            vieja.json()["error"] == "sesion_cambiada"
            and vieja.json()["sesion_caja_id"] == siguiente.pk
        )
        legado = {k: v for k, v in original.items() if k != "sesion_caja_id"}
        assert enviar(client, ruta, legado, *args).json()["error"] == "sesion_requerida"
        assert (
            enviar(
                client,
                ruta,
                {**original, "sesion_caja_id": siguiente.pk},
                *args,
                clave=clave,
            ).json()["error"]
            == "clave_en_conflicto"
        )
    assert (
        Venta.objects.count()
        == PagoCliente.objects.count()
        == CuentaPorCobrar.objects.count()
        == 1
    )
    assert not siguiente.ventas.exists() and not ajena.abonos.exists()


@pytest.mark.django_db(transaction=True)
def test_cajas_concurrentes_credito_abono_y_continuidad(vendedores):
    a, b = vendedores
    sa, sb = competir(lambda: abrir(a), lambda: abrir(b))
    assert sa.propietario_id == a.pk and sb.propietario_id == b.pk
    va, vb = competir(
        lambda: rapida(a, sesion_caja_id=sa.pk),
        lambda: rapida(b, sesion_caja_id=sb.pk),
    )
    assert (va.sesion_caja_id, vb.sesion_caja_id) == (sa.pk, sb.pk)
    cliente = Cliente.objects.create(nombre="Crédito concurrente", limite_credito=1000)
    ganador, rechazo = competir(
        lambda: registro_ventas.registrar_venta(
            a, str(uuid4()), solicitud(sa, 600, "credito", cliente_id=cliente.pk)
        ),
        lambda: registro_ventas.registrar_venta(
            b, str(uuid4()), solicitud(sb, 600, "credito", cliente_id=cliente.pk)
        ),
    )
    assert rechazo == "limite_credito_excedido"

    def abonar(usuario, sesion):
        return fiados.registrar_abono(
            usuario,
            ganador.cuenta_id,
            str(uuid4()),
            {"sesion_caja_id": sesion.pk, "importe": 400, "metodo_pago": "efectivo"},
        )

    pago, rechazo = competir(lambda: abonar(b, sb), lambda: abonar(a, sa))
    assert pago.registro.sesion_caja_id == sb.pk and rechazo == "abono_supera_saldo"
    assert cliente.saldo_pendiente == 200
    sa.refresh_from_db()
    cerrada, venta = competir(
        lambda: caja.cerrar_caja(a, sa.pk, str(uuid4()), datos_cierre(sa, 900)),
        lambda: rapida(b, sesion_caja_id=sb.pk),
    )
    assert cerrada.registro.resumen_cierre["efectivo_esperado"] == 900
    assert venta.sesion_caja_id == sb.pk
    assert caja.consultar_caja(b)[1]["efectivo_esperado"] == 2200


@pytest.mark.django_db(transaction=True)
def test_migracion_caja_compartida_y_recuperacion_anterior(
    admin_user, normal_user, client
):
    anterior = [("inventario", "0026_autonomia_vendedor")]
    nueva = [("inventario", "0027_cajas_independientes")]
    estado = MigrationExecutor(connection).migrate(anterior)
    sesion_model = estado.apps.get_model("inventario", "SesionCaja")
    compartida = sesion_model.objects.create(
        abierta_por_id=admin_user.pk,
        clave_apertura=uuid4(),
        efectivo_inicial=10,
    )
    try:
        with pytest.raises(CommandError, match="caja compartida"):
            call_command("comprobar_transicion_cajas", stdout=StringIO())
        with pytest.raises(RuntimeError, match="caja compartida"):
            MigrationExecutor(connection).migrate(nueva)

        instantanea = {
            "efectivo_esperado": 10,
            "diferencia": 0,
            "clasificacion": "cuadrada",
        }
        sesion_model.objects.filter(pk=compartida.pk).update(
            cerrada_en=timezone.now(),
            cerrada_por_id=normal_user.pk,
            efectivo_contado=10,
            clave_cierre=uuid4(),
            resumen_cierre=instantanea,
        )
        historica = estado.apps.get_model("inventario", "Venta")
        registros = estado.apps.get_model("inventario", "RegistroVenta")
        cliente = estado.apps.get_model("inventario", "Cliente").objects.create(
            nombre="Titular histórico"
        )
        deudas = estado.apps.get_model("inventario", "CuentaPorCobrar")
        pagos = estado.apps.get_model("inventario", "PagoCliente")
        envios = estado.apps.get_model("inventario", "EnvioCierreCaja")
        correo = envios.objects.create(
            sesion_id=compartida.pk,
            destinatario="sintetico@example.invalid",
            comercio="Prueba",
            responsable_apertura="A",
            responsable_cierre="B",
            limite_intentos=1,
        )
        enviado = envios.objects.create(
            sesion_id=compartida.pk,
            destinatario="enviado@example.invalid",
            comercio="Prueba",
            responsable_apertura="A",
            responsable_cierre="B",
            limite_intentos=1,
            estado="enviado",
            confirmado_en=timezone.now(),
        )
        cuerpo = {"modalidad": "rapida", "metodo_pago": "efectivo", "monto": 30}
        huella = hashlib.sha256(
            json.dumps(
                {**cuerpo, "monto_recibido": None},
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        venta = historica.objects.create(
            numero_venta="HISTORICA-A",
            usuario_id=admin_user.pk,
            sesion_caja_id=compartida.pk,
            modalidad="rapida",
            metodo_pago="efectivo",
            monto_recibido=30,
            total=30,
        )
        otra = historica.objects.create(
            numero_venta="HISTORICA-B",
            usuario_id=normal_user.pk,
            sesion_caja_id=compartida.pk,
            cancelada=True,
        )
        movimientos = estado.apps.get_model("inventario", "MovimientoCaja")
        movimiento = movimientos.objects.create(
            sesion_id=compartida.pk,
            usuario_id=normal_user.pk,
            tipo="retiro",
            importe=10,
            motivo="Registro sintético",
            clave=uuid4(),
        )
        anulaciones = estado.apps.get_model("inventario", "AnulacionVenta")
        anulacion = anulaciones.objects.create(
            venta_id=otra.pk,
            usuario_id=admin_user.pk,
            motivo="Registro sintético",
        )
        registro = registros.objects.create(
            usuario_id=admin_user.pk, clave=uuid4(), huella=huella, venta_id=venta.pk
        )
        deuda = deudas.objects.create(
            cliente_id=cliente.pk,
            monto_total=100,
            monto_pagado=20,
            estado="parcial",
            fecha_emision=timezone.localdate(),
        )
        pago = pagos.objects.create(
            cuenta_por_cobrar_id=deuda.pk,
            usuario_id=admin_user.pk,
            clave=uuid4(),
            sesion_caja_id=compartida.pk,
            monto=20,
            metodo_pago="efectivo",
            referencia="",
            notas="",
            fecha_pago=timezone.localdate(),
        )
        call_command("comprobar_transicion_cajas", stdout=StringIO())
        call_command("migrate", "inventario", verbosity=0)
        call_command("migrate", "inventario", verbosity=0)
        despues = SesionCaja.objects.get(pk=compartida.pk)
        assert despues.propietario_id is None and despues.resumen_cierre == instantanea
        assert Venta.objects.get(pk=otra.pk).usuario_id == normal_user.pk
        assert PagoCliente.objects.get(pk=pago.pk).sesion_caja_id == compartida.pk
        assert despues.envios_cierre.get(pk=correo.pk).estado == "pendiente"
        assert (
            despues.envios_cierre.get(pk=enviado.pk).confirmado_en
            == enviado.confirmado_en
        )
        assert despues.movimientos.get(pk=movimiento.pk).usuario_id == normal_user.pk
        assert anulaciones.objects.get(pk=anulacion.pk).venta_id == otra.pk
        assert (
            Permission.objects.get(codename="supervisar_cajas")
            .group_set.filter(name="Administrador")
            .exists()
        )

        client.force_login(admin_user)
        recuperada = enviar(
            client, "registrar_venta_pos", cuerpo, clave=str(registro.clave)
        )
        assert recuperada.status_code == 200 and recuperada.json()["id"] == venta.pk
        abono = enviar(
            client,
            "fiados_abonar",
            {"importe": 20, "metodo_pago": "efectivo"},
            deuda.pk,
            clave=str(pago.clave),
        )
        assert abono.status_code == 200 and abono.json()["id"] == pago.pk

        MigrationExecutor(connection).migrate(anterior)
        assert sesion_model.objects.get(pk=compartida.pk).resumen_cierre == instantanea
        MigrationExecutor(connection).migrate(nueva)
        # La apertura invoca el servicio actual con el esquema completo instalado.
        call_command("migrate", "inventario", verbosity=0)
        activa = abrir(admin_user)
        with pytest.raises(RuntimeError, match="eliminaría su propiedad"):
            MigrationExecutor(connection).migrate(anterior)
        assert SesionCaja.objects.get(pk=activa.pk).propietario_id == admin_user.pk
    finally:
        ejecutor = MigrationExecutor(connection)
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())
