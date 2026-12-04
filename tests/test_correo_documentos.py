from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from subprocess import run
from threading import Barrier
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.db import connection, connections
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from control_stock.correo_cierre import correo_cierre_desde_entorno
from inventario import correo_documentos as correo
from inventario.models import (
    Cliente,
    Cotizacion,
    CuotaCorreoDocumento,
    EnvioCierreCaja,
    ItemCotizacion,
    ItemVenta,
    Producto,
    SesionCaja,
    Venta,
)
from tests.cliente_web import ClienteWeb
from tests.test_correo_cierre import DESTINO, SECRETO, cerrar, llamar

pytestmark = pytest.mark.django_db
DESTINATARIO = "documentos@example.invalid"


@pytest.fixture
def configuracion(settings):
    settings.CORREO_CIERRE = correo_cierre_desde_entorno(
        {
            "DOCUMENTOS_CORREO_HABILITADO": "true",
            "CIERRE_CORREO_SECRETO": SECRETO,
        }
    )
    return settings.CORREO_CIERRE


@pytest.fixture
def documentos(normal_user, producto):
    persona = Cliente.objects.create(
        nombre="Cliente histórico", email="original@example.invalid"
    )
    cotizacion = Cotizacion.objects.create(
        usuario=normal_user,
        cliente=persona,
        cliente_nombre="Cliente histórico",
        fecha_vencimiento=timezone.localdate() + timedelta(days=5),
        subtotal=4400,
        descuento=500,
        total=3900,
        numero_cotizacion="COT-10E2-PRUEBA",
    )
    ItemCotizacion.objects.create(
        cotizacion=cotizacion,
        producto=producto,
        nombre_producto="Precio histórico & <prueba>",
        precio_unitario=2200,
        cantidad=2,
    )
    venta = Venta.objects.create(
        usuario=normal_user,
        numero_venta="VENTA-10E2",
        modalidad="detallada",
        subtotal=2200,
        total=2200,
        metodo_pago="tarjeta",
    )
    ItemVenta.objects.create(
        venta=venta,
        producto=producto,
        nombre_producto="Artículo histórico & <prueba>",
        precio_unitario=2200,
        cantidad=1,
    )
    producto.precio = 9900
    producto.save()
    return cotizacion, venta


@pytest.fixture
def vendedor(normal_user):
    permisos = Permission.objects.filter(
        codename__in=[
            "solicitar_correo_documento",
            "consultar_correo_documento",
            "view_cotizacion",
            "view_venta",
        ]
    )
    normal_user.user_permissions.add(*permisos)
    return normal_user


def ruta(tipo, documento):
    return reverse("correo_documento", args=[tipo, documento.pk])


def formulario(cliente, url, destinatario=DESTINATARIO):
    respuesta = cliente.get(url)
    assert respuesta.status_code == 200
    return {
        "solicitud": respuesta.context["form"]["solicitud"].value(),
        "destinatario": destinatario,
    }


def enviar(cliente, url, datos):
    return cliente.post(
        url, urlencode(datos), content_type="application/x-www-form-urlencoded"
    )


def extraer(pdf):
    resultado = run(
        ["pdftotext", "-layout", "-", "-"], input=pdf, capture_output=True, check=True
    )
    return resultado.stdout.decode()


def identidad_trabajo(trabajo):
    return {campo: trabajo[campo] for campo in ("id", "reserva")}


def instantanea():
    return [
        list(modelo.objects.order_by("pk").values())
        for modelo in (
            Venta,
            ItemVenta,
            Cotizacion,
            ItemCotizacion,
            Producto,
            SesionCaja,
            Cliente,
        )
    ]


