from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.db import connection, connections
from django.db.migrations.exceptions import IrreversibleError
from django.db.migrations.executor import MigrationExecutor
from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from django.utils import timezone

from inventario import caja, fiados, limpieza_financiera as limpieza
from inventario.anulacion_ventas import anular_venta
from inventario.models import (
    AnulacionVenta,
    Cliente,
    Cotizacion,
    CuentaPorCobrar,
    EliminacionFinanciera,
    EnvioCierreCaja,
    ItemVenta,
    MovimientoCaja,
    OperacionFinancieraRetirada,
    PagoCliente,
    PreferenciasOperativas,
    Producto,
    RegistroVenta,
    SesionCaja,
    Venta,
)
from inventario.registro_ventas import registrar_venta

pytestmark = pytest.mark.django_db


@pytest.fixture
def jornada(settings, client):
    settings.LIMPIEZA_DATOS_PRUEBA_HABILITADA = True
    call_command("crear_grupos_permisos", verbosity=0)
    admin = User.objects.create_user("gestora")
    admin.groups.add(Group.objects.get(name="Administrador"))
    operadores = []
    for nombre in ("caja-a", "caja-b"):
        usuario = User.objects.create_user(nombre)
        usuario.groups.add(Group.objects.get(name="Vendedor"))
        operadores.append(usuario)
    client.force_login(admin)
    return admin, *operadores


def abrir(usuario):
    clave = str(uuid4())
    sesion = caja.abrir_caja(usuario, clave, {"efectivo_inicial": 10_000}).registro
    return sesion, clave


def cerrar(usuario, sesion):
    sesion.refresh_from_db()
    clave = str(uuid4())
    cuerpo = {
        "efectivo_contado": caja.resumir_caja(sesion)["efectivo_esperado"],
        "huella": str(sesion.version_resumen),
        "observaciones": "",
    }
    caja.cerrar_caja(usuario, sesion.pk, clave, cuerpo)
    sesion.refresh_from_db()
    return clave, cuerpo


def vender(usuario, sesion, total=1200, *, producto=None, cliente=None):
    cuerpo = {
        "modalidad": "rapida",
        "metodo_pago": "efectivo",
        "monto": total,
        "sesion_caja_id": sesion.pk,
    }
    if producto:
        cuerpo.pop("monto")
        cuerpo.update(
            modalidad="detallada",
            items=[
                {
                    "producto_id": producto.pk,
                    "cantidad": 2,
                    "precio_visto": int(producto.precio),
                }
            ],
        )
    if cliente:
        cuerpo.update(metodo_pago="credito", cliente_id=cliente.pk)
    clave = str(uuid4())
    venta = registrar_venta(usuario, clave, cuerpo).venta
    return venta, clave, cuerpo


def abonar(usuario, sesion, cuenta, importe):
    clave = str(uuid4())
    cuerpo = {
        "importe": importe,
        "metodo_pago": "efectivo",
        "sesion_caja_id": sesion.pk,
    }
    fiados.registrar_abono(usuario, cuenta.pk, clave, cuerpo)
    return clave, cuerpo


def preparar(admin, tipo, *ids):
    return limpieza.preparar(
        admin, tipo, list(ids), limpieza.firmar_pagina(admin, tipo, list(ids))
    )


def confirmar(admin, tipo, sello):
    return limpieza.confirmar(
        admin, tipo, sello, "Pruebas de verificación", "1", "ELIMINAR"
    )


def error(codigo):
    return pytest.raises(caja.ErrorCaja, match=codigo)


def assert_retirada(funcion, *args):
    with pytest.raises(caja.ErrorCaja) as captura:
        funcion(*args)
    assert captura.value.estado == 410
    assert captura.value.datos["error"] == "operacion_retirada"


def post_previa(client, admin, tipo, ids, *, pagina=None, consulta=""):
    return client.post(
        reverse("limpieza_previa", args=[tipo]) + consulta,
        {
            "ids": ids,
            "pagina": limpieza.firmar_pagina(
                admin, tipo, pagina if pagina is not None else ids
            ),
        },
    )


def confirmacion(sello):
    return {
        "sello": sello,
        "motivo": "Solo pruebas",
        "datos_prueba": "1",
        "confirmacion": "ELIMINAR",
    }


