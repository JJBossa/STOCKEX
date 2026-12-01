from importlib import import_module
from io import StringIO
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from django.utils import timezone

from inventario.models import (
    Cliente,
    CuentaPorCobrar,
    PagoCliente,
    Producto,
    SesionCaja,
    Venta,
)

from .test_caja import datos_cierre, post

pytestmark = pytest.mark.django_db


@pytest.fixture
def vendedor(normal_user):
    call_command("crear_grupos_permisos", stdout=StringIO())
    normal_user.groups.add(Group.objects.get(name="Vendedor"))
    return normal_user


def alta(client, usuario, datos, clave=None, **headers):
    return post(
        client,
        "crear_cliente_pos",
        datos,
        clave=clave,
        **{"X-Stockex-Account": str(usuario.pk), **headers},
    )


def test_jornada_y_trazabilidad_de_vendedor(client, vendedor, admin_user, producto):
    login = client.post(
        reverse("login"), {"username": vendedor.username, "password": "testpass123"}
    )
    assert login.status_code == 302
    inicio = client.get(reverse("inicio")).content.decode()
    assert (
        ">Abrir caja</a>" in inicio and "Abre la caja para registrar ventas" in inicio
    )
    assert not SesionCaja.objects.exists()
    apertura = post(client, "caja_abrir", {"efectivo_inicial": 1000})
    assert apertura.status_code == 201
    sesion = SesionCaja.objects.get(pk=apertura.json()["id"], abierta_por=vendedor)

    producto.stock = 0
    producto.save(update_fields=["stock"])
    rapida = {"modalidad": "rapida", "monto": 900}
    detallada = {
        "modalidad": "detallada",
        "items": [{"producto_id": producto.pk, "precio_visto": 10000, "cantidad": 1}],
    }
    for venta, metodo in [
        (rapida, "efectivo"),
        (detallada, "tarjeta"),
        (rapida, "transferencia"),
    ]:
        resp = post(client, "registrar_venta_pos", {**venta, "metodo_pago": metodo})
        assert resp.status_code == 201
    assert Producto.objects.get(pk=producto.pk).stock == 0

    for tipo, importe in [("ingreso", 200), ("retiro", 100)]:
        resp = post(
            client,
            "caja_movimiento",
            {"tipo": tipo, "importe": importe, "motivo": "Sintético"},
            sesion.pk,
        )
        assert resp.status_code == 201

    cliente = Cliente.objects.create(nombre="Con límite sintético", limite_credito=1000)
    existente = client.get(reverse("fiados_buscar_clientes"), {"q": "límite"}).json()
    assert existente["clientes"][0]["id"] == cliente.pk
    monto_fiado = {**rapida, "metodo_pago": "credito", "cliente_id": cliente.pk}
    resp = post(client, "registrar_venta_pos", monto_fiado)
    assert resp.status_code == 201
    cuenta = resp.json()["cuenta_id"]
    assert resp.json()["monto_recibido"] == 0
    resp = post(client, "registrar_venta_pos", monto_fiado)
    assert resp.json()["error"] == "limite_credito_excedido"
    saldo = client.get(reverse("fiados_saldo", args=[cliente.pk])).json()
    assert (saldo["saldo"], saldo["limite_credito"]) == (900, 1000)

    nuevo = alta(client, vendedor, {"nombre": "Apodo sintético"}).json()["id"]
    resp = post(
        client,
        "registrar_venta_pos",
        {**detallada, "metodo_pago": "credito", "cliente_id": nuevo},
    )
    assert resp.status_code == 201
    segunda_cuenta = resp.json()["cuenta_id"]
    assert resp.json()["monto_recibido"] == 0
    assert client.get(reverse("fiados_panel")).status_code == 200
    assert client.get(reverse("fiados_cuenta_html", args=[cuenta])).status_code == 200
    for id_cuenta, importe, metodo in [
        (cuenta, 300, "efectivo"),
        (cuenta, 600, "tarjeta"),
        (segunda_cuenta, 10000, "transferencia"),
    ]:
        clave = str(uuid4())
        datos = {"importe": importe, "metodo_pago": metodo}
        assert (
            post(client, "fiados_abonar", datos, id_cuenta, clave=clave).status_code
            == 201
        )
        assert (
            post(client, "fiados_abonar", datos, id_cuenta, clave=clave).status_code
            == 200
        )
    assert CuentaPorCobrar.objects.filter(estado="pagado").count() == 2
    assert PagoCliente.objects.filter(sesion_caja=sesion, usuario=vendedor).count() == 3
    assert Venta.objects.filter(sesion_caja=sesion, usuario=vendedor).count() == 5

    cotizacion = post(
        client,
        "crear_cotizacion",
        {
            "cliente_id": cliente.pk,
            "fecha_vencimiento": timezone.localdate().isoformat(),
            "items": [{"producto_id": producto.pk, "cantidad": 2}],
        },
        **{"X-Stockex-Account": str(vendedor.pk)},
    )
    assert cotizacion.status_code == 201
    datos_cotizacion = cotizacion.json()
    assert datos_cotizacion["total"] == 20_000
    assert client.get(datos_cotizacion["detalle"]).status_code == 200
    assert (
        client.get(
            reverse("imprimir_cotizacion", args=[datos_cotizacion["cotizacion_id"]]),
            {"tipo": "a4"},
        )["Content-Type"]
        == "application/pdf"
    )

    sesion.refresh_from_db()
    cierre = post(
        client,
        "caja_cerrar",
        datos_cierre(sesion, 2290, observaciones="Diferencia sintética"),
        sesion.pk,
    )
    assert cierre.status_code == 201
    assert cierre.json()["resumen"]["efectivo_esperado"] == 2300
    assert cierre.json()["resumen"]["diferencia"] == -10
    sesion.refresh_from_db()
    assert sesion.cerrada_por == vendedor
    assert not client.get(reverse("pos_estado_caja")).json()["abierta"]
    assert (
        post(
            client, "registrar_venta_pos", {**rapida, "metodo_pago": "efectivo"}
        ).status_code
        == 409
    )
    assert client.get(reverse("caja_cierres")).status_code == 403
    assert (
        client.get(reverse("caja_detalle_cierre", args=[sesion.pk])).status_code == 403
    )

    externa = Venta.objects.create(
        usuario=admin_user, total=200, numero_venta="EXTERNA-STK"
    )
    assert client.get(reverse("detalle_venta", args=[externa.pk])).status_code == 404
    assert b"EXTERNA-STK" not in client.get(reverse("listar_ventas")).content
    assert client.post(reverse("logout")).status_code == 302
    assert client.get(reverse("inicio")).status_code == 302


