import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone as utc
from threading import Barrier, Event
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from tests.cliente_web import ClienteWeb as Client
from django.urls import reverse
from django.utils import timezone

from control_stock.correo_cierre import correo_cierre_desde_entorno
from inventario import anulacion_ventas, caja
from inventario.mensaje_cierre import mensaje_cierre
from inventario.models import (
    Cliente,
    EnvioCierreCaja,
    SesionCaja,
    SolicitudCorreoCierre,
)

from .test_caja import abrir, datos_cierre, movimiento, post, rapida
from .test_fiados import fiar, pagar

Estado = EnvioCierreCaja.Estado
SECRETO = hashlib.sha256(b"solo para la prueba aislada de STK-08").hexdigest()
DESTINO = "caja@example.invalid"


@pytest.fixture
def config(settings):
    settings.CORREO_CIERRE = correo_cierre_desde_entorno(
        {
            "CIERRE_CORREO_HABILITADO": "true",
            "CIERRE_CORREO_SECRETO": SECRETO,
            "CIERRE_CORREO_DESTINATARIOS": DESTINO,
        }
    )
    return settings.CORREO_CIERRE


def cerrar(usuario, sesion, contado=0, **campos):
    sesion.refresh_from_db()
    return caja.cerrar_caja(
        usuario, sesion.pk, str(uuid4()), datos_cierre(sesion, contado, **campos)
    ).registro


@pytest.fixture
def envio(admin_user, caja_abierta, config):
    return cerrar(admin_user, caja_abierta).envios_cierre.get()


def llamar(
    operacion,
    datos=None,
    *,
    cliente=None,
    secreto=SECRETO,
    ahora=None,
    nonce=None,
    seguro=True,
    cuerpo=None,
    query="",
    metodo="post",
    con_firma=True,
):
    ruta = reverse(f"correo_cierre_{operacion}")
    contenido = cuerpo if cuerpo is not None else json.dumps(datos or {}).encode()
    timestamp = str(int((ahora or timezone.now()).timestamp()))
    nonce = nonce or str(uuid4())
    mensaje = f"POST\n{ruta}\n{timestamp}\n{nonce}\n".encode() + contenido
    headers = {}
    if con_firma:
        headers = {
            "X-Stockex-Nonce": nonce,
            "X-Stockex-Timestamp": timestamp,
            "X-Stockex-Signature": hmac.digest(
                secreto.encode(), mensaje, "sha256"
            ).hex(),
        }
    cliente = cliente or Client(enforce_csrf_checks=True)
    return cliente.generic(
        metodo.upper(),
        ruta + query,
        contenido,
        content_type="application/json",
        secure=seguro,
        headers=headers,
    )


def token(envio):
    return {"id": str(envio.pk), "reserva": str(envio.reserva)}


def test_cierre_deshabilitado_y_sin_retroactividad(
    admin_user, caja_abierta, client, request
):
    cierre = cerrar(admin_user, caja_abierta)
    assert not EnvioCierreCaja.objects.exists()
    assert llamar("reservar").status_code == 404
    client.force_login(admin_user)
    detalle = reverse("caja_historial_detalle", args=[cierre.pk])
    assert "Envío deshabilitado" in client.get(detalle).content.decode()
    request.getfixturevalue("config")
    assert "Sin envío programado" in client.get(detalle).content.decode()
    assert llamar("reservar").status_code == 204