def test_cotizacion_pdf_historico_idempotencia_y_flujo_confirmado(
    client,
    vendedor,
    documentos,
    configuracion,
):
    cotizacion, _ = documentos
    url = ruta("cotizacion", cotizacion)
    client.force_login(vendedor)
    inicial = instantanea()
    datos = formulario(client, url)
    primera = enviar(client, url, datos)
    assert primera.status_code == 303
    assert enviar(client, url, datos)["Location"] == primera["Location"]
    assert enviar(client, url, formulario(client, url)).status_code == 409
    assert b"El correo qued" in client.get(url).content
    assert llamar("reservar").status_code == 204
    trabajo = llamar("reservar", {"documentos": True}).json()
    assert trabajo["destinatario"] == DESTINATARIO
    assert trabajo["asunto"] == "[STOCKEX] Cotización #COT-10E2-PRUEBA"
    assert trabajo["archivo"]["nombre"] == f"cotizacion-{cotizacion.pk}.pdf"
    texto = extraer(b64decode(trabajo["archivo"]["pdf"]))
    for fragmento in (
        "Cliente histórico",
        "Precio histórico & <prueba>",
        "$2.200",
        "$3.900",
        "$500",
    ):
        assert fragmento in texto
    assert "$9.900" not in texto
    identidad = identidad_trabajo(trabajo)
    assert llamar("iniciar", identidad).status_code == 204
    assert llamar("iniciar", identidad).status_code == 409
    for _ in range(2):
        assert (
            llamar("confirmar", {**identidad, "resultado": "enviado"}).status_code
            == 204
        )
    assert EnvioCierreCaja.objects.get().estado == correo.Estado.ENVIADO
    assert b"no acredita la recepci" in client.get(url).content
    assert instantanea() == inicial
    nuevo = formulario(client, url)
    assert enviar(client, url, nuevo).status_code == 409
    assert enviar(client, url, {**nuevo, "nuevo": "on"}).status_code == 303
    assert EnvioCierreCaja.objects.count() == 2


@pytest.mark.parametrize(
    "modalidad,metodo,indicador",
    [
        ("rapida", "efectivo", "Modalidad: Rápida"),
        ("detallada", "tarjeta", "Artículo histórico & <prueba>"),
        ("rapida", "credito", "Venta a crédito"),
        (None, "mixto", "Sin líneas de producto registradas"),
    ],
)
def test_comprobante_desde_venta_persistida(
    client, vendedor, documentos, configuracion, modalidad, metodo, indicador
):
    _, venta = documentos
    venta.modalidad, venta.metodo_pago = modalidad, metodo
    venta.save(update_fields=["modalidad", "metodo_pago"])
    if modalidad != "detallada":
        venta.items.all().delete()
    url = ruta("venta", venta)
    client.force_login(vendedor)
    assert enviar(client, url, formulario(client, url)).status_code == 303
    trabajo = llamar("reservar", {"documentos": True}).json()
    texto = extraer(b64decode(trabajo["archivo"]["pdf"]))
    assert "Comprobante interno de venta" in texto
    assert "Autorizada por el SII" not in texto
    assert "sin validez tributaria" in texto
    for fragmento in (indicador, "VENTA-10E2", "$2.200", "America/Santiago"):
        assert fragmento in texto
    if modalidad is None:
        assert "Modalidad:" not in texto
        assert "Recibido:" not in texto


def test_permisos_sesion_csrf_inyeccion_y_destino_editable(
    client,
    vendedor,
    admin_user,
    documentos,
    configuracion,
):
    cotizacion, venta = documentos
    url = ruta("cotizacion", cotizacion)
    cliente = ClienteWeb(enforce_csrf_checks=True)
    cliente.force_login(vendedor)
    datos = formulario(cliente, url)
    assert cliente.get(url).context["form"]["destinatario"].value() == ""
    assert enviar(cliente, url, datos).status_code == 403
    datos["csrfmiddlewaretoken"] = cliente.cookies["csrftoken"].value

    sin_sesion = Client(enforce_csrf_checks=True)
    sin_sesion.cookies["csrftoken"] = cliente.cookies["csrftoken"].value
    for respuesta in (sin_sesion.get(url), enviar(sin_sesion, url, datos)):
        assert respuesta.status_code == 302 and respuesta.url.startswith("/login/")
    assert (
        enviar(
            cliente,
            url,
            {**datos, "destinatario": "a@example.invalid\r\nb@example.invalid"},
        ).status_code
        == 400
    )
    assert (
        enviar(cliente, url, {**datos, "asunto": "Contenido arbitrario"}).status_code
        == 400
    )
    assert enviar(cliente, ruta("venta", venta), datos).status_code == 400
    assert EnvioCierreCaja.objects.count() == 0

    ajena = Cotizacion.objects.create(
        usuario=admin_user, fecha_vencimiento=timezone.localdate()
    )
    assert cliente.get(ruta("cotizacion", ajena)).status_code == 404
    assert (
        cliente.get(reverse("imprimir_cotizacion", args=[ajena.pk])).status_code == 404
    )
    client.force_login(admin_user)
    valores = client.get(url).context["form"]
    assert valores["destinatario"].value() == "original@example.invalid"
    assert (
        enviar(
            client, url, {**datos, "destinatario": "otro@example.invalid"}
        ).status_code
        == 400
    )
    assert enviar(cliente, url, datos).status_code == 303
    assert (
        enviar(
            cliente, url, {**datos, "destinatario": "otro@example.invalid"}
        ).status_code
        == 409
    )
    assert (
        Cliente.objects.get(pk=cotizacion.cliente_id).email
        == "original@example.invalid"
    )
    assert llamar("reservar", {"documentos": True}, con_firma=False).status_code == 401


