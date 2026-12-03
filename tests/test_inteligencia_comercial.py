from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from inventario import caja, fiados
from inventario.historial_ventas import SANTIAGO, inicio_dia_chileno
from inventario.inteligencia_periodos import comparables, rango
from inventario.models import (
    AnulacionVenta,
    Categoria,
    Cliente,
    Devolucion,
    ItemVenta,
    MovimientoStock,
    Producto,
    SesionCaja,
    Venta,
)
from inventario.registro_ventas import ErrorRegistroVenta, registrar_venta

from .datos_estadisticas import venta_sintetica

pytestmark = pytest.mark.django_db
DIA = date(2026, 2, 16)
AHORA = inicio_dia_chileno(DIA) + timedelta(hours=15)


def catalogo():
    bebidas = Categoria.objects.create(nombre="Bebidas")
    otros = Categoria.objects.create(nombre="Otros")
    a = Producto.objects.create(
        nombre="=1+1", categoria=bebidas, precio=1000, precio_compra=400, stock=32
    )
    b = Producto.objects.create(
        nombre="Vaso", categoria=otros, precio=500, precio_compra=700, stock=16
    )
    c = Producto.objects.create(nombre="Bolsa", precio=300, precio_compra=0)
    d = Producto.objects.create(nombre="Sin movimiento", categoria=otros, precio=800)
    Producto.objects.create(nombre="Producto inactivo", precio=500, activo=False)
    return a, b, c, d


def solicitud(sesion, *pares, metodo="efectivo"):
    return {
        "modalidad": "detallada",
        "metodo_pago": metodo,
        "sesion_caja_id": sesion.pk,
        "items": [
            {"producto_id": p.pk, "precio_visto": int(p.precio), "cantidad": cantidad}
            for p, cantidad in pares
        ],
    }


def venta(usuario, datos, clave=None):
    return registrar_venta(usuario, str(clave or uuid4()), datos).venta


def indicadores(ctx, titulo):
    tabla = next(t for t in ctx["tablas_informe"] if t.titulo == titulo)
    return {fila[0]: fila[1] for fila in tabla.filas}