def test_encolado_atomico_por_destino_y_reintento(
    admin_user, caja_abierta, config, settings, client, monkeypatch
):
    settings.CORREO_CIERRE = replace(
        config, destinatarios=(DESTINO, "otro@example.invalid")
    )
    client.force_login(admin_user)
    datos = datos_cierre(caja_abierta)
    clave = str(uuid4())
    manager = EnvioCierreCaja.objects
    guardar = manager.bulk_create

    def falla(filas):
        guardar(filas)
        raise IntegrityError("error de prueba después de insertar")

    with monkeypatch.context() as parche:
        parche.setattr(manager, "bulk_create", falla)
        fallido = post(client, "caja_cerrar", datos, caja_abierta.pk, clave=clave)
    assert fallido.status_code == 503
    assert fallido.json()["error"] == "correo_no_registrado"
    caja_abierta.refresh_from_db()
    assert caja_abierta.cerrada_en is None and caja_abierta.resumen_cierre is None
    assert not manager.exists()

    primero = post(client, "caja_cerrar", datos, caja_abierta.pk, clave=clave)
    assert primero.status_code == 201
    assert set(manager.values_list("destinatario", flat=True)) == set(
        settings.CORREO_CIERRE.destinatarios
    )
    settings.CORREO_CIERRE = replace(config, destinatarios=("nuevo@example.invalid",))
    repetido = post(client, "caja_cerrar", datos, caja_abierta.pk, clave=clave)
    assert repetido.status_code == 200 and repetido.json()["repetida"]
    assert repetido.json()["resumen"] == primero.json()["resumen"]
    assert manager.count() == 2
    assert not mail.outbox
    original = manager.get(destinatario=DESTINO)
    original.id = uuid4()
    original.destinatario = DESTINO.upper()
    with pytest.raises(IntegrityError), transaction.atomic():
        original.save(force_insert=True)


@pytest.mark.parametrize(
    ("diferencia", "clasificacion"),
    [(0, "Caja cuadrada"), (-10, "Faltante"), (10, "Sobrante")],
)
def test_mensaje_financiero_inmutable(
    admin_user, caja_abierta, config, monkeypatch, diferencia, clasificacion
):
    SesionCaja.objects.filter(pk=caja_abierta.pk).update(
        abierta_en=datetime(2026, 7, 12, 3, 45, tzinfo=utc.utc), efectivo_inicial=750
    )
    rapida(admin_user, monto=1500)
    rapida(admin_user, monto=2300, metodo_pago="tarjeta")
    rapida(admin_user, monto=3450, metodo_pago="transferencia")
    anulada = rapida(admin_user, monto=350)
    anulacion_ventas.anular_venta(admin_user, anulada.pk, "Duplicada")
    cliente = Cliente.objects.create(nombre="No mostrar Cliente Secreto")
    _, deuda = fiar(admin_user, cliente, 12345)
    for metodo, importe in [
        ("efectivo", 100),
        ("tarjeta", 200),
        ("transferencia", 300),
    ]:
        pagar(admin_user, deuda, importe, metodo)
    movimiento(admin_user, caja_abierta, importe=190)
    movimiento(admin_user, caja_abierta, tipo="retiro", importe=90)
    monkeypatch.setattr(
        timezone, "now", lambda: datetime(2026, 7, 12, 4, 15, tzinfo=utc.utc)
    )
    cierre = cerrar(
        admin_user,
        caja_abierta,
        2450 + diferencia,
        observaciones="<img src=x>\nCaja & prueba",
    )
    resumen = cierre.resumen_cierre
    assert resumen["total_vigente"] == 19595
    assert resumen["abonos"]["importe"] == 600
    assert resumen["recibido_por_metodo"]["efectivo"]["total"] == 1600
    assert resumen["monto_anulado"] == 350 and resumen["diferencia"] == diferencia
    envio = cierre.envios_cierre.get()
    admin_user.username = "nombre posterior"
    admin_user.save(update_fields=["username"])
    monkeypatch.setattr(
        caja, "resumir_caja", lambda _: pytest.fail("recalculó el cierre")
    )
    trabajo = llamar("reservar")
    assert trabajo.status_code == 200 and "no-store" in trabajo["Cache-Control"]
    mensaje = trabajo.json()
    assert mensaje["asunto"] == f"[STOCKEX] Cierre de caja #{cierre.pk} - 12/07/2026"
    texto, html = mensaje["texto"], mensaje["html"]
    assert "$19.595" in html and "$12.345" in html and "$600" in html
    assert "Ventas vigentes: 4 · $19.595" in texto
    assert "Ventas directas: 3 · $7.250" in texto
    assert "Ventas fiadas: 1 · $12.345" in texto
    assert "Ventas anuladas: 1 · $350" in texto and "Total de abonos: 3 · $600" in texto
    assert "Efectivo | $1.500 | 1 | $100 | $1.600" in texto
    assert "Tarjeta | $2.300 | 1 | $200 | $2.500" in texto
    assert "Transferencia | $3.450 | 1 | $300 | $3.750" in texto
    assert "Crédito |" not in texto
    assert "Efectivo inicial: $750" in texto and "Efectivo esperado: $2.450" in texto
    assert "Ingresos adicionales: $190" in texto and "Retiros: $90" in texto
    assert "11/07/2026 23:45 -0400" in texto and "12/07/2026 00:15 -0400" in texto
    assert clasificacion in texto and str(envio.pk) in html and str(envio.pk) in texto
    assert ("−$10" if diferencia < 0 else f"${diferencia}") in texto
    assert (
        "<img src=x>" in texto
        and "&lt;img src=x&gt;" in html
        and "<img src=x>" not in html
    )
    assert (
        "Cliente Secreto" not in html + texto and "nombre posterior" not in html + texto
    )
    cierre.refresh_from_db()
    assert cierre.resumen_cierre == resumen
    assert not mail.outbox