def test_anulacion_y_permiso_revocado_impiden_autorizar(
    client,
    admin_user,
    vendedor,
    documentos,
    configuracion,
):
    cotizacion, venta = documentos
    client.force_login(vendedor)
    for tipo, documento in (("venta", venta), ("cotizacion", cotizacion)):
        url = ruta(tipo, documento)
        assert enviar(client, url, formulario(client, url)).status_code == 303
    trabajo = llamar("reservar", {"documentos": True}).json()
    assert trabajo["asunto"] == "[STOCKEX] Comprobante de venta #VENTA-10E2"
    venta.cancelada = True
    venta.save(update_fields=["cancelada"])
    assert llamar("iniciar", identidad_trabajo(trabajo)).status_code == 409
    assert (
        EnvioCierreCaja.objects.get(tipo_documento="venta").estado
        == correo.Estado.DEFINITIVO
    )
    assert client.get(ruta("venta", venta)).context["form"] is None
    permiso = Permission.objects.get(codename="solicitar_correo_documento")
    vendedor.user_permissions.remove(permiso)
    assert llamar("reservar", {"documentos": True}).status_code == 409
    client.force_login(admin_user)
    assert client.get(ruta("venta", venta)).status_code == 200


def test_cuota_incertidumbre_reinicio_y_conciliacion(
    client,
    vendedor,
    admin_user,
    documentos,
    configuracion,
    settings,
):
    cotizacion, _ = documentos
    url = ruta("cotizacion", cotizacion)
    client.force_login(vendedor)
    datos = formulario(client, url)
    assert enviar(client, url, datos).status_code == 303
    trabajo = llamar("reservar", {"documentos": True}).json()
    identidad = identidad_trabajo(trabajo)
    assert llamar("confirmar", {**identidad, "resultado": "cuota"}).status_code == 204
    envio = EnvioCierreCaja.objects.get()
    assert envio.estado == correo.Estado.RECUPERABLE
    assert envio.proximo_intento >= timezone.now() + timedelta(minutes=59)
    assert llamar("reservar", {"documentos": True}).status_code == 204
    EnvioCierreCaja.objects.filter(pk=envio.pk).update(proximo_intento=timezone.now())
    nueva = identidad_trabajo(llamar("reservar", {"documentos": True}).json())
    assert nueva["id"] == identidad["id"] and nueva["reserva"] != identidad["reserva"]
    assert llamar("iniciar", nueva).status_code == 204
    settings.STOCKEX_WEB_BOOT_ID = "reinicio-10e2"
    assert client.get(url).status_code == 302
    assert llamar("confirmar", {**nueva, "resultado": "proveedor"}).status_code == 204
    client.force_login(vendedor)
    assert enviar(client, url, datos).status_code == 303
    assert (
        enviar(client, url, {**formulario(client, url), "nuevo": "on"}).status_code
        == 409
    )
    recuperacion = reverse(
        "recuperar_correo_documento", args=["cotizacion", cotizacion.pk, envio.pk]
    )
    assert (
        enviar(
            client, recuperacion, {"accion": "conciliar", "evidencia": "confirmada"}
        ).status_code
        == 403
    )
    client.force_login(admin_user)
    assert (
        enviar(
            client, recuperacion, {"accion": "conciliar", "evidencia": "confirmada"}
        ).status_code
        == 303
    )
    envio.refresh_from_db()
    assert envio.estado == correo.Estado.ENVIADO
    assert envio.recuperado_por == admin_user
    assert EnvioCierreCaja.objects.count() == 1


def test_limites_diarios_y_solicitudes_no_consumidas(
    client, vendedor, documentos, configuracion
):
    cotizacion, _ = documentos
    url = ruta("cotizacion", cotizacion)
    client.force_login(vendedor)
    for _ in range(4):
        assert (
            enviar(client, url, {**formulario(client, url), "nuevo": "on"}).status_code
            == 303
        )
        EnvioCierreCaja.objects.update(estado=correo.Estado.DEFINITIVO)
    assert (
        enviar(client, url, {**formulario(client, url), "nuevo": "on"}).status_code
        == 429
    )
    for i in range(8):
        datos = formulario(client, url, f"destino{i}@example.invalid")
        assert enviar(client, url, datos).status_code == 303
    assert (
        enviar(
            client, url, formulario(client, url, "fuera@example.invalid")
        ).status_code
        == 429
    )
    assert CuotaCorreoDocumento.objects.get(clave="total").cantidad == 12
    assert EnvioCierreCaja.objects.count() == 12