def test_alta_pos_restringida_csrf_identidad_y_revocacion(vendedor, admin_user):
    client = Client(enforce_csrf_checks=True)
    datos = {"nombre": "Cliente sintético"}
    assert client.get(reverse("crear_cliente_pos")).status_code == 302
    client.force_login(vendedor)
    assert client.get(reverse("crear_cliente_pos")).status_code == 405
    assert alta(client, vendedor, datos).status_code == 403
    token = client.get(reverse("punto_venta")).cookies["csrftoken"].value
    csrf = {"X-CSRFToken": token}
    assert post(client, "crear_cliente_pos", datos, **csrf).status_code == 403
    assert alta(client, admin_user, datos, **csrf).status_code == 403
    for campo in (
        "limite_credito",
        "saldo_pendiente",
        "activo",
        "tipo_cliente",
        "usuario_id",
    ):
        respuesta = alta(client, vendedor, {**datos, campo: "123"}, **csrf)
        assert respuesta.status_code == 400
        assert respuesta.json()["error"] == "campos_invalidos"
    assert not Cliente.objects.exists()
    for ruta in (
        "crear_cliente",
        "listar_clientes",
        "listar_usuarios",
        "caja_historial",
    ):
        assert client.get(reverse(ruta)).status_code == 403
    creado = alta(client, vendedor, datos, **csrf)
    assert creado.status_code == 201
    id_cliente = creado.json()["id"]
    for ruta in ("editar_cliente", "eliminar_cliente", "detalle_cliente"):
        assert (
            client.post(reverse(ruta, args=[id_cliente]), {}, headers=csrf).status_code
            == 403
        )
    assert (
        client.post(reverse("crear_cuenta_cobrar"), {}, headers=csrf).status_code == 403
    )

    grupo = vendedor.groups.get(name="Vendedor")
    for codigo in ("crear_cliente_pos", "registrar_venta_fiada", "registrar_venta"):
        permiso = Permission.objects.get(
            content_type__app_label="inventario", codename=codigo
        )
        grupo.permissions.remove(permiso)
        assert alta(client, vendedor, datos, **csrf).status_code == 403
        grupo.permissions.add(permiso)
    for codigo, ruta, cuerpo in [
        ("abrir_caja", "caja_abrir", {"efectivo_inicial": 0}),
        ("consultar_cuentas_por_cobrar", "fiados_panel", None),
    ]:
        grupo.permissions.remove(Permission.objects.get(codename=codigo))
        if cuerpo:
            assert post(client, ruta, cuerpo, **csrf).status_code == 403
        else:
            assert client.get(reverse(ruta)).status_code == 403