def test_flag_predeterminado(settings):
    assert settings.LIMPIEZA_DATOS_PRUEBA_HABILITADA is False


def test_individual_y_multiple_actualizan_lecturas_y_claves(client, jornada):
    admin, ana, bruno = jornada
    sesion, _ = abrir(ana)
    otra, _ = abrir(bruno)
    producto = Producto.objects.create(
        nombre="Producto sintético", precio=650, stock=23
    )
    persona = Cliente.objects.create(nombre="Cliente sintético")
    PreferenciasOperativas.objects.create(usuario=ana, loader_habilitado=True)
    primera, clave, cuerpo = vender(ana, sesion)
    segunda, clave_det, cuerpo_det = vender(ana, sesion, producto=producto)
    fiada, _, _ = vender(ana, sesion, 1500, cliente=persona)
    cuenta = CuentaPorCobrar.objects.get(venta=fiada)
    vigente, clave_vigente, cuerpo_vigente = vender(ana, sesion, 400)
    ajena, _, _ = vender(bruno, otra, 850)
    for venta in (primera, segunda, fiada):
        anular_venta(admin, venta.pk, "Prueba")
    sesion.refresh_from_db()
    huella = sesion.version_resumen

    assert client.get(reverse("detalle_venta", args=[primera.pk])).context[
        "sello_limpieza"
    ]
    consulta = "?periodo=hoy&estado=anulada"
    previa = post_previa(client, admin, "ventas", [primera.pk], consulta=consulta)
    assert previa.status_code == 200
    assert previa.context["plan"].importe == 1200
    sello = previa.context["sello"]
    ruta = reverse("limpieza_confirmar", args=["ventas"]) + consulta
    eliminada = client.post(ruta, confirmacion(sello))
    assert eliminada.status_code == 302 and eliminada.url.endswith(consulta)
    assert client.get(eliminada.url).context["regreso"].endswith(consulta)
    assert client.post(ruta, confirmacion(sello)).url == eliminada.url
    assert EliminacionFinanciera.objects.count() == 1
    assert_retirada(registrar_venta, ana, clave, cuerpo)
    assert not Venta.objects.filter(pk=primera.pk).exists()

    plan, sello, solicitud = preparar(admin, "ventas", segunda.pk, fiada.pk)
    assert plan.permitido and plan.importe == 2800
    recibo = confirmar(admin, "ventas", sello)
    assert (
        recibo.pk,
        recibo.usuario_id,
        recibo.cantidad,
        recibo.importe_original,
        recibo.resultado,
    ) == (
        solicitud,
        admin.pk,
        2,
        2800,
        "eliminada",
    )
    assert recibo.referencias["cuentas"] == [cuenta.pk]
    comprobante = client.get(reverse("limpieza_recibo", args=[recibo.pk]))
    assert comprobante.status_code == 200 and b"Items" in comprobante.content
    assert_retirada(registrar_venta, ana, clave_det, cuerpo_det)
    assert registrar_venta(ana, clave_vigente, cuerpo_vigente).repetida
    assert set(Venta.objects.values_list("pk", flat=True)) == {vigente.pk, ajena.pk}
    assert not ItemVenta.objects.exists() and not AnulacionVenta.objects.exists()
    assert not CuentaPorCobrar.objects.exists()
    assert RegistroVenta.objects.count() == 2
    assert OperacionFinancieraRetirada.objects.count() == 3
    sesion.refresh_from_db()
    assert caja.resumir_caja(sesion)["efectivo_esperado"] == 10_400
    assert sesion.version_resumen != huella
    producto.refresh_from_db()
    assert producto.stock == 23
    assert Cliente.objects.filter(pk=persona.pk).exists()
    assert PreferenciasOperativas.objects.get(usuario=ana).loader_habilitado

    inicio = client.get("/").context
    assert inicio["ventas"]["vigentes"].total == 1250
    assert inicio["deuda"]["saldo"] == 0
    assert {v.pk for v in inicio["ventas"]["recientes"]} == {vigente.pk, ajena.pk}
    stats = client.get(reverse("estadisticas"), {"periodo": "hoy"}).context[
        "resultados"
    ]
    assert stats["anuladas"].cantidad == 0 and stats["vigentes"].total == 1250
    stats = client.get(
        reverse("estadisticas"), {"periodo": "hoy", "vendedor": ana.pk}
    ).context["resultados"]
    assert stats["anuladas"].cantidad == 0 and stats["vigentes"].total == 400
    client.force_login(ana)
    assert list(client.get(reverse("listar_ventas")).context["ventas"]) == [vigente]