def test_plantilla_historica_distingue_datos_desconocidos(envio):
    original = envio.sesion.resumen_cierre
    # Reproduce el esquema de 0021 en memoria, sin alterar el registro confirmado.
    envio.sesion.resumen_cierre = {
        k: v
        for k, v in original.items()
        if k not in {"abonos", "fiados", "ventas_directas", "recibido_por_metodo"}
    }
    with connection.execute_wrapper(
        lambda *args: pytest.fail("la plantilla consultó SQL")
    ):
        mensaje = mensaje_cierre(envio)
    assert (
        "Ventas fiadas: Sin información histórica · Sin información histórica"
        in mensaje["texto"]
    )
    assert "Abonos en efectivo: Sin información histórica" in mensaje["texto"]
    assert "Ventas en efectivo: $0" in mensaje["texto"]
    assert "Sin información histórica" in mensaje["html"]
    envio.sesion.refresh_from_db()
    assert envio.sesion.resumen_cierre == original


def test_mensaje_con_importes_historicos_parciales(envio):
    envio.sesion.resumen_cierre = {
        "total_vigente": 2900,
        "por_metodo": {"tarjeta": {"importe": 2500}, "efectivo": None},
        "abonos": {"por_metodo": {"tarjeta": {"importe": 400}}},
        "recibido_por_metodo": {"tarjeta": {"ventas_directas": 2500}},
        "efectivo_esperado": 0,
    }
    mensaje = mensaje_cierre(envio)
    texto = mensaje["texto"]
    assert "Total vendido: $2.900 · Diferencia: Sin información histórica" in texto
    assert "Ventas en efectivo: Sin información histórica" in texto
    assert "Efectivo esperado: $0" in texto
    assert "Tarjeta: Sin información histórica · $2.500" in texto
    assert (
        "Tarjeta | $2.500 | Sin información histórica | $400 | Sin información histórica"
        in texto
    )
    assert "Sin información histórica" in mensaje["html"]