@pytest.fixture
def jornada_comercial(monkeypatch, client, admin_user):
    monkeypatch.setattr(timezone, "now", lambda: AHORA)
    from django.contrib.auth.models import User

    operador = User.objects.create_user("operador-prueba")
    operador.groups.add(Group.objects.get(name="Vendedor"))
    sesion = caja.abrir_caja(
        operador, str(uuid4()), {"efectivo_inicial": 5000}
    ).registro
    a, b, c, d = catalogo()
    persona = Cliente.objects.create(nombre="Cliente sintético confidencial")
    venta(operador, solicitud(sesion, (a, 2), (b, 1), metodo="tarjeta"))
    venta(operador, solicitud(sesion, (c, 1), (b, 1), metodo="transferencia"))
    fiada = venta(
        operador,
        {
            **solicitud(sesion, (a, 2), metodo="credito"),
            "cliente_id": persona.pk,
            "fecha_vencimiento": (DIA - timedelta(days=1)).isoformat(),
        },
    )
    fiados.registrar_abono(
        operador,
        fiada.cuenta_por_cobrar.get().pk,
        str(uuid4()),
        {"importe": 350, "metodo_pago": "efectivo", "sesion_caja_id": sesion.pk},
    )
    venta(
        operador,
        {
            "modalidad": "rapida",
            "metodo_pago": "efectivo",
            "monto": 1200,
            "monto_recibido": 5000,
            "sesion_caja_id": sesion.pk,
        },
    )
    # A las 14:59 ya existen todas las operaciones de la prueba.
    Venta.objects.update(fecha=AHORA - timedelta(minutes=1))
    antigua = venta_sintetica(
        "HIST-MIXTA", AHORA - timedelta(hours=1), total=440, metodo="mixto"
    )
    ItemVenta.objects.create(
        venta=antigua,
        producto=None,
        nombre_producto="Sueltos",
        cantidad=2,
        precio_unitario=220,
    )
    descuento = venta_sintetica("HIST-DTO", AHORA - timedelta(hours=1), total=700)
    Venta.objects.filter(pk=descuento.pk).update(subtotal=800, descuento=100)
    ItemVenta.objects.create(
        venta=descuento,
        producto=a,
        nombre_producto=a.nombre,
        precio_unitario=800,
    )
    devuelta = venta_sintetica("HIST-DEV", AHORA - timedelta(hours=1), total=500)
    ItemVenta.objects.create(
        venta=devuelta,
        producto=b,
        nombre_producto=b.nombre,
        precio_unitario=500,
        costo_unitario_historico=700,
    )
    Devolucion.objects.create(
        venta=devuelta,
        estado="procesada",
        tipo_devolucion="parcial",
        motivo="Prueba",
        monto_devolver=200,
        metodo_reembolso="efectivo",
        fecha_procesamiento=AHORA - timedelta(minutes=30),
    )
    previa = venta_sintetica(
        "HIST-ANUL-AYER", AHORA - timedelta(days=1), total=170, cancelada=True
    )
    venta_sintetica(
        "HIST-ANUL-HOY", AHORA - timedelta(hours=1), total=130, cancelada=True
    )
    evento = AnulacionVenta.objects.create(
        venta=previa, usuario=admin_user, motivo="Prueba"
    )
    AnulacionVenta.objects.filter(pk=evento.pk).update(
        fecha=AHORA - timedelta(minutes=35)
    )
    for diferencia, clase in (
        (0, "cuadrada"),
        (-75, "faltante"),
        (90, "sobrante"),
        (5, "dato inválido"),
    ):
        SesionCaja.objects.create(
            propietario=operador,
            abierta_por=operador,
            clave_apertura=uuid4(),
            efectivo_inicial=5000,
            cerrada_en=AHORA - timedelta(minutes=20),
            cerrada_por=admin_user,
            clave_cierre=uuid4(),
            efectivo_contado=5000 + diferencia,
            resumen_cierre={"clasificacion": clase, "diferencia": diferencia},
        )
    client.force_login(admin_user)
    return a, b, c, d, operador, sesion


def test_panel_concilia_totales_cobros_y_atribucion(
    client, admin_user, jornada_comercial
):
    a, b, c, d, operador, _ = jornada_comercial
    respuesta = client.get(reverse("estadisticas"), {"periodo": "hoy", "comparar": "1"})
    assert respuesta.status_code == 200
    ctx = respuesta.context
    comercial = indicadores(ctx, "Rendimiento comercial")
    assert comercial == {
        "Ventas vigentes": 8140,
        "Cantidad de ventas": 7,
        "Ticket promedio": 1163,
        "Ventas fiadas": 2000,
        "Cobros directos": 5700,
        "Ventas con medios históricos sin cobro atribuible": 440,
        "Abonos recibidos": 350,
        "Cantidad de abonos": 1,
        "Abonos que requieren revisión": 0,
        "Cobros comerciales": 6050,
    }
    assert sum(v.total for _, v in ctx["resultados"]["serie_visible"]) == 8140
    assert ctx["resultados"]["serie_visible"][-1][0] == "14:00"
    rentabilidad = indicadores(ctx, "Rentabilidad y cobertura")
    assert rentabilidad["Importe analizable"] == 4500
    assert rentabilidad["Costo histórico del segmento analizable"] == 2300
    assert rentabilidad["Utilidad bruta parcial estimada"] == 2200
    assert rentabilidad["Margen comercial del segmento analizable"] == Decimal("48.9")
    assert rentabilidad["Cobertura de importes"] == Decimal("55.3")
    assert ctx["productos"]["cantidad_sin_detalle"] == 1
    assert ctx["productos"]["sin_detalle"] == [(d.pk, d.nombre)]
    assert ctx["productos"]["sin_producto"][2:4] == (2, 440)
    assert ctx["productos"]["atribuido_total"] == 5740
    assert ctx["productos"]["utilidad"][1][-2:] == (1000, 1400)
    assert ctx["devoluciones"] == {"cantidad": 1, "total": 200}
    assert ctx["eventos"] == {"cantidad": 1, "total": 170, "sin_fecha": 1}
    assert ctx["deuda"]["saldo"] == ctx["deuda"]["vencido"] == 1650
    assert ctx["abonos_metodos"] == [("Efectivo", 350, 1)]
    assert ctx["variacion"] is None
    assert b"Sin base de comparaci" in respuesta.content
    cierres = ctx["cierres"]
    assert [
        cierres[k]
        for k in (
            "cierres",
            "cuadrados",
            "faltantes",
            "sobrantes",
            "sin_dato",
            "falta",
            "sobra",
            "neta",
        )
    ] == [4, 1, 1, 1, 1, 75, 90, 15]
    assert (operador.username, admin_user.username) in {
        (f[1], f[2]) for f in cierres["recientes"]
    }
    filtros = {
        "periodo": "hoy",
        "categoria": a.categoria_id,
        "vendedor": operador.pk,
        "estado": "vigente",
        "modalidad": "detallada",
    }
    filtrada = client.get(reverse("estadisticas"), filtros).context
    assert filtrada["resultados"]["vigentes"].total == 5300
    assert filtrada["productos"]["atribuido_categoria"] == 4000
    assert filtrada["productos"]["atribuido_total"] == 5300
    assert filtrada["deuda"] == ctx["deuda"]
    assert filtrada["abonos"] == ctx["abonos"]
    assert filtrada["cierres"] == ctx["cierres"]