def test_bloqueos_de_ventas_preservan_el_lote(client, jornada):
    admin, ana, _ = jornada
    sesion, _ = abrir(ana)
    anulada, _, _ = vender(ana, sesion)
    vigente, _, _ = vender(ana, sesion)
    anular_venta(admin, anulada.pk, "Prueba")
    plan, sello, _ = preparar(admin, "ventas", vigente.pk, anulada.pk)
    assert not sello and "Anula la venta" in plan.problemas_ventas[vigente.pk][0]
    plan, sello, _ = preparar(admin, "ventas", anulada.pk)
    assert plan.permitido
    Cotizacion.objects.create(
        convertida_en_venta=anulada,
        numero_cotizacion="COT-PRUEBA",
        fecha_vencimiento=timezone.localdate(),
    )
    with error("cambiaron"):
        confirmar(admin, "ventas", sello)
    assert Venta.objects.count() == 2 and not EliminacionFinanciera.objects.exists()
    plan, sello, _ = preparar(admin, "ventas", anulada.pk)
    assert not sello and any(
        "cotización" in s for s in plan.problemas_ventas[anulada.pk]
    )
    cerrar(ana, sesion)
    plan, sello, _ = preparar(admin, "ventas", anulada.pk)
    assert not sello and any("cerrada" in s for s in plan.problemas_ventas[anulada.pk])


def test_historico_sin_sesion_requiere_evidencia_y_stock_intacto(jornada):
    admin, ana, _ = jornada
    venta = Venta.objects.create(
        usuario=ana, total=800, subtotal=800, monto_recibido=800, cancelada=True
    )
    plan, sello, _ = preparar(admin, "ventas", venta.pk)
    assert not plan.permitido and sello is None
    AnulacionVenta.objects.create(venta=venta, usuario=admin, motivo="Prueba")
    item = ItemVenta.objects.create(
        venta=venta, cantidad=1, precio_unitario=800, stock_anterior=2, stock_despues=1
    )
    plan, sello, _ = preparar(admin, "ventas", venta.pk)
    assert not sello and any("stock" in s for s in plan.problemas_ventas[venta.pk])
    item.stock_despues = item.stock_anterior
    item.save()
    plan, sello, _ = preparar(admin, "ventas", venta.pk)
    assert plan.permitido and confirmar(admin, "ventas", sello).importe_original == 800


def test_abono_inconsistente_de_otra_caja_bloquea_eliminacion_individual(jornada):
    admin, ana, bruno = jornada
    a, _ = abrir(ana)
    b, _ = abrir(bruno)
    persona = Cliente.objects.create(nombre="Prueba")
    fiada, _, _ = vender(ana, a, cliente=persona)
    cuenta = CuentaPorCobrar.objects.get(venta=fiada)
    abonar(bruno, b, cuenta, 200)
    CuentaPorCobrar.objects.filter(pk=cuenta.pk).update(monto_pagado=250)
    anulada, _, _ = vender(bruno, b)
    anular_venta(admin, anulada.pk, "Prueba")
    plan, sello, _ = preparar(admin, "ventas", anulada.pk)
    assert not sello
    assert any(
        "pendientes de conciliación" in p for p in plan.problemas_ventas[anulada.pk]
    )