def test_cierre_y_documentos_viven_en_la_misma_cola(
    client,
    vendedor,
    admin_user,
    caja_abierta,
    documentos,
    configuracion,
    settings,
):
    settings.CORREO_CIERRE = replace(
        configuracion, habilitado=True, destinatarios=(DESTINO,)
    )
    _, venta = documentos
    client.force_login(vendedor)
    url = ruta("venta", venta)
    assert enviar(client, url, formulario(client, url)).status_code == 303
    cierre = cerrar(admin_user, caja_abierta)
    antiguo = llamar("reservar").json()
    assert "archivo" not in antiguo
    assert antiguo["id"] == str(cierre.envios_cierre.get().pk)
    assert llamar("reservar").status_code == 204
    actual = llamar("reservar", {"documentos": True}).json()
    assert "archivo" in actual
    assert actual["id"] != antiguo["id"]
    assert llamar("reservar", {"documentos": 1}).status_code == 400


def test_configuracion_desactivada_preserva_operaciones(client, vendedor, documentos):
    _, venta = documentos
    client.force_login(vendedor)
    url = ruta("venta", venta)
    assert client.get(url).context["form"] is None
    assert llamar("reservar", {"documentos": True}).status_code == 404
    assert EnvioCierreCaja.objects.count() == 0
    assert venta.total == 2200


@pytest.mark.django_db(transaction=True)
def test_solicitudes_simultaneas_comparten_una_sola_reserva(
    vendedor,
    documentos,
    configuracion,
    admin_user,
):
    if connection.vendor != "postgresql":
        pytest.skip("Comprueba conexiones simultáneas de PostgreSQL.")
    cotizacion, _ = documentos
    clave = uuid4()
    barrera = Barrier(2)

    def solicitar():
        try:
            barrera.wait(timeout=10)
            return correo.encolar(
                vendedor,
                "cotizacion",
                cotizacion,
                clave,
                DESTINATARIO,
                False,
                timezone.now(),
            ).pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as equipo:
        resultados = list(equipo.map(lambda _: solicitar(), range(2)))
    assert resultados[0] == resultados[1]
    assert EnvioCierreCaja.objects.count() == 1
    assert CuotaCorreoDocumento.objects.get(clave="total").cantidad == 1


def test_reintento_admin_seguro_una_sola_vez(
    client,
    vendedor,
    admin_user,
    documentos,
    configuracion,
    settings,
):
    settings.CORREO_CIERRE = replace(configuracion, max_intentos=1)
    cotizacion, _ = documentos
    url = ruta("cotizacion", cotizacion)
    client.force_login(vendedor)
    assert enviar(client, url, formulario(client, url)).status_code == 303
    for espera in (True, False):
        trabajo = identidad_trabajo(llamar("reservar", {"documentos": True}).json())
        assert (
            llamar("confirmar", {**trabajo, "resultado": "previo"}).status_code == 204
        )
        envio = EnvioCierreCaja.objects.get()
        assert envio.estado == correo.Estado.DEFINITIVO
        client.force_login(admin_user)
        destino = reverse(
            "recuperar_correo_documento", args=["cotizacion", cotizacion.pk, envio.pk]
        )
        assert enviar(client, destino, {"accion": "reintentar"}).status_code == (
            303 if espera else 409
        )
    assert EnvioCierreCaja.objects.count() == 1


def test_historial_paginado_y_pdf_excluido_de_la_consulta(
    client,
    vendedor,
    documentos,
    configuracion,
):
    cotizacion, _ = documentos
    url = ruta("cotizacion", cotizacion)
    client.force_login(vendedor)
    EnvioCierreCaja.objects.bulk_create(
        [
            EnvioCierreCaja(
                tipo_documento=correo.Tipo.COTIZACION,
                documento_id=cotizacion.pk,
                numero_documento=cotizacion.numero_cotizacion,
                solicitante=vendedor,
                destinatario=f"envio{i}@example.invalid",
                limite_intentos=1,
                pdf=b"%PDF-",
                clave_solicitud=uuid4(),
                comercio="La Previa",
            )
            for i in range(21)
        ]
    )
    portada = client.get(url)
    assert portada.context["envios"].paginator.count == 21
    assert b"?pagina=2#correo-historial" in portada.content
    envios = list(client.get(url + "?pagina=2").context["envios"])
    assert len(envios) == 1
    assert "pdf" in envios[0].get_deferred_fields()