def test_captura_inmutable_y_reintento_del_nucleo(jornada_comercial):
    a, b, c, _, operador, sesion = jornada_comercial
    datos = solicitud(sesion, (a, 2), (c, 1))
    clave = uuid4()
    original = venta(operador, datos, clave)
    a.categoria.nombre = "Renombrada"
    a.categoria.save(update_fields=["nombre"])
    Producto.objects.filter(pk=a.pk).update(
        precio_compra=999,
        precio=1999,
        nombre="Nuevo",
        categoria=b.categoria,
        activo=False,
    )
    repetida = registrar_venta(operador, str(clave), datos)
    assert repetida.repetida and repetida.venta == original
    lineas = {i.producto_id: i for i in repetida.items}
    assert lineas[a.pk].costo_unitario_historico == 400
    assert lineas[a.pk].categoria_historica_nombre == "Bebidas"
    assert lineas[a.pk].categoria_historica_id == a.categoria_id
    assert lineas[c.pk].costo_unitario_historico is None
    assert lineas[c.pk].categoria_historica_nombre == ""
    datos["items"][0]["costo_unitario_historico"] = 1
    with pytest.raises(ErrorRegistroVenta, match="Cada ítem"):
        venta(operador, datos)
    with pytest.raises(IntegrityError), transaction.atomic():
        original.items.update(costo_unitario_historico=-1)
    assert not MovimientoStock.objects.exists()
    a.refresh_from_db()
    assert a.stock == 32