def test_alta_repite_cuerpo_original_y_persiste_cliente_aunque_falle_venta(
    client, vendedor, admin_user
):
    client.force_login(vendedor)
    datos = {"nombre": "Sin identificador sintético"}
    clave = str(uuid4())
    creada = alta(client, vendedor, datos, clave)
    repetida = alta(client, vendedor, datos, clave)
    assert (creada.status_code, repetida.status_code) == (201, 200)
    assert repetida.json() == {**creada.json(), "repetida": True}
    id_cliente = creada.json()["id"]
    assert Cliente.objects.get(pk=id_cliente).limite_credito == 0
    assert (
        alta(client, vendedor, {**datos, "telefono": "555-000"}, clave).json()["error"]
        == "clave_en_conflicto"
    )
    client.force_login(admin_user)
    assert alta(client, vendedor, datos, clave).status_code == 403
    client.force_login(vendedor)
    resp = post(
        client,
        "registrar_venta_pos",
        {
            "modalidad": "rapida",
            "metodo_pago": "credito",
            "cliente_id": id_cliente,
            "monto": 999,
        },
    )
    assert resp.json()["error"] == "caja_no_abierta"
    assert not Venta.objects.exists()
    assert not CuentaPorCobrar.objects.exists()
    assert Cliente.objects.count() == 1
    assert alta(client, vendedor, datos, clave).json()["id"] == id_cliente


def test_rut_normalizado_homonimos_y_proteccion_de_limites(client, vendedor):
    client.force_login(vendedor)
    titular = Cliente.objects.create(nombre="Álvaro Sintético", limite_credito=500)
    assert (
        alta(client, vendedor, {"nombre": "alvaro  sintético"}).json()["error"]
        == "identidad_no_confirmada"
    )
    assert (
        alta(
            client, vendedor, {"nombre": titular.nombre, "coincidencias": [titular.pk]}
        ).status_code
        == 409
    )
    Cliente.objects.create(nombre="Persona inactiva", activo=False)
    assert alta(client, vendedor, {"nombre": "Persona inactiva"}).status_code == 409
    assert alta(client, vendedor, {"nombre": "  "}).status_code == 400
    assert alta(client, vendedor, {"nombre": "…"}).status_code == 400

    homonimo = Cliente.objects.create(nombre="Nombre repetido")
    datos = {"nombre": homonimo.nombre}
    respuesta = alta(client, vendedor, datos)
    assert respuesta.status_code == 409
    assert respuesta.json()["clientes"] == [
        {"id": homonimo.pk, "nombre": homonimo.nombre, "rut": None}
    ]
    assert (
        alta(client, vendedor, {**datos, "coincidencias": [homonimo.pk]}).status_code
        == 201
    )
    assert Cliente.objects.filter(nombre=homonimo.nombre).count() == 2

    con_rut = Cliente.objects.create(nombre="Titular de RUT", rut="12.345.678-5")
    datos = {
        "nombre": "Ficha sintética",
        "rut": "12 345 6785",
        "telefono": "555-000",
        "email": "sintetico@example.invalid",
        "direccion": "Dirección sintética",
        "notas": "Observación sintética",
    }
    assert alta(client, vendedor, datos).json()["error"] == "rut_en_conflicto"
    assert alta(client, vendedor, {**datos, "rut": "11.111.111-2"}).status_code == 400
    creada = alta(client, vendedor, {**datos, "rut": "11.111.111-1"})
    assert creada.status_code == 201
    ficha = Cliente.objects.get(pk=creada.json()["id"])
    assert (ficha.rut, ficha.direccion, ficha.notas) == (
        "11111111-1",
        datos["direccion"],
        datos["notas"],
    )
    buscar = reverse("fiados_buscar_clientes")
    assert (
        client.get(buscar, {"q": "123456785"}).json()["clientes"][0]["id"] == con_rut.pk
    )
    assert (
        client.get(buscar, {"q": "11.111.111-1"}).json()["clientes"][0]["id"]
        == ficha.pk
    )