def test_cierres_de_vendedores_independientes(config, django_user_model, client):
    grupo = Group.objects.get(name="Vendedor")
    primero = django_user_model.objects.create_user(username="caja-sintetica-a")
    segundo = django_user_model.objects.create_user(username="caja-sintetica-b")
    primero.groups.add(grupo)
    segundo.groups.add(grupo)
    caja_a, caja_b = abrir(primero, inicial=500), abrir(segundo, inicial=1000)
    rapida(primero, monto=600)
    rapida(segundo, monto=4500, metodo_pago="transferencia")
    client.force_login(primero)
    pendiente = post(client, "caja_cerrar", datos_cierre(caja_a, 1100), caja_a.pk)
    assert (
        pendiente.status_code == 409 and pendiente.json()["error"] == "resumen_cambiado"
    )
    assert not EnvioCierreCaja.objects.exists()

    cierre_a = cerrar(primero, caja_a, 1100)
    assert not caja_b.envios_cierre.exists()
    cierre_b = cerrar(segundo, caja_b, 1000)
    assert EnvioCierreCaja.objects.count() == 2
    for cierre, total, propio, otro in (
        (cierre_a, "$600", primero.username, segundo.username),
        (cierre_b, "$4.500", segundo.username, primero.username),
    ):
        envio = cierre.envios_cierre.get(destinatario=DESTINO)
        mensaje = mensaje_cierre(envio)["texto"]
        assert f"Vendedor responsable: {propio}" in mensaje and otro not in mensaje
        assert f"Total vendido: {total} · Diferencia: $0" in mensaje
        assert (
            client.get(reverse("caja_historial_detalle", args=[cierre.pk])).status_code
            == 403
        )


def test_reservar_iniciar_y_confirmar_sin_duplicados(envio):
    respuesta = llamar("reservar")
    assert respuesta.status_code == 200
    assert llamar("reservar").status_code == 204
    envio.refresh_from_db()
    assert envio.estado == Estado.PROCESANDO and envio.intentos == 1
    datos = token(envio)
    assert llamar("confirmar", datos | {"resultado": "enviado"}).status_code == 409
    assert llamar("iniciar", datos).status_code == 204
    assert llamar("iniciar", datos).status_code == 409
    assert llamar("confirmar", datos | {"resultado": "previo"}).status_code == 409
    assert llamar("confirmar", datos | {"resultado": "enviado"}).status_code == 204
    envio.refresh_from_db()
    fecha = envio.confirmado_en
    assert envio.estado == Estado.ENVIADO and fecha is not None
    assert llamar("confirmar", datos | {"resultado": "enviado"}).status_code == 204
    assert llamar("confirmar", datos | {"resultado": "proveedor"}).status_code == 409
    assert llamar("reservar").status_code == 204
    envio.refresh_from_db()
    assert envio.confirmado_en == fecha and envio.intentos == 1


def test_reintento_cuota_espaciado_y_limitado(envio, settings, config, monkeypatch):
    settings.CORREO_CIERRE = replace(config, max_intentos=2)
    EnvioCierreCaja.objects.filter(pk=envio.pk).update(limite_intentos=2)
    reloj = [timezone.now()]
    monkeypatch.setattr(timezone, "now", lambda: reloj[0])
    assert llamar("reservar").status_code == 200
    envio.refresh_from_db()
    datos = token(envio)
    assert llamar("confirmar", datos | {"resultado": "cuota"}).status_code == 204
    assert llamar("confirmar", datos | {"resultado": "cuota"}).status_code == 204
    envio.refresh_from_db()
    assert envio.estado == Estado.RECUPERABLE
    assert envio.proximo_intento == reloj[0] + timedelta(hours=1)
    reloj[0] += timedelta(minutes=59)
    assert llamar("reservar").status_code == 204
    reloj[0] += timedelta(minutes=1)
    assert llamar("reservar").status_code == 200
    envio.refresh_from_db()
    assert token(envio) != datos
    assert llamar("iniciar", datos).status_code == 409
    assert (
        llamar("confirmar", token(envio) | {"resultado": "previo"}).status_code == 204
    )
    envio.refresh_from_db()
    assert envio.estado == Estado.DEFINITIVO and envio.intentos == 2
    reloj[0] += timedelta(days=4)
    assert llamar("reservar").status_code == 204
    assert envio.sesion.cerrada_en is not None


