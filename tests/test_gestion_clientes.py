from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission, User
from django.db import connection
from django.db.migrations.exceptions import IrreversibleError
from django.db.migrations.executor import MigrationExecutor
from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from django.utils import timezone

from inventario import anulacion_ventas, fiados, registro_ventas
from inventario.consolidacion_clientes import consolidar, revisar, sellar_revision
from inventario.models import (
    AnulacionVenta,
    Cliente,
    ConsolidacionCliente,
    Cotizacion,
    CuentaPorCobrar,
    Devolucion,
    EnvioCierreCaja,
    PagoCliente,
    RegistroVenta,
    SesionCaja,
    Venta,
)

from .test_caja import abrir
from .test_caja_concurrencia import competir
from .test_fiados import cerrar, fiar, pagar, solicitud

pytestmark = pytest.mark.django_db


@pytest.fixture
def vendedores():
    grupo, _ = Group.objects.get_or_create(name="Vendedor")
    grupo.permissions.add(
        *Permission.objects.filter(
            codename__in=(
                "registrar_venta",
                "registrar_venta_fiada",
                "crear_cliente_pos",
                "abrir_caja",
                "consultar_cuentas_por_cobrar",
                "registrar_abono",
            )
        )
    )
    usuarios = [User.objects.create_user(f"turno-gestion-{letra}") for letra in "ab"]
    for usuario in usuarios:
        usuario.groups.add(grupo)
    return usuarios


def url_comparar(a, b):
    return reverse("comparar_clientes", query={"principal": a.pk, "duplicado": b.pk})


def datos_confirmacion(cliente, principal, duplicado):
    previa = cliente.get(url_comparar(principal, duplicado))
    assert previa.status_code == 200 and previa.context["sello"]
    return previa, {
        "principal": principal.pk,
        "duplicado": duplicado.pk,
        "sello": previa.context["sello"],
        "motivo": "Identidad verificada en prueba sintética",
        "limite": previa.context["resumen"]["limite"],
        "confirmar": "si",
    }


def test_busqueda_normalizada_y_confidencial(client, vendedores):
    client.force_login(vendedores[0])
    exacto, otro, cercano, inactivo = Cliente.objects.bulk_create(
        [
            Cliente(
                nombre="Álvaro    Muñoz",
                rut="12.345.678-5",
                telefono="+56 9 2345 6789",
                email="sintetico@example.invalid",
                direccion="Dirección sintética",
                notas="Nota sintética",
                limite_credito=2000,
            ),
            Cliente(nombre="Alvaro Muñoz"),
            Cliente(nombre="Álvaro Muñiz"),
            Cliente(nombre="Álvaro Muñoz", activo=False),
        ]
    )
    ruta = reverse("fiados_buscar_clientes")
    for consulta in (
        exacto.identificador,
        f"#{exacto.pk:04}",
        str(exacto.pk),
        "123456785",
        "012.345.678-5",
        "923456789",
        "+56 (9) 2345-6789",
    ):
        listado = client.get(ruta, {"q": consulta, "clasificar": "1"}).json()[
            "clientes"
        ]
        assert listado[0] == {
            "id": exacto.pk,
            "identificador": exacto.identificador,
            "nombre": exacto.nombre,
            "rut": exacto.rut,
            "telefono_final": "6789",
            "coincidencia": "exacta",
        }
    respuesta = client.get(ruta, {"q": " ALVARO     MUNOZ ", "clasificar": "1"})
    filas = respuesta.json()["clientes"]
    assert [(fila["id"], fila["coincidencia"]) for fila in filas] == [
        (exacto.pk, "exacta"),
        (otro.pk, "exacta"),
        (cercano.pk, "aproximada"),
    ]
    assert inactivo.pk not in [fila["id"] for fila in filas]
    assert all(
        x not in respuesta.content for x in (b"example.invalid", b"Nota", b"923456789")
    )
    assert (
        client.get(ruta, {"q": "MuNoZ", "clasificar": "1"}).json()["clientes"][0][
            "coincidencia"
        ]
        == "parcial"
    )
    exacto.nombre = "Apodo Sintético"
    exacto.save(update_fields=["nombre"])
    assert (
        client.get(ruta, {"q": "apodo sintetico"}).json()["clientes"][0]["id"]
        == exacto.pk
    )