@pytest.mark.django_db(transaction=True)
def test_migracion_aditiva_repetible_y_permiso_antes_de_post_migrate():
    migracion = import_module("inventario.migrations.0026_autonomia_vendedor")
    anterior = [("inventario", "0025_preferencias_operativas")]
    actual = [("inventario", "0026_autonomia_vendedor")]
    try:
        esquema_anterior = MigrationExecutor(connection).migrate(anterior)
        vendedor, _ = Group.objects.get_or_create(name="Vendedor")
        administrador, _ = Group.objects.get_or_create(name="Administrador")
        otro = Permission.objects.get(codename="view_user")
        vendedor.permissions.add(otro)
        administrador.permissions.add(otro)
        usuario = User.objects.create_user("migracion-sintetica")
        vendedor.user_set.add(usuario)
        existente = esquema_anterior.apps.get_model(
            "inventario", "Cliente"
        ).objects.create(nombre="Ficha previa sintética", limite_credito=300)
        Permission.objects.filter(codename="crear_cliente_pos").delete()
        vendedor.permissions.remove(*Permission.objects.filter(codename="abrir_caja"))
        assert not vendedor.permissions.filter(codename="abrir_caja").exists()

        executor = MigrationExecutor(connection)
        estado = executor.migrate(actual)
        assert vendedor.permissions.filter(codename="crear_cliente_pos").exists()
        assert administrador.permissions.filter(codename="crear_cliente_pos").exists()
        permisos = set(vendedor.permissions.values_list("codename", flat=True))
        historicos = {
            permiso
            for permisos_modelo in migracion.PERMISOS_VENDEDOR.values()
            for permiso in permisos_modelo
        }
        assert historicos <= permisos and otro.codename in permisos
        with connection.schema_editor() as editor:
            migracion.asignar_permisos(estado.apps, editor)
        call_command("migrate", "inventario", verbosity=0)
        call_command("crear_grupos_permisos", stdout=StringIO())
        permisos_correo = {"consultar_correo_documento", "solicitar_correo_documento"}
        permisos_soporte = {
            "crear_incidencia_soporte",
            "consultar_incidencias_propias",
            "responder_incidencias_propias",
            "consultar_adjuntos_soporte",
        }
        esperados = (
            permisos
            | {"view_cotizacion", "add_cotizacion"}
            | permisos_correo
            | permisos_soporte
        )
        assert set(vendedor.permissions.values_list("codename", flat=True)) == esperados
        assert administrador.permissions.filter(pk=otro.pk).exists()
        assert User.objects.get(pk=usuario.pk).groups.get() == vendedor
        assert Cliente.objects.get(pk=existente.pk).limite_credito == 300

        MigrationExecutor(connection).migrate(anterior)
        assert set(vendedor.permissions.values_list("codename", flat=True)) == (
            esperados - permisos_correo - permisos_soporte
        )
    finally:
        ejecutor = MigrationExecutor(connection)
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())