@pytest.mark.parametrize("iniciado", [False, True])
def test_vence_reserva_y_recupera_solo_si_es_seguro(
    envio, config, monkeypatch, iniciado
):
    reloj = [timezone.now()]
    monkeypatch.setattr(timezone, "now", lambda: reloj[0])
    assert llamar("reservar").status_code == 200
    envio.refresh_from_db()
    anterior = token(envio)
    if iniciado:
        assert llamar("iniciar", anterior).status_code == 204
    reloj[0] += timedelta(seconds=config.reserva_segundos)
    assert llamar("iniciar", anterior).status_code == 409
    assert llamar("reservar").status_code == 204
    envio.refresh_from_db()
    assert envio.estado == (Estado.INCIERTO if iniciado else Estado.RECUPERABLE)
    reloj[0] += timedelta(minutes=config.reintento_minutos)
    if iniciado:
        assert llamar("reservar").status_code == 204
        assert (
            llamar("confirmar", anterior | {"resultado": "enviado"}).status_code == 204
        )
        envio.refresh_from_db()
        assert envio.estado == Estado.ENVIADO
    else:
        assert llamar("reservar").status_code == 200
        envio.refresh_from_db()
        assert envio.intentos == 2 and anterior != token(envio)


def test_perdida_respuesta_iniciar_admite_prueba_de_no_envio(envio):
    assert llamar("reservar").status_code == 200
    envio.refresh_from_db()
    datos = token(envio)
    assert llamar("iniciar", datos).status_code == 204
    assert llamar("confirmar", datos | {"resultado": "sin_envio"}).status_code == 204
    envio.refresh_from_db()
    assert envio.estado == Estado.RECUPERABLE and not envio.envio_autorizado
    assert llamar("confirmar", datos | {"resultado": "enviado"}).status_code == 409


def test_destino_revocado_antes_de_reservar_y_despues(envio, settings, config):
    settings.CORREO_CIERRE = replace(config, destinatarios=("otro@example.invalid",))
    assert llamar("reservar").status_code == 204
    envio.refresh_from_db()
    assert envio.estado == Estado.DEFINITIVO and envio.error == "destino"
    settings.CORREO_CIERRE = config
    EnvioCierreCaja.objects.filter(pk=envio.pk).update(estado=Estado.PENDIENTE)
    assert llamar("reservar").json()["destinatario"] == DESTINO
    envio.refresh_from_db()
    settings.CORREO_CIERRE = replace(config, destinatarios=("otro@example.invalid",))
    assert llamar("iniciar", token(envio)).status_code == 409
    envio.refresh_from_db()
    assert envio.estado == Estado.DEFINITIVO and envio.error == "destino"


def test_https_hmac_repeticion_json_y_logs(envio, caplog):
    assert llamar("reservar", seguro=False).status_code == 403
    assert llamar("reservar", con_firma=False).status_code == 401
    assert llamar("reservar", secreto="x").status_code == 401
    assert (
        llamar("reservar", ahora=timezone.now() - timedelta(minutes=6)).status_code
        == 401
    )
    assert llamar("reservar", query="?destino=x").status_code == 400
    assert (
        llamar("reservar", {"destinatario": "arbitrario@example.invalid"}).status_code
        == 400
    )
    assert llamar("confirmar", {"resultado": ["proveedor"]}).status_code == 400
    assert llamar("reservar", cuerpo=b'{"a":1,"a":2}').status_code == 400
    assert llamar("reservar", cuerpo=b" " * 4097).status_code == 413
    assert llamar("reservar", metodo="get").status_code == 405
    assert not SolicitudCorreoCierre.objects.exists()
    nonce = str(uuid4())
    assert llamar("reservar", nonce=nonce).status_code == 200
    assert llamar("reservar", nonce=nonce).json()["error"] == "solicitud_repetida"
    assert SolicitudCorreoCierre.objects.count() == 1
    envio.refresh_from_db()
    assert llamar("iniciar", token(envio)).status_code == 204
    privado = "error proveedor SECRET sin log"
    respuesta = llamar("confirmar", token(envio) | {"resultado": privado})
    assert respuesta.status_code == 400
    assert privado not in respuesta.content.decode() and privado not in caplog.text
    assert SECRETO not in caplog.text and DESTINO not in caplog.text


