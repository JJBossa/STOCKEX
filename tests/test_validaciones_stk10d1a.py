from datetime import date, datetime, timezone as utc
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone

from inventario.models import (
    Cotizacion,
    Factura,
    ItemFactura,
    MovimientoStock,
    ReporteProgramado,
)

pytestmark = pytest.mark.django_db


def test_cotizacion_revalida_medianoche_en_santiago_y_recupera_intento(
    client, admin_user, producto, monkeypatch
):
    ahora = datetime(2031, 1, 10, 2, 59, 50, tzinfo=utc.utc)
    monkeypatch.setattr(timezone, "now", lambda: ahora)
    client.force_login(admin_user)
    url = reverse("crear_cotizacion")

    def enviar(clave):
        return client.post(
            url,
            {
                "cliente_nombre": "Cliente sintético",
                "fecha_vencimiento": "2031-01-09",
                "items": [{"producto_id": producto.pk, "cantidad": 1}],
            },
            content_type="application/json",
            headers={"X-Stockex-Account": str(admin_user.pk), "Idempotency-Key": clave},
        )

    with timezone.override("Asia/Tokyo"):
        pagina = client.get(url)
        assert pagina.context["fecha_minima"] == date(2031, 1, 9)
        assert pagina.context["fecha_vencimiento_default"] == date(2031, 1, 16)
        clave = str(uuid4())
        assert enviar(clave).status_code == 201
        ahora = ahora.replace(hour=3, minute=0, second=5)
        assert client.get(url).context["fecha_minima"] == date(2031, 1, 10)
        invalidada = enviar(str(uuid4()))
        assert invalidada.status_code == 400
        assert "hoy o en una fecha futura" in invalidada.json()["error"]
        assert enviar(clave).json()["repetida"] is True
        assert Cotizacion.objects.count() == 1


@pytest.mark.parametrize(
    "vista",
    [
        "listar_movimientos",
        "listar_ajustes",
        "listar_devoluciones",
        "listar_logs",
        "historial_precios_general",
        "historial_precios_producto",
    ],
)
def test_filtros_historicos_rechazan_fechas_invalidas(
    client, admin_user, producto, vista
):
    client.force_login(admin_user)
    args = [producto.pk] if vista == "historial_precios_producto" else None
    url = reverse(vista, args=args)
    historica = {"fecha_desde": "2020-01-02", "fecha_hasta": "2020-01-02"}
    assert client.get(url, historica).status_code == 200
    invertida = client.get(url, {**historica, "fecha_hasta": "2020-01-01"})
    assert invertida.status_code == 400
    assert (
        invertida.context["fechas"]["fecha_desde"].value() == historica["fecha_desde"]
    )
    assert "igual o posterior" in invertida.context["fechas"].errors["fecha_hasta"][0]
    invalida = client.get(url, {**historica, "fecha_hasta": "2020-02-30"})
    assert invalida.status_code == 400
    assert "fecha final válida" in invalida.context["fechas"].errors["fecha_hasta"][0]


def test_movimientos_incluye_la_tarde_del_dia_final(client, admin_user, producto):
    client.force_login(admin_user)
    movimiento = MovimientoStock.objects.create(
        producto=producto, tipo="entrada", cantidad=1, stock_anterior=1, stock_nuevo=2
    )
    MovimientoStock.objects.filter(pk=movimiento.pk).update(
        fecha=datetime(2020, 1, 2, 22, 30, tzinfo=utc.utc)
    )
    respuesta = client.get(
        reverse("listar_movimientos"),
        {"fecha_desde": "2020-01-02", "fecha_hasta": "2020-01-02"},
    )
    assert list(respuesta.context["movimientos"]) == [movimiento]


def test_definicion_reporte_valida_horario_y_campos_por_frecuencia(
    client, admin_user, monkeypatch
):
    monkeypatch.setattr(
        timezone, "now", lambda: datetime(2031, 1, 30, 14, tzinfo=utc.utc)
    )
    client.force_login(admin_user)
    url = reverse("crear_reporte_programado")
    datos = {
        "nombre": "Reporte sintético",
        "tipo_reporte": "ventas",
        "formato": "pdf",
        "frecuencia": "mensual",
        "hora_envio": "10:30",
        "dia_mes": "30",
        "destinatarios": "prueba@example.invalid",
    }
    invalida = client.post(url, datos)
    assert "no existe" in invalida.context["formulario"].errors["dia_mes"][0]
    invalida = client.post(
        url, {**datos, "hora_envio": "25:00", "destinatarios": "sin correo"}
    )
    assert set(invalida.context["formulario"].errors) == {"hora_envio", "destinatarios"}
    assert not ReporteProgramado.objects.exists()
    assert (
        client.post(url, {**datos, "dia_mes": "31", "dia_semana": "99"}).status_code
        == 302
    )
    reporte = ReporteProgramado.objects.get()
    assert reporte.dia_semana is None and reporte.dia_mes == 31
    editar = reverse("editar_reporte_programado", args=[reporte.pk])
    assert (
        client.post(
            editar, {**datos, "frecuencia": "diario", "activo": "on"}
        ).status_code
        == 302
    )
    reporte.refresh_from_db()
    assert reporte.dia_mes is None and reporte.hora_envio.hour == 10


def test_factura_conserva_ediciones_validas_y_rechaza_lote_invalido(
    client, admin_user, producto
):
    client.force_login(admin_user)
    producto.activo = False
    producto.save(update_fields=["activo"])
    factura = Factura.objects.create(
        archivo="facturas/sintetica.pdf", fecha_emision=date(2012, 1, 2)
    )
    primera = ItemFactura.objects.create(
        factura=factura,
        producto=producto,
        nombre_producto="Histórico",
        cantidad=1,
        precio_unitario=10,
    )
    segunda = ItemFactura.objects.create(
        factura=factura, nombre_producto="Otro", cantidad=1, precio_unitario=10
    )
    url = reverse("editar_factura", args=[factura.pk])
    datos = {
        "guardar_items": "",
        f"producto_{primera.pk}": producto.pk,
        f"nombre_producto_{primera.pk}": "Nombre revisado",
        f"cantidad_{primera.pk}": "2",
        f"precio_unitario_{primera.pk}": "10",
        f"nombre_producto_{segunda.pk}": segunda.nombre_producto,
        f"cantidad_{segunda.pk}": "1.5",
        f"precio_unitario_{segunda.pk}": "0",
    }
    respuesta = client.post(url, datos)
    assert respuesta.status_code == 400
    assert (
        respuesta.context["lineas"][0][1]["nombre_producto"].value()
        == "Nombre revisado"
    )
    primera.refresh_from_db()
    assert primera.cantidad == 1
    assert client.post(url, {**datos, f"cantidad_{segunda.pk}": "1"}).status_code == 302
    primera.refresh_from_db()
    assert primera.cantidad == 2 and primera.producto_id == producto.pk
    invalida = client.post(
        url,
        {
            "agregar_item": "",
            "producto_nuevo": producto.pk,
            "nombre_nuevo": "Nueva",
            "cantidad_nuevo": "1",
        },
    )
    assert invalida.status_code == 400
    assert factura.items.count() == 2