def test_pares_y_edicion_administrativa(
    client, admin_user, vendedores, django_assert_max_num_queries
):
    a, b, c, d = Cliente.objects.bulk_create(
        [
            Cliente(
                nombre="Ágata  González", rut="12.345.678-5", telefono="+56911112222"
            ),
            Cliente(nombre="Ágata Gonzáles", rut="12345678-5"),
            Cliente(nombre="Ficha independiente", telefono="911112222"),
            Cliente(nombre="agata gonzalez"),
        ]
    )
    client.force_login(vendedores[0])
    assert client.get(reverse("posibles_duplicados")).status_code == 403
    assert client.get(url_comparar(a, b)).status_code == 403
    assert client.post(reverse("editar_cliente", args=[a.pk])).status_code == 403
    client.force_login(admin_user)
    with django_assert_max_num_queries(9):
        respuesta = client.get(reverse("posibles_duplicados"))
    assert respuesta.status_code == 200
    pares = {
        (x.pk, y.pk): (motivos, fuerte)
        for x, y, motivos, fuerte in respuesta.context["pares"]
    }
    assert pares[a.pk, b.pk] == (["RUT coincidente", "Nombre similar"], True)
    assert pares[a.pk, c.pk] == (["Teléfono coincidente"], False)
    assert pares[a.pk, d.pk] == (["Nombre coincidente"], False)
    id_original = a.identificador
    assert (
        client.post(
            reverse("editar_cliente", args=[a.pk]),
            {
                "nombre": "Apodo corregido",
                "email": "contacto@example.invalid",
                "telefono": "911112233",
                "direccion": "Sector de prueba",
                "notas": "Nota de prueba",
                "activo": "on",
            },
        ).status_code
        == 302
    )
    a.refresh_from_db()
    assert a.identificador == id_original and a.nombre_busqueda == "apodo corregido"
    ficha = client.get(reverse("detalle_cliente", args=[a.pk]))
    assert all(
        valor in ficha.content.decode()
        for valor in (id_original, a.email, a.direccion, a.notas)
    )
    listado = client.get(reverse("listar_clientes"), {"q": id_original})
    assert [cliente.pk for cliente in listado.context["clientes"]] == [a.pk]