def test_cajas_cruzadas_y_recuperacion_de_todas_las_operaciones(client, jornada):
    admin, ana, bruno = jornada
    a, apertura_a = abrir(ana)
    b, _ = abrir(bruno)
    persona = Cliente.objects.create(nombre="Prueba", limite_credito=9000)
    v1, clave_venta, cuerpo_venta = vender(ana, a, 1200, cliente=persona)
    v2, _, _ = vender(ana, a, 1800, cliente=persona)
    c1 = CuentaPorCobrar.objects.get(venta=v1)
    c2 = CuentaPorCobrar.objects.get(venta=v2)
    clave_abono, cuerpo_abono = abonar(bruno, b, c1, 300)
    abonar(bruno, b, c2, 1800)
    movimiento = {"tipo": "retiro", "importe": 200, "motivo": "Prueba"}
    clave_movimiento = str(uuid4())
    caja.registrar_movimiento(bruno, b.pk, clave_movimiento, movimiento)
    cierre_a, cuerpo_cierre = cerrar(ana, a)
    cerrar(bruno, b)
    SesionCaja.objects.filter(pk=b.pk).update(propietario=None)
    otras, _ = abrir(ana)
    restante, _, _ = vender(ana, otras, 4000, cliente=persona)
    saldo = CuentaPorCobrar.objects.get(venta=restante)
    abonar(ana, otras, saldo, 1500)
    cerrar(ana, otras)
    otras.refresh_from_db()
    instantanea = otras.resumen_cierre

    for inicial, necesaria in ((a, b), (b, a)):
        previa = post_previa(client, admin, "cajas", [inicial.pk])
        assert previa.status_code == 409
        assert previa.context["plan"].cajas_requeridas == {necesaria.pk}
        assert b"Revisar las cajas vinculadas" in previa.content
        assert SesionCaja.objects.count() == 3
    permitido = EnvioCierreCaja.objects.create(
        sesion=a,
        destinatario="prueba@example.invalid",
        comercio="Prueba",
        responsable_apertura="a",
        responsable_cierre="a",
        limite_intentos=3,
    )
    plan, sello, solicitud = preparar(admin, "cajas", a.pk, b.pk)
    assert plan.permitido and plan.importe == 3000
    recibo = confirmar(admin, "cajas", sello)
    assert recibo.pk == solicitud and recibo.referencias["envios"] == [
        str(permitido.pk)
    ]
    assert recibo.referencias["cajas"] == [a.pk, b.pk]
    assert len(recibo.referencias["abonos"]) == 2
    assert not MovimientoCaja.objects.exists()
    assert not EnvioCierreCaja.objects.exists()
    assert list(SesionCaja.objects.values_list("pk", flat=True)) == [otras.pk]
    otras.refresh_from_db()
    assert otras.resumen_cierre == instantanea
    saldo.refresh_from_db()
    assert saldo.saldo_pendiente == 2500 and PagoCliente.objects.count() == 1
    assert Cliente.objects.filter(pk=persona.pk).exists()
    assert_retirada(caja.abrir_caja, ana, apertura_a, {"efectivo_inicial": 10_000})
    assert_retirada(caja.cerrar_caja, ana, a.pk, cierre_a, cuerpo_cierre)
    assert_retirada(
        caja.registrar_movimiento, bruno, b.pk, clave_movimiento, movimiento
    )
    assert_retirada(registrar_venta, ana, clave_venta, cuerpo_venta)
    assert_retirada(fiados.registrar_abono, bruno, c1.pk, clave_abono, cuerpo_abono)
    assert client.get(reverse("inicio")).context["deuda"]["saldo"] == 2500
    assert (
        b"#" + str(otras.pk).encode() in client.get(reverse("caja_historial")).content
    )
    assert client.get(reverse("caja_historial_detalle", args=[a.pk])).status_code == 404


@pytest.mark.parametrize("estado", ["procesando", "incierto", "enviado", "recuperable"])
def test_correos_con_actividad_bloquean_y_cambio_despues_de_previa(jornada, estado):
    admin, ana, _ = jornada
    sesion, _ = abrir(ana)
    cerrar(ana, sesion)
    envio = EnvioCierreCaja.objects.create(
        sesion=sesion,
        destinatario="prueba@example.invalid",
        comercio="Prueba",
        responsable_apertura="a",
        responsable_cierre="a",
        limite_intentos=3,
    )
    assert preparar(admin, "cajas", sesion.pk)[0].permitido
    _, sello, _ = preparar(admin, "cajas", sesion.pk)
    envio.estado = estado
    envio.intentos = 1
    envio.reserva = uuid4()
    if estado == "procesando":
        envio.reserva_hasta = timezone.now()
    if estado == "enviado":
        envio.confirmado_en = timezone.now()
    envio.save()
    with error("cambiaron"):
        confirmar(admin, "cajas", sello)
    plan, sello, _ = preparar(admin, "cajas", sesion.pk)
    assert not sello and "Correo de cierre" in plan.problemas_cajas[sesion.pk][0]
    assert EnvioCierreCaja.objects.count() == 1