@pytest.mark.parametrize(
    "cambios",
    [
        {"CIERRE_CORREO_DESTINATARIOS": ""},
        {"CIERRE_CORREO_DESTINATARIOS": "a@example.invalid\r\nb@example.invalid"},
        {"CIERRE_CORREO_DESTINATARIOS": "Alguien <a@example.invalid>"},
        {"CIERRE_CORREO_SECRETO": "placeholder"},
        {"CIERRE_CORREO_PROVEEDOR": "smtp"},
        {"CIERRE_CORREO_MAX_INTENTOS": "0"},
        {"CIERRE_CORREO_RESERVA_SEGUNDOS": "1"},
        {"CIERRE_CORREO_COMERCIO": "La\nPrevia"},
    ],
)
def test_config_invalida(cambios):
    entorno = {
        "CIERRE_CORREO_HABILITADO": "true",
        "CIERRE_CORREO_SECRETO": SECRETO,
        "CIERRE_CORREO_DESTINATARIOS": DESTINO,
    }
    with pytest.raises(ImproperlyConfigured) as error:
        correo_cierre_desde_entorno(entorno | cambios)
    assert SECRETO not in str(error.value) and DESTINO not in str(error.value)


def recuperar(cliente, url, datos, **kwargs):
    return cliente.post(
        url,
        urlencode(datos),
        content_type="application/x-www-form-urlencoded",
        **kwargs,
    )


def test_permisos_csrf_y_conciliacion_manual(envio, admin_user, normal_user):
    cliente = Client(enforce_csrf_checks=True)
    detalle = reverse("caja_historial_detalle", args=[envio.sesion_id])
    url = reverse("caja_correo_recuperar", args=[envio.sesion_id, envio.pk])
    normal_user.user_permissions.add(
        *Permission.objects.filter(
            codename__in=["consultar_cierres_caja", "supervisar_cajas"]
        )
    )
    cliente.force_login(normal_user)
    respuesta = cliente.get(detalle)
    assert (
        respuesta.status_code == 200
        and "Correo de cierre" not in respuesta.content.decode()
    )

    assert llamar("reservar").status_code == 200
    envio.refresh_from_db()
    assert llamar("iniciar", token(envio)).status_code == 204
    assert (
        llamar("confirmar", token(envio) | {"resultado": "proveedor"}).status_code
        == 204
    )
    datos = {"accion": "conciliar", "evidencia": "confirmada"}
    cliente.cookies["csrftoken"] = "a" * 32
    assert (
        recuperar(cliente, url, datos, headers={"X-CSRFToken": "a" * 32}).status_code
        == 403
    )

    cliente.force_login(admin_user)
    respuesta = cliente.get(detalle)
    assert "no-store" in respuesta["Cache-Control"]
    assert "Requiere revisión" in respuesta.content.decode()
    assert "Verifiqué el envío" in respuesta.content.decode()
    assert cliente.get(url).status_code == 405
    assert recuperar(cliente, url, datos).status_code == 403
    csrf = {"headers": {"X-CSRFToken": cliente.cookies["csrftoken"].value}}
    assert recuperar(cliente, url, {"accion": "reintentar"}, **csrf).status_code == 409
    assert recuperar(cliente, url, {"accion": "conciliar"}, **csrf).status_code == 400
    assert recuperar(cliente, url, datos, **csrf).status_code == 303
    assert recuperar(cliente, url, datos, **csrf).status_code == 409
    envio.refresh_from_db()
    assert envio.estado == Estado.ENVIADO and envio.recuperado_por == admin_user
    assert envio.intentos == 1 and envio.recuperacion == "conciliar"
    assert llamar("reservar").status_code == 204