def test_consolidacion_conserva_operaciones_y_reintentos(
    client, admin_user, vendedores
):
    vendedor_a, vendedor_b = vendedores
    caja_a, caja_b = abrir(vendedor_a), abrir(vendedor_b)
    client.force_login(vendedor_a)
    clave_alta = str(uuid4())
    cuerpo_alta = {
        "nombre": "Apodo de prueba",
        "telefono": "+56 9 1111 5555",
        "notas": "Original",
    }
    headers = {"Idempotency-Key": clave_alta, "X-Stockex-Account": str(vendedor_a.pk)}
    alta = client.post(
        reverse("crear_cliente_pos"),
        cuerpo_alta,
        content_type="application/json",
        headers=headers,
    )
    assert alta.status_code == 201
    duplicado = Cliente.objects.get(pk=alta.json()["id"])
    duplicado.limite_credito = 1400
    duplicado.save(update_fields=["limite_credito"])
    principal = Cliente.objects.create(
        nombre="Titular de prueba", notas="Datos de la principal"
    )
    venta_datos = solicitud(duplicado, 500, sesion_caja_id=caja_a.pk)
    clave_venta = str(uuid4())
    venta = registro_ventas.registrar_venta(vendedor_a, clave_venta, venta_datos)
    pendiente = CuentaPorCobrar.objects.get(pk=venta.cuenta_id)
    clave_abono = str(uuid4())
    parcial = pagar(vendedor_b, pendiente, 100, clave=clave_abono).registro
    _, pagada = fiar(vendedor_a, duplicado, 200)
    pagar(vendedor_b, pagada, 200)
    anulada, cancelada = fiar(vendedor_a, duplicado, 100)
    anulacion_ventas.anular_venta(admin_user, anulada.pk, "Anulación de prueba")
    para_anular, cuenta_anulable = fiar(vendedor_a, duplicado, 100)
    fiar(vendedor_b, principal, 300)
    # Venta histórica no fiada en una caja compartida ya cerrada.
    compartida = cerrar(admin_user, abrir(admin_user), 0)
    SesionCaja.objects.filter(pk=compartida.pk).update(propietario=None)
    EnvioCierreCaja.objects.create(
        sesion=compartida,
        destinatario="cierre@example.invalid",
        comercio="Prueba",
        responsable_apertura="Prueba",
        responsable_cierre="Prueba",
        limite_intentos=3,
        estado="enviado",
        confirmado_en=timezone.now(),
    )
    antigua = Venta.objects.create(
        cliente=duplicado, usuario=vendedor_a, sesion_caja=compartida, total=800
    )
    Devolucion.objects.create(
        cliente=duplicado,
        venta=antigua,
        numero_devolucion="DEV-SINTETICA",
        tipo_devolucion="parcial",
        monto_devolver=100,
        metodo_reembolso="efectivo",
        motivo="Historial de prueba",
    )
    Cotizacion.objects.create(
        cliente=duplicado,
        usuario=vendedor_a,
        fecha_vencimiento=timezone.localdate(),
        subtotal=500,
        total=500,
    )
    saldo_previo = sum(fiados.saldo_cliente(c)["saldo"] for c in [principal, duplicado])
    modelos = [
        Venta,
        CuentaPorCobrar,
        PagoCliente,
        AnulacionVenta,
        RegistroVenta,
        SesionCaja,
        EnvioCierreCaja,
        Cotizacion,
        Devolucion,
    ]
    fotografia = {
        modelo: list(modelo.objects.order_by("pk").values()) for modelo in modelos
    }

    client.force_login(admin_user)
    previa, datos = datos_confirmacion(client, principal, duplicado)
    assert previa.context["resumen"]["saldo"] == saldo_previo == 800
    assert previa.context["resumen"]["limites_distintos"]
    assert previa.context["resumen"]["duplicado"]["anuladas"] == 1
    ruta = reverse("comparar_clientes")
    assert client.post(ruta, {**datos, "confirmar": ""}).status_code == 400
    assert client.post(ruta, {**datos, "limite": 0}).status_code == 409
    otra = Cliente.objects.create(nombre="Otra persona")
    assert client.post(ruta, {**datos, "principal": otra.pk}).status_code == 409
    assert not ConsolidacionCliente.objects.exists()
    assert client.post(ruta, datos).status_code == 302
    assert client.post(ruta, datos).status_code == 302
    auditoria = ConsolidacionCliente.objects.get()
    assert (auditoria.principal, auditoria.duplicado, auditoria.usuario) == (
        principal,
        duplicado,
        admin_user,
    )
    assert auditoria.motivo == datos["motivo"] and auditoria.fecha
    assert (
        auditoria.resultado["saldo"] == saldo_previo
        and auditoria.resultado["limite"] == 1400
    )
    duplicado.refresh_from_db()
    principal.refresh_from_db()
    assert duplicado.principal_id == principal.pk and not duplicado.activo
    assert duplicado.notas == "Original" and principal.notas == "Datos de la principal"
    assert fiados.saldo_cliente(principal)["saldo"] == saldo_previo
    for modelo in modelos:
        assert list(modelo.objects.order_by("pk").values()) == fotografia[modelo]
    ficha = client.get(reverse("detalle_cliente", args=[principal.pk]))
    assert {x.pk for x in ficha.context["cuentas_por_cobrar"]} >= {
        pendiente.pk,
        pagada.pk,
        cancelada.pk,
    }
    assert parcial in ficha.context["abonos"]
    directorio = client.get(reverse("listar_clientes"), {"orden": "saldo_pendiente"})
    filas = {fila.pk: fila for fila in directorio.context["clientes"]}
    titular, vinculada = filas[principal.pk], filas[duplicado.pk]
    assert (titular.resumen_ventas, titular.resumen_anuladas) == (5, 1)
    assert (titular.resumen_compras, titular.resumen_saldo) == (1900, saldo_previo)
    assert (titular.resumen_abonos, titular.resumen_cuentas) == (2, 5)
    assert (vinculada.resumen_compras, vinculada.resumen_saldo) == (1600, 500)
    assert not titular.resumen_inconsistente and not vinculada.resumen_inconsistente
    panel = client.get(reverse("fiados_panel"))
    titular = next(x for x in panel.context["pagina"] if x.pk == principal.pk)
    assert titular.saldo == saldo_previo and panel.context["totales"]["clientes"] == 1
    assert (
        client.post(
            reverse("editar_cliente", args=[duplicado.pk]), {"activo": "on"}
        ).status_code
        == 409
    )
    assert (
        client.post(reverse("eliminar_cliente", args=[duplicado.pk])).status_code == 302
    )
    assert Cliente.objects.filter(pk=duplicado.pk).exists()

    recuperada = registro_ventas.registrar_venta(vendedor_a, clave_venta, venta_datos)
    assert recuperada.repetida and recuperada.venta.cliente_id == duplicado.pk
    assert (
        recuperada.venta.sesion_caja_id == caja_a.pk
        and recuperada.cuenta_id == pendiente.pk
    )
    recuperado = pagar(
        vendedor_b, pendiente, 100, clave=clave_abono, sesion_id=caja_b.pk
    )
    assert recuperado.repetida and recuperado.registro.pk == parcial.pk
    client.force_login(vendedor_a)
    recuperada = client.post(
        reverse("crear_cliente_pos"),
        cuerpo_alta,
        content_type="application/json",
        headers=headers,
    )
    assert recuperada.status_code == 200 and recuperada.json()["id"] == duplicado.pk
    assert recuperada.json()["cliente_principal"]["id"] == principal.pk
    assert (
        client.get(
            reverse("fiados_buscar_clientes"), {"q": duplicado.identificador}
        ).json()["clientes"][0]["id"]
        == principal.pk
    )
    with pytest.raises(fiados.ErrorCaja, match="cliente activo"):
        fiar(vendedor_b, duplicado, 1)
    with pytest.raises(fiados.ErrorCaja, match="supera el límite"):
        fiar(vendedor_b, principal, 601)
    assert fiar(vendedor_b, principal, 1)[0].cliente_id == principal.pk
    assert (
        pagar(vendedor_b, pendiente, 10).registro.cuenta_por_cobrar.cliente_id
        == duplicado.pk
    )
    anulacion_ventas.anular_venta(admin_user, para_anular.pk, "Anulación posterior")
    cuenta_anulable.refresh_from_db()
    assert (
        cuenta_anulable.estado == "cancelado"
        and cuenta_anulable.cliente_id == duplicado.pk
    )