def test_caja_abierta_e_instantanea_inconsistente(jornada):
    admin, ana, _ = jornada
    sesion, _ = abrir(ana)
    plan, sello, _ = preparar(admin, "cajas", sesion.pk)
    assert not sello and "cierra" in plan.problemas_cajas[sesion.pk][0]
    cerrar(ana, sesion)
    sesion.resumen_cierre["abonos"] = None
    sesion.save(update_fields=["resumen_cierre"])
    plan, sello, _ = preparar(admin, "cajas", sesion.pk)
    assert not sello and "instantánea" in plan.problemas_cajas[sesion.pk][0]


def test_permisos_csrf_y_seleccion_firmada(client, jornada, settings):
    admin, ana, _ = jornada
    sesion, _ = abrir(ana)
    venta, _, _ = vender(ana, sesion)
    anular_venta(admin, venta.pk, "Prueba")
    ruta = reverse("limpieza_previa", args=["ventas"])
    assert client.get(ruta).status_code == 405
    assert client.get(reverse("limpieza_confirmar", args=["ventas"])).status_code == 405
    assert Client().post(ruta).status_code == 302
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(admin)
    assert csrf.post(ruta).status_code == 403
    settings.LIMPIEZA_DATOS_PRUEBA_HABILITADA = False
    assert post_previa(client, admin, "ventas", [venta.pk]).status_code == 403
    assert (
        b"Eliminar definitivamente"
        not in client.get(reverse("detalle_venta", args=[venta.pk])).content
    )
    assert b"deshabilitada" in client.get(reverse("mantenimiento_financiero")).content
    settings.LIMPIEZA_DATOS_PRUEBA_HABILITADA = True

    permiso = Permission.objects.get(codename="eliminar_ventas_definitivamente")
    grupo = Group.objects.get(name="Administrador")
    grupo.permissions.remove(permiso)
    assert post_previa(client, admin, "ventas", [venta.pk]).status_code == 403
    grupo.permissions.add(permiso)
    sin_permisos = User.objects.create_user("sin-acceso")
    for usuario in (ana, sin_permisos):
        usuario.user_permissions.add(permiso)
        client.force_login(usuario)
        assert post_previa(client, usuario, "ventas", [venta.pk]).status_code == 403
        assert client.get(reverse("mantenimiento_financiero")).status_code == 403

    client.force_login(admin)
    for ids, visibles in (
        ([venta.pk, 999_999], [venta.pk]),
        ([venta.pk, venta.pk], [venta.pk]),
        (["-1"], []),
        ([], [venta.pk]),
        (list(range(1, 52)), list(range(1, 52))),
    ):
        assert (
            post_previa(client, admin, "ventas", ids, pagina=visibles).status_code
            == 400
        )
    assert Venta.objects.filter(pk=venta.pk).exists()