def test_informe_y_permisos(client, admin_user, jornada_comercial):
    a, _, _, _, operador, _ = jornada_comercial
    xlsx = reverse("estadisticas_exportar", args=["xlsx"])
    pdf = reverse("estadisticas_exportar", args=["pdf"])
    filtros = {"periodo": "hoy"}
    excel = client.get(xlsx, filtros)
    assert excel.status_code == 200
    assert "no-store" in excel.headers["Cache-Control"]
    libro = load_workbook(BytesIO(excel.content))
    celdas = [c for h in libro for fila in h for c in fila]
    assert any(c.value == 8140 and c.data_type == "n" for c in celdas)
    assert any(str(c.value).startswith("=1+1") and c.data_type == "s" for c in celdas)
    assert not any(
        c.data_type == "f" or c.value == "Cliente sintético confidencial"
        for c in celdas
    )
    documento = client.get(pdf, filtros)
    assert documento.content.startswith(b"%PDF")
    assert b"/MediaBox [ 0 0 595.2756 841.8898 ]" in documento.content
    client.force_login(operador)
    assert all(
        client.get(url, filtros).status_code == 403
        for url in (reverse("estadisticas"), xlsx, pdf)
    )
    assert (
        b"Precio de Compra"
        not in client.get(reverse("detalle_producto", args=[a.pk])).content
    )
    catalogo_api = client.get(f"/api/v1/productos/{a.pk}/").json()
    assert "precio_compra" not in catalogo_api and "margen_ganancia" not in catalogo_api
    assert client.get("/api/v1/ventas/").status_code == 200
    assert b"costo_unitario_historico" not in client.get("/api/v1/ventas/").content
    grupo = Group.objects.get(name="Administrador")
    grupo.permissions.add(
        *Permission.objects.filter(
            content_type__app_label="inventario",
            codename__in=["consultar_estadisticas", "view_venta"],
        )
    )
    grupo.permissions.remove(
        *Permission.objects.filter(
            codename__in=["consultar_cuentas_por_cobrar", "supervisar_cajas"]
        )
    )
    if admin_user.is_superuser:
        admin_user.groups.add(grupo)
        admin_user.is_superuser = False
        admin_user.save(update_fields=["is_superuser"])
    client.force_login(admin_user)
    restringido = client.get(reverse("estadisticas"), filtros)
    assert restringido.status_code == 200
    assert all(not restringido.context.get(k) for k in ("deuda", "abonos", "cierres"))
    restringido = load_workbook(BytesIO(client.get(xlsx, filtros).content))
    assert not any(
        "Cuentas" in h or "Anulaciones y caja" in h or "Abonos" in h
        for h in restringido.sheetnames
    )


def test_comparables_horas_bisiesto_y_mes_corto():
    desde = date(2024, 3, 31)
    hora = inicio_dia_chileno(desde) + timedelta(hours=14)
    actual, previo = comparables("mes", rango(desde.replace(day=1), desde, hora), hora)
    assert (
        actual.corte.astimezone(SANTIAGO).day
        == previo.corte.astimezone(SANTIAGO).day
        == 29
    )
    assert (
        actual.corte.astimezone(SANTIAGO).hour
        == previo.corte.astimezone(SANTIAGO).hour
        == 14
    )
    bisiesto = date(2024, 2, 29)
    hora = inicio_dia_chileno(bisiesto) + timedelta(hours=9)
    actual, previo = comparables(
        "anio", rango(date(2024, 1, 1), date(2024, 12, 31), hora), hora
    )
    assert actual.corte.astimezone(SANTIAGO).date() == bisiesto
    assert previo.corte.astimezone(SANTIAGO).date() == date(2023, 3, 1)
    dia = date(2026, 4, 4)
    repetida = datetime(2026, 4, 5, 3, 30, tzinfo=UTC)
    actual, previo = comparables("hoy", rango(dia, dia, repetida), repetida)
    assert actual.corte.astimezone(SANTIAGO).fold == 1
    assert previo.corte.astimezone(SANTIAGO).hour == 23


@pytest.mark.django_db(transaction=True)
def test_migracion_historica_preserva_importes_y_desconocidos(producto):
    previa = [("inventario", "0036_mesa_ayuda")]
    mig = MigrationExecutor(connection)
    actual = mig.loader.graph.leaf_nodes()
    apps = mig.loader.project_state(previa).apps
    antes_venta = apps.get_model("inventario", "Venta")
    antes_linea = apps.get_model("inventario", "ItemVenta")
    try:
        mig.migrate(previa)
        original = antes_venta.objects.create(
            numero_venta="ANTES", total=455, subtotal=500, descuento=45
        )
        linea = antes_linea.objects.create(
            venta=original,
            producto_id=producto.pk,
            nombre_producto="Antes",
            cantidad=2,
            precio_unitario=250,
            subtotal=500,
        )
        venta_antes = antes_venta.objects.values().get(pk=original.pk)
        linea_antes = antes_linea.objects.values().get(pk=linea.pk)
        MigrationExecutor(connection).migrate(actual)
        assert Venta.objects.values().get(pk=original.pk) == venta_antes
        assert ItemVenta.objects.values().get(pk=linea.pk) == {
            **linea_antes,
            "costo_unitario_historico": None,
            "categoria_historica_id": None,
            "categoria_historica_nombre": None,
        }
    finally:
        MigrationExecutor(connection).migrate(actual)