def test_rechazos_csrf_fichas_inconsistentes_y_ciclos(client, admin_user, vendedores):
    a, b, c, inactiva = Cliente.objects.bulk_create(
        [
            Cliente(nombre="Ficha A"),
            Cliente(nombre="Ficha B"),
            Cliente(nombre="Ficha C"),
            Cliente(nombre="Ficha inactiva", activo=False),
        ]
    )
    client.force_login(admin_user)
    ruta = reverse("comparar_clientes")
    assert client.get(url_comparar(a, a)).context["bloqueo"]
    assert client.get(url_comparar(a, inactiva)).context["bloqueo"]
    _, datos = datos_confirmacion(client, a, b)
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(admin_user)
    assert estricto.post(ruta, datos).status_code == 403
    client.force_login(vendedores[0])
    assert client.post(ruta, datos).status_code == 403
    client.force_login(admin_user)
    b.nombre = "Ficha modificada"
    b.save(update_fields=["nombre"])
    assert client.post(ruta, datos).status_code == 409
    _, datos = datos_confirmacion(client, a, b)
    deuda = CuentaPorCobrar.objects.create(
        cliente=b,
        monto_total=100,
        monto_pagado=10,
        fecha_emision=timezone.localdate(),
        estado="parcial",
    )
    assert client.post(ruta, datos).status_code == 409
    assert "conciliación" in client.get(url_comparar(a, b)).context["bloqueo"]
    assert not ConsolidacionCliente.objects.exists()
    deuda.delete()
    _, datos = datos_confirmacion(client, a, b)
    assert client.post(ruta, datos).status_code == 302
    for principal, duplicado in [(b, a), (c, b), (c, a)]:
        assert client.get(url_comparar(principal, duplicado)).context["bloqueo"]
    assert ConsolidacionCliente.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("consolidar_primero", [True, False])