def test_reintento_manual_reutiliza_el_envio(envio, admin_user, client):
    client.force_login(admin_user)
    EnvioCierreCaja.objects.filter(pk=envio.pk).update(
        estado=Estado.DEFINITIVO, error="cuota", intentos=envio.limite_intentos
    )
    url = reverse("caja_correo_recuperar", args=[envio.sesion_id, envio.pk])
    assert recuperar(client, url, {"accion": "reintentar"}).status_code == 303
    assert recuperar(client, url, {"accion": "reintentar"}).status_code == 409
    assert llamar("reservar").json()["id"] == str(envio.pk)
    envio.refresh_from_db()
    assert envio.intentos == envio.limite_intentos
    assert llamar("confirmar", token(envio) | {"resultado": "cuota"}).status_code == 204
    envio.refresh_from_db()
    assert envio.estado == Estado.DEFINITIVO and EnvioCierreCaja.objects.count() == 1

    # Un vencimiento sin iniciar también se puede recuperar sin una pasada del script.
    EnvioCierreCaja.objects.filter(pk=envio.pk).update(
        estado=Estado.PROCESANDO, reserva_hasta=timezone.now() - timedelta(seconds=1)
    )
    assert recuperar(client, url, {"accion": "reintentar"}).status_code == 303
    envio.refresh_from_db()
    assert envio.estado == Estado.PENDIENTE and envio.reserva is None


@pytest.mark.django_db(transaction=True)
def test_procesadores_concurrentes_y_proveedor_lento_no_bloquea_caja(envio, admin_user):
    barrera = Barrier(2, timeout=5)
    liberar = Event()
    iniciado = Event()

    def competir():
        close_old_connections()
        try:
            barrera.wait()
            return llamar("reservar")
        finally:
            close_old_connections()

    def proveedor_lento(datos):
        close_old_connections()
        try:
            assert llamar("iniciar", datos).status_code == 204
            iniciado.set()
            assert liberar.wait(timeout=15)
            return llamar("confirmar", datos | {"resultado": "proveedor"}).status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        pendientes = [ejecutor.submit(competir) for _ in range(2)]
        resultados = [tarea.result(timeout=15).status_code for tarea in pendientes]
        assert sorted(resultados) in ([200, 204], [200, 503])
        assert llamar("reservar").status_code == 204
        envio.refresh_from_db()
        procesamiento = ejecutor.submit(proveedor_lento, token(envio))
        try:
            assert iniciado.wait(timeout=5)
            siguiente = abrir(admin_user)
            venta = rapida(admin_user)
            assert venta.sesion_caja_id == siguiente.pk
            assert not procesamiento.done()
        finally:
            liberar.set()
        assert procesamiento.result(timeout=5) == 204

    envio.refresh_from_db()
    assert envio.estado == Estado.INCIERTO and envio.intentos == 1
    assert envio.sesion.cerrada_en is not None and SesionCaja.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_migracion_incremental_preserva_historia_y_protege_reversion(
    admin_user, caja_abierta, request
):
    cierre = cerrar(admin_user, caja_abierta)
    instantanea = cierre.resumen_cierre
    SesionCaja.objects.filter(pk=cierre.pk).update(propietario=None)
    anterior = [("inventario", "0023_clave_alta_cliente")]
    actual = MigrationExecutor(connection).loader.graph.leaf_nodes()
    try:
        MigrationExecutor(connection).migrate(anterior)
        assert (
            EnvioCierreCaja._meta.db_table not in connection.introspection.table_names()
        )
        MigrationExecutor(connection).migrate(actual)
        assert not EnvioCierreCaja.objects.exists()
        assert SesionCaja.objects.get(pk=cierre.pk).resumen_cierre == instantanea
        permisos = Group.objects.get(name="Administrador").permissions
        assert permisos.filter(codename__endswith="correo_cierre").count() == 2
        request.getfixturevalue("config")
        nuevo = cerrar(admin_user, abrir(admin_user))
        SesionCaja.objects.filter(pk=nuevo.pk).update(propietario=None)
        with pytest.raises(RuntimeError, match="Conserva 0024"):
            MigrationExecutor(connection).migrate(anterior)
        assert nuevo.envios_cierre.count() == 1
    finally:
        MigrationExecutor(connection).migrate(actual)