def test_confirmacion_alterada_vencida_y_rollback(client, jornada, monkeypatch):
    admin, ana, _ = jornada
    sesion, _ = abrir(ana)
    venta, _, _ = vender(ana, sesion)
    anular_venta(admin, venta.pk, "Prueba")
    _, sello, solicitud = preparar(admin, "ventas", venta.pk)
    ruta = reverse("limpieza_confirmar", args=["ventas"])
    for cambios in (
        {"sello": sello + "x"},
        {"datos_prueba": ""},
        {"confirmacion": "eliminar"},
        {"motivo": " "},
    ):
        assert client.post(ruta, confirmacion(sello) | cambios).status_code == 400
    assert client.get(reverse("limpieza_recibo", args=[solicitud])).status_code == 404

    with monkeypatch.context() as ajustes:
        ajustes.setattr(limpieza, "VIGENCIA", -1)
        assert client.post(ruta, confirmacion(sello)).status_code == 409
    with monkeypatch.context() as ajustes:

        def fallo(*args, **kwargs):
            raise caja.ErrorCaja("fallo", "Error sintético", estado=503)

        ajustes.setattr(limpieza, "invalidar_resumen", fallo)
        assert client.post(ruta, confirmacion(sello)).status_code == 503

    assert Venta.objects.filter(pk=venta.pk).exists()
    assert RegistroVenta.objects.filter(venta=venta).exists()
    assert AnulacionVenta.objects.filter(venta=venta).exists()
    assert not OperacionFinancieraRetirada.objects.exists()
    assert not EliminacionFinanciera.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "operacion", ["cierre", "abono", "segunda_eliminacion", "misma_solicitud"]
)
def test_orden_del_bloqueo_en_postgresql(jornada, operacion):
    if connection.vendor != "postgresql":
        pytest.skip("Requiere PostgreSQL y el bloqueo financiero entre conexiones.")
    admin, ana, bruno = jornada
    otra_gestora = User.objects.create_user("segunda-gestora", is_superuser=True)
    sesion, _ = abrir(ana)
    cliente = Cliente.objects.create(nombre="Prueba concurrente")
    venta, _, _ = vender(ana, sesion, cliente=cliente if operacion == "abono" else None)
    tipo = "cajas" if operacion == "abono" else "ventas"
    if tipo == "cajas":
        cerrar(ana, sesion)
        b, _ = abrir(bruno)
        cuenta = CuentaPorCobrar.objects.get(venta=venta)
        pk = sesion.pk
    else:
        anular_venta(admin, venta.pk, "Prueba")
        pk = venta.pk
    actor = otra_gestora if operacion == "segunda_eliminacion" else admin
    _, sello, solicitud = preparar(actor, tipo, pk)
    _, sello_ganador, _ = (
        preparar(admin, tipo, pk) if actor != admin else (None, sello, solicitud)
    )
    llega_al_bloqueo = Event()

    def vigilar(execute, sql, params, many, context):
        if 'FROM "inventario_bloqueocaja"' in sql and "FOR UPDATE" in sql:
            llega_al_bloqueo.set()
        return execute(sql, params, many, context)

    def pendiente():
        try:
            with connection.execute_wrapper(vigilar):
                try:
                    return confirmar(actor, tipo, sello).pk
                except caja.ErrorCaja as incidente:
                    return incidente.datos["error"]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with caja.transaccion_caja():
            futuro = pool.submit(pendiente)
            assert llega_al_bloqueo.wait(10) and not futuro.done()
            if operacion == "cierre":
                cerrar(ana, sesion)
            elif operacion == "abono":
                abonar(bruno, b, cuenta, 200)
            else:
                confirmar(admin, tipo, sello_ganador)
        assert futuro.result(timeout=10) == (
            solicitud if operacion == "misma_solicitud" else "previa_cambiada"
        )
    assert EliminacionFinanciera.objects.count() == int(
        operacion in {"segunda_eliminacion", "misma_solicitud"}
    )


@pytest.mark.django_db(transaction=True)
def test_migracion_rechaza_perder_auditoria_o_claves(jornada):
    admin, ana, _ = jornada
    sesion, _ = abrir(ana)
    venta, _, _ = vender(ana, sesion)
    anular_venta(admin, venta.pk, "Prueba")
    anterior = [("inventario", "0029_consultar_estadisticas")]
    executor = MigrationExecutor(connection)
    inicial = executor.loader.graph.leaf_nodes()
    executor.migrate(anterior)
    MigrationExecutor(connection).migrate(inicial)
    assert Venta.objects.filter(pk=venta.pk).exists()
    _, sello, _ = preparar(admin, "ventas", venta.pk)
    comprobar = confirmar(admin, "ventas", sello)
    try:
        with pytest.raises(IrreversibleError):
            MigrationExecutor(connection).migrate(anterior)
    finally:
        # PostgreSQL confirma por separado las reversiones previas al error.
        MigrationExecutor(connection).migrate(inicial)
    assert EliminacionFinanciera.objects.filter(pk=comprobar.pk).exists()
    assert OperacionFinancieraRetirada.objects.count() == 1