def test_carrera_con_fiado(admin_user, caja_abierta, consolidar_primero):
    principal = Cliente.objects.create(nombre="Principal")
    duplicado = Cliente.objects.create(nombre="Duplicada")
    previo = revisar(principal, duplicado)
    sello = sellar_revision(principal, duplicado, previo, admin_user)

    def vincular():
        return consolidar(
            admin_user,
            principal.pk,
            duplicado.pk,
            sello=sello,
            motivo="Prueba concurrente",
            limite="0",
        )

    def vender():
        return fiar(admin_user, duplicado, 100, sesion_id=caja_abierta.pk)

    if consolidar_primero:
        ganadora, rechazo = competir(vincular, vender)
        assert ConsolidacionCliente.objects.get().pk == ganadora.pk
        assert rechazo == "cliente_no_elegible" and not Venta.objects.exists()
    else:
        ganadora, rechazo = competir(vender, vincular)
        assert Venta.objects.get().pk == ganadora[0].pk
        assert (
            rechazo == "revision_obsoleta" and not ConsolidacionCliente.objects.exists()
        )


@pytest.mark.django_db(transaction=True)
def test_abono_previo_y_doble_confirmacion_concurrente(admin_user, caja_abierta):
    principal = Cliente.objects.create(nombre="Principal")
    duplicado = Cliente.objects.create(nombre="Duplicada")
    _, cuenta = fiar(admin_user, duplicado, 500)
    sello = sellar_revision(
        principal, duplicado, revisar(principal, duplicado), admin_user
    )

    def vincular():
        return consolidar(
            admin_user,
            principal.pk,
            duplicado.pk,
            sello=sello,
            motivo="Prueba doble confirmación",
            limite="0",
        )

    abono, conflicto = competir(
        lambda: pagar(admin_user, cuenta, 100, sesion_id=caja_abierta.pk), vincular
    )
    assert (
        conflicto == "revision_obsoleta" and not ConsolidacionCliente.objects.exists()
    )
    assert PagoCliente.objects.get().pk == abono.registro.pk
    sello = sellar_revision(
        principal, duplicado, revisar(principal, duplicado), admin_user
    )
    primera, segunda = competir(vincular, vincular)
    assert ConsolidacionCliente.objects.get().pk == primera.pk == segunda.pk
    cuenta.refresh_from_db()
    assert cuenta.cliente_id == duplicado.pk and cuenta.saldo_pendiente == 400


@pytest.mark.django_db(transaction=True)
def test_migracion_busqueda_permiso_y_reversion(admin_user):
    version = [("inventario", "0027_cajas_independientes")]
    ejecutor = MigrationExecutor(connection)
    final = ejecutor.loader.graph.leaf_nodes()
    Group.objects.get_or_create(name="Vendedor")
    try:
        ejecutor.migrate(version)
        anterior = ejecutor.loader.project_state(version).apps.get_model(
            "inventario", "Cliente"
        )
        previo = anterior.objects.create(
            nombre="Pépa   de prueba", rut="12.345.678-5", telefono="+56911112222"
        )
        MigrationExecutor(connection).migrate(final)
        MigrationExecutor(connection).migrate(final)
        nuevo = Cliente.objects.get(pk=previo.pk)
        assert (nuevo.nombre_busqueda, nuevo.rut_busqueda, nuevo.telefono_busqueda) == (
            "pepa de prueba",
            "12345678-5",
            "911112222",
        )
        permiso = Permission.objects.get(codename="consolidar_clientes")
        assert (
            Group.objects.get(name="Administrador")
            .permissions.filter(pk=permiso.pk)
            .exists()
        )
        assert (
            not Group.objects.get(name="Vendedor")
            .permissions.filter(pk=permiso.pk)
            .exists()
        )
        duplicado = Cliente.objects.create(nombre="Ficha posterior")
        sello = sellar_revision(nuevo, duplicado, revisar(nuevo, duplicado), admin_user)
        consolidar(
            admin_user,
            nuevo.pk,
            duplicado.pk,
            sello=sello,
            motivo="Migración sintética",
            limite="0",
        )
        with pytest.raises(IrreversibleError, match="fichas consolidadas"):
            MigrationExecutor(connection).migrate(version)
        assert Cliente.objects.filter(pk=duplicado.pk, principal_id=nuevo.pk).exists()
    finally:
        MigrationExecutor(connection).migrate(final)
