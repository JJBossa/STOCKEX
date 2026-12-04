from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import timedelta
from io import BytesIO, StringIO
from threading import Barrier
from uuid import uuid4

import pytest
import requests
from django.contrib.auth.models import Group, Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import DatabaseError, close_old_connections, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image, PngImagePlugin

from inventario.models import NotificacionUsuario
from inventario.models_soporte import AdjuntoSoporte, IncidenciaSoporte
from inventario.soporte_almacenamiento import (
    cupo_almacenamiento,
    obtener_almacenamiento,
    proveedor_carga,
)
from inventario.soporte_imagenes import MAX_CUERPO, MAX_ENTRADA
from inventario.soporte_opciones import (
    ADJUNTOS,
    ADMINISTRAR,
    GESTIONAR,
    PROPIAS,
    Estado,
)
from tests.cliente_web import ClienteWeb

pytestmark = pytest.mark.django_db
NUEVO = reverse("soporte_nuevo")
DATOS = {
    "modulo": "pos",
    "categoria": "sistema",
    "asunto": "Pantalla de prueba",
    "descripcion": "La pantalla tarda en abrir y muestra un mensaje.",
    "impacto": "dificultad",
}


@pytest.fixture
def vendedor(normal_user):
    if not Group.objects.filter(name="Vendedor").exists():
        call_command("crear_grupos_permisos", stdout=StringIO())
    normal_user.groups.add(Group.objects.get(name="Vendedor"))
    return normal_user


@pytest.fixture
def admin(db):
    usuario = User.objects.create_user("soporte_admin")
    usuario.groups.add(Group.objects.get(name="Administrador"))
    return usuario


@pytest.fixture
def local(settings, tmp_path):
    settings.DEBUG = True
    settings.SOPORTE_EN_RENDER = False
    settings.SOPORTE_ADJUNTOS_HABILITADOS = True
    settings.SOPORTE_ADJUNTOS_BACKEND = "local"
    settings.SOPORTE_ADJUNTOS_LOCAL = str(tmp_path / "privado")
    return tmp_path / "privado"


def _datos(client, **valores):
    form = client.get(NUEVO, {"modulo": "pos", "secreto": "no guardar"}).context["form"]
    return {**DATOS, "envio": form["envio"].value(), **valores}


def _enviar(client, datos):
    return client.post(NUEVO, datos, HTTP_ACCEPT="application/json")


def _foto(*, formato="PNG", tamano=(30, 15), color="blue"):
    archivo = BytesIO()
    imagen = Image.new("RGB", tamano, color)
    extras = {}
    if formato == "JPEG":
        exif = imagen.getexif()
        exif[274] = 6
        exif[315] = "Identificación privada"
        extras = {"exif": exif}
    elif formato == "PNG":
        meta = PngImagePlugin.PngInfo()
        meta.add_text("ubicacion", "Texto privado")
        extras = {"pnginfo": meta}
    imagen.save(archivo, formato, **extras)
    extension = {"PNG": "png", "JPEG": "jpeg", "WEBP": "webp"}[formato]
    return SimpleUploadedFile(
        f"nombre-privado.{extension}", archivo.getvalue(), f"image/{extension}"
    )


def _accion(client, url, **datos):
    form = client.get(url).context["form"]
    return client.post(url, {"operacion": form["operacion"].value(), **datos})


def test_texto_idempotente_y_contexto_minimo(client, vendedor, admin, settings):
    settings.SOPORTE_VERSION_STOCKEX = "1.0.0-test"
    client.force_login(vendedor)
    datos = _datos(client, asunto="<b>Descripción</b>")
    respuesta = client.post(
        NUEVO,
        datos,
        HTTP_USER_AGENT="Mozilla Windows Chrome/141.0 texto-confidencial",
        HTTP_REFERER="https://stockex.example/pos/?token=privado",
    )
    assert respuesta.status_code == 302
    assert client.post(NUEVO, datos)["Location"] == respuesta["Location"]
    incidencia = IncidenciaSoporte.objects.get()
    assert incidencia.creador == vendedor
    assert incidencia.estado == Estado.NUEVO
    assert incidencia.contexto == {
        "navegador": "Chrome",
        "sistema": "Windows",
        "ruta": reverse("punto_venta"),
        "version": "1.0.0-test",
    }
    detalle = client.get(respuesta["Location"])
    assert b"&lt;b&gt;" in detalle.content and b"<b>Descripci" not in detalle.content
    assert incidencia.historial.count() == 1
    assert (
        NotificacionUsuario.objects.filter(usuario=admin, tipo="soporte_admin").count()
        == 1
    )


def test_validacion_y_fallo_de_bd_conservan_texto(client, vendedor, monkeypatch):
    client.force_login(vendedor)
    datos = _datos(
        client,
        categoria="inexistente",
        asunto="",
        descripcion="Texto que debe seguir presente",
    )
    invalida = client.post(NUEVO, datos)
    assert invalida.status_code == 422
    assert b"Texto que debe seguir presente" in invalida.content
    assert {"asunto", "categoria"} <= set(invalida.context["form"].errors)
    assert not IncidenciaSoporte.objects.exists()

    def error_bd(*args, **kwargs):
        raise DatabaseError("Información de diagnóstico privada")

    monkeypatch.setattr("inventario.views_soporte.reservar_incidencia", error_bd)
    datos.update(categoria="sistema", asunto="Se cortó la conexión")
    fallo = client.post(NUEVO, datos)
    assert fallo.status_code == 503
    assert b"Texto que debe seguir presente" in fallo.content
    assert b"diagn" not in fallo.content


@pytest.mark.parametrize("formato", ["JPEG", "PNG", "WEBP"])
def test_fotos_validas_sin_metadatos_y_acceso_privado(
    client, vendedor, admin, local, formato
):
    client.force_login(vendedor)
    respuesta = _enviar(client, _datos(client, fotos=[_foto(formato=formato)]))
    assert respuesta.status_code == 200
    incidencia = IncidenciaSoporte.objects.get()
    adjunto = incidencia.adjuntos.get(confirmado=True)
    foto = reverse("soporte_foto", args=[incidencia.pk, adjunto.pk])
    referencia = client.get(foto)
    assert referencia.status_code == 200 and "no-store" in referencia["Cache-Control"]
    assert referencia["X-Content-Type-Options"] == "nosniff"
    assert referencia.content == (local / adjunto.objeto).read_bytes()
    assert "nombre-privado" not in adjunto.objeto
    with Image.open(BytesIO(referencia.content)) as salida:
        assert not salida.getexif()
        assert "ubicacion" not in salida.info
        assert salida.size == ((15, 30) if formato == "JPEG" else (30, 15))
    assert client.get(foto.replace(str(incidencia.pk), str(uuid4()))).status_code == 404
    otro = User.objects.create_user("otro_vendedor")
    otro.groups.add(Group.objects.get(name="Vendedor"))
    client.force_login(otro)
    assert client.get(foto).status_code == 404
    assert client.get(respuesta.json()["url"]).status_code == 404
    client.force_login(admin)
    assert client.get(foto).status_code == 200
    assert (
        client.get(reverse("soporte_detalle_admin", args=[incidencia.pk])).status_code
        == 200
    )


def test_cargas_rechazadas_y_limites(client, vendedor, local):
    client.force_login(vendedor)
    datos = _datos(client)
    cabecera = b"\0" * 4 + (9000).to_bytes(3, "little") + (2).to_bytes(3, "little")
    webp = (
        b"RIFF"
        + (22).to_bytes(4, "little")
        + b"WEBPVP8X"
        + (10).to_bytes(4, "little")
        + cabecera
    )
    for archivos, texto in [
        ([SimpleUploadedFile("lienzo.webp", webp, "image/webp")], "6.000 píxeles"),
        ([SimpleUploadedFile("mal.jpg", b"MZ test", "image/jpeg")], "sin daños"),
        ([SimpleUploadedFile("svg.png", b"<svg/>", "image/png")], "sin daños"),
        ([_foto(tamano=(6001, 1))], "6.000 píxeles"),
        ([_foto(tamano=(4001, 4000))], "16 megapíxeles"),
        (
            [SimpleUploadedFile("peso.jpg", b"0" * (MAX_ENTRADA + 1), "image/jpeg")],
            "5 MiB",
        ),
        ([_foto() for _ in range(4)], "3 imágenes"),
    ]:
        respuesta = _enviar(client, {**datos, "fotos": archivos})
        assert respuesta.status_code == 422
        assert texto in respuesta.json()["mensaje"]
    respuesta = client.generic("POST", NUEVO, CONTENT_LENGTH=str(MAX_CUERPO + 1))
    assert respuesta.status_code == 413
    assert not IncidenciaSoporte.objects.filter(publicada__isnull=False).exists()
    assert not local.exists()


def test_cupo_diario_y_adjuntos_desactivados(client, vendedor):
    client.force_login(vendedor)
    datos = _datos(client)
    respuesta = _enviar(client, {**datos, "fotos": [_foto()]})
    assert respuesta.status_code == 503 and respuesta.json()["sin_fotos"]
    assert _enviar(client, {**datos, "accion": "sin_fotos"}).status_code == 200
    for _ in range(7):
        assert _enviar(client, _datos(client)).status_code == 200
    assert _enviar(client, _datos(client)).status_code == 429
    assert _enviar(client, datos).status_code == 200
    assert IncidenciaSoporte.objects.count() == 8


class SupabaseSimulado:
    def __init__(self):
        self.objetos = {}
        self.llamadas = []
        self.interrumpir_segunda = True
        self.bloquear_lectura = True
        self.bloquear_borrado = False
        self.segunda = None

    def solicitar(self, metodo, url, **opciones):
        assert opciones["allow_redirects"] is False
        assert opciones["headers"]["apikey"] == "sb_secret_simulado"
        prefijo = "https://prueba-soporte.supabase.co/storage/v1/object/"
        assert url.startswith(prefijo)
        ruta = url.removeprefix(prefijo).removeprefix("authenticated/")
        bucket, _, objeto = ruta.partition("/")
        assert bucket == "stockex-soporte"
        self.llamadas.append((metodo, objeto))
        if metodo == "POST":
            assert opciones["headers"]["x-upsert"] == "false"
            if objeto in self.objetos:
                return self._respuesta(400)
            self.objetos[objeto] = opciones["data"]
            if self.interrumpir_segunda and len(self.objetos) == 2:
                self.segunda = objeto
                raise requests.ReadTimeout("detalle privado de transporte")
            return self._respuesta(200)
        if metodo == "GET":
            if objeto == self.segunda and self.bloquear_lectura:
                return self._respuesta(503)
            if objeto in self.objetos:
                return self._respuesta(200, self.objetos[objeto])
            return self._respuesta(404)
        assert metodo == "DELETE"
        if self.bloquear_borrado:
            return self._respuesta(503)
        for clave in opciones["json"]["prefixes"]:
            self.objetos.pop(clave, None)
        return self._respuesta(200)

    @staticmethod
    def _respuesta(status, contenido=b""):
        respuesta = requests.Response()
        respuesta.status_code = status
        respuesta._content = contenido
        respuesta._content_consumed = True
        return respuesta


@pytest.fixture
def supabase(settings, monkeypatch):
    settings.SOPORTE_ADJUNTOS_HABILITADOS = True
    settings.SOPORTE_ADJUNTOS_BACKEND = "supabase"
    settings.SOPORTE_SUPABASE_URL = "https://prueba-soporte.supabase.co"
    settings.SOPORTE_SUPABASE_BUCKET = "stockex-soporte"
    settings.SOPORTE_SUPABASE_CLAVE = "sb_secret_simulado"
    simulado = SupabaseSimulado()
    monkeypatch.setattr(requests, "request", simulado.solicitar)
    return simulado


def test_supabase_perdida_parcial_y_recuperacion(
    client, vendedor, admin, supabase, settings
):
    client.force_login(vendedor)
    datos = _datos(client)
    resultado = _enviar(client, {**datos, "fotos": [_foto(), _foto(color="red")]})
    assert resultado.status_code == 503
    assert resultado.json()["sin_fotos"]
    assert "detalle privado" not in resultado.content.decode()
    incidencia = IncidenciaSoporte.objects.get()
    assert (
        incidencia.publicada is None
        and incidencia.adjuntos.filter(confirmado=True).count() == 1
    )
    assert not NotificacionUsuario.objects.filter(tipo="soporte_admin").exists()
    assert (
        client.get(reverse("soporte_detalle", args=[incidencia.pk])).status_code == 404
    )
    assert (
        _enviar(client, {**datos, "fotos": [_foto(color="green")]}).status_code == 409
    )
    supabase.bloquear_lectura = False
    final = _enviar(client, {**datos, "fotos": [_foto(), _foto(color="red")]})
    assert final.status_code == 200
    assert _enviar(client, datos).json() == final.json()
    assert incidencia.adjuntos.filter(confirmado=True).count() == 2
    assert len(supabase.objetos) == 2
    assert (
        NotificacionUsuario.objects.filter(usuario=admin, tipo="soporte_admin").count()
        == 1
    )
    settings.SOPORTE_ADJUNTOS_HABILITADOS = False
    assert proveedor_carga() is None
    primero = incidencia.adjuntos.order_by("orden").first()
    foto = reverse("soporte_foto", args=[incidencia.pk, primero.pk])
    assert client.get(foto).content == supabase.objetos[primero.objeto]
    supabase.objetos[primero.objeto] = b"distinto"
    assert client.get(foto).status_code == 503


def test_publicar_sin_fotos_y_compensar_en_diferido(client, vendedor, supabase):
    client.force_login(vendedor)
    datos = _datos(client)
    assert (
        _enviar(client, {**datos, "fotos": [_foto(), _foto(color="red")]}).status_code
        == 503
    )
    assert _enviar(client, datos).status_code == 409
    assert _enviar(client, {**datos, "accion": "sin_fotos"}).status_code == 200
    incidencia = IncidenciaSoporte.objects.get()
    foto = reverse("soporte_foto", args=[incidencia.pk, incidencia.adjuntos.first().pk])
    assert client.get(foto).status_code == 404
    call_command("limpiar_adjuntos_soporte", stdout=StringIO())
    assert len(supabase.objetos) == 2
    supabase.bloquear_borrado = True
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("limpiar_adjuntos_soporte", aplicar=True, stdout=StringIO())
    assert incidencia.adjuntos.count() == 2
    supabase.bloquear_borrado = False
    call_command("limpiar_adjuntos_soporte", aplicar=True, stdout=StringIO())
    assert not supabase.objetos and not incidencia.adjuntos.exists()
    assert IncidenciaSoporte.objects.filter(
        pk=incidencia.pk, publicada__isnull=False
    ).exists()


def test_fallo_despues_de_storage_no_pierde_referencias(
    client, vendedor, supabase, monkeypatch
):
    client.force_login(vendedor)
    datos = _datos(client)

    def fallar(*args, **kwargs):
        raise DatabaseError("Fallo simulado antes del commit")

    with monkeypatch.context() as contexto:
        contexto.setattr("inventario.soporte_servicio._notificar_admins", fallar)
        assert _enviar(client, {**datos, "fotos": [_foto()]}).status_code == 503
    adjunto = AdjuntoSoporte.objects.get()
    assert not adjunto.confirmado and adjunto.objeto in supabase.objetos
    assert _enviar(client, {**datos, "fotos": [_foto()]}).status_code == 200
    adjunto.refresh_from_db()
    assert adjunto.confirmado and len(supabase.objetos) == 1


def test_local_no_se_usa_en_produccion(local, settings):
    assert obtener_almacenamiento("local").raiz == local
    settings.SOPORTE_EN_RENDER = True
    assert proveedor_carga() is None
    settings.SOPORTE_EN_RENDER = False
    settings.DEBUG = False
    assert proveedor_carga() is None


def test_historial_respuestas_reapertura_notificaciones_y_filtros(
    client, vendedor, admin
):
    client.force_login(vendedor)
    reporte = _enviar(client, _datos(client)).json()
    propio = reporte["url"]
    mesa = reverse("soporte_detalle_admin", args=[reporte["id"]])
    assert client.get(mesa).status_code == 403
    assert (
        _accion(
            client, propio, texto="Comentario del vendedor", prioridad="critica"
        ).status_code
        == 302
    )
    client.force_login(admin)
    assert (
        _accion(
            client, mesa, texto="¿Desde cuándo?", estado="espera", prioridad="alta"
        ).status_code
        == 302
    )
    incidencia = IncidenciaSoporte.objects.get()
    assert incidencia.estado == "espera" and incidencia.prioridad == "alta"
    client.force_login(vendedor)
    notificaciones = client.get(reverse("obtener_notificaciones_api")).json()
    assert notificaciones["total"] == 1
    assert notificaciones["notificaciones"][0]["url"] == propio
    assert _accion(client, propio, texto="Desde hoy <em>prueba</em>").status_code == 302
    assert b"&lt;em&gt;" in client.get(propio).content
    client.force_login(admin)
    assert _accion(client, mesa, estado="resuelto").status_code == 302
    client.force_login(vendedor)
    datos = {
        "operacion": client.get(propio).context["form"]["operacion"].value(),
        "accion": "reabrir",
        "texto": "Volvió a pasar",
    }
    assert client.post(propio, datos).status_code == 302
    assert client.post(propio, datos).status_code == 302
    cliente_admin = ClienteWeb()
    cliente_admin.force_login(admin)
    assert (
        _accion(
            cliente_admin,
            mesa,
            texto="Se necesita otra prueba",
            rechazar_reapertura="on",
        ).status_code
        == 302
    )
    assert (
        _accion(
            client, propio, accion="reabrir", texto="La prueba fue repetida"
        ).status_code
        == 302
    )
    assert _accion(cliente_admin, mesa, estado="revision").status_code == 302
    assert _accion(cliente_admin, mesa, estado="cerrado").status_code == 422
    assert _accion(cliente_admin, mesa, estado="resuelto").status_code == 302
    assert _accion(cliente_admin, mesa, estado="cerrado").status_code == 302
    assert not IncidenciaSoporte.objects.get().reapertura_pendiente
    assert incidencia.historial.filter(tipo="reapertura").count() == 2
    assert incidencia.historial.filter(tipo="no_reabrir").count() == 1
    assert (
        NotificacionUsuario.objects.filter(usuario=admin, tipo="soporte_admin").count()
        == 5
    )
    filtros = {
        "estado": "cerrado",
        "categoria": "sistema",
        "prioridad": "alta",
        "modulo": "pos",
        "vendedor": vendedor.username,
        "q": reporte["id"],
    }
    lista = cliente_admin.get(reverse("soporte_admin"), filtros)
    assert [r.pk for r in lista.context["pagina"]] == [incidencia.pk]
    filtros["desde"] = "2099-01-01"
    assert not list(
        cliente_admin.get(reverse("soporte_admin"), filtros).context["pagina"]
    )


def test_permisos_revocados_csrf_y_sesiones(client, vendedor, admin, local, settings):
    client.force_login(vendedor)
    datos = _datos(client, fotos=[_foto()])
    inseguro = ClienteWeb(enforce_csrf_checks=True)
    inseguro.force_login(vendedor)
    assert _enviar(inseguro, datos).status_code == 403
    resultado = _enviar(client, {**datos, "fotos": [_foto()]}).json()
    clave = IncidenciaSoporte.objects.get().adjuntos.get().pk
    foto = reverse("soporte_foto", args=[resultado["id"], clave])
    cliente_admin = ClienteWeb()
    cliente_admin.force_login(admin)
    sin_cookie = ClienteWeb()
    assert (
        sin_cookie.get(
            foto, HTTP_X_STOCKEX_TAB="obsoleta", HTTP_SEC_FETCH_MODE="same-origin"
        ).status_code
        == 302
    )
    settings.STOCKEX_WEB_BOOT_ID = "reinicio-de-prueba"
    assert client.get(foto, HTTP_SEC_FETCH_MODE="same-origin").status_code == 302
    client.force_login(vendedor)
    grupo = Group.objects.get(name="Vendedor")
    grupo.permissions.remove(Permission.objects.get(codename=ADJUNTOS))
    assert client.get(foto).status_code == 403
    grupo.permissions.remove(Permission.objects.get(codename=PROPIAS))
    assert client.get(resultado["url"]).status_code == 403
    grupo_admin = Group.objects.get(name="Administrador")
    grupo_admin.permissions.remove(Permission.objects.get(codename=GESTIONAR))
    cliente_admin.force_login(admin)
    mesa = reverse("soporte_detalle_admin", args=[resultado["id"]])
    assert _accion(cliente_admin, mesa, estado="resuelto").status_code == 403
    assert _accion(cliente_admin, mesa, texto="Respuesta autorizada").status_code == 302
    grupo_admin.permissions.remove(Permission.objects.get(codename=ADMINISTRAR))
    assert cliente_admin.get(mesa).status_code == 403
    assert cliente_admin.get(reverse("obtener_notificaciones_api")).json()["total"] == 0


def test_listado_acotado_y_limpieza_de_borrador_vencido(client, vendedor, admin, local):
    client.force_login(vendedor)
    assert _enviar(client, _datos(client, fotos=[_foto()])).status_code == 200
    una = IncidenciaSoporte.objects.get()
    ahora = timezone.now()
    IncidenciaSoporte.objects.bulk_create(
        [
            IncidenciaSoporte(
                clave_envio=uuid4(), creador=vendedor, publicada=ahora, **DATOS
            )
            for _ in range(22)
        ]
    )
    borrador = IncidenciaSoporte.objects.create(
        clave_envio=uuid4(), creador=vendedor, **DATOS
    )
    IncidenciaSoporte.objects.filter(pk=borrador.pk).update(
        creada=ahora - timedelta(days=9)
    )
    client.force_login(admin)
    with CaptureQueriesContext(connection) as consultas:
        lista = client.get(reverse("soporte_admin"))
    assert len(list(lista.context["pagina"])) == 20
    assert (
        len(list(client.get(reverse("soporte_admin"), {"page": 2}).context["pagina"]))
        == 3
    )
    assert not any("adjuntosoporte" in q["sql"].lower() for q in consultas)
    assert b"/ayuda/foto/" not in lista.content
    call_command("limpiar_adjuntos_soporte", aplicar=True, stdout=StringIO())
    assert not IncidenciaSoporte.objects.filter(pk=borrador.pk).exists()
    assert una.adjuntos.exists()


@pytest.mark.django_db(transaction=True)
def test_doble_pulsacion_concurrente_en_postgresql(vendedor, admin):
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL usa bloqueos por fila.")
    barrera = Barrier(2)
    inicial = ClienteWeb()
    inicial.force_login(vendedor)
    datos = _datos(inicial)

    def enviar():
        close_old_connections()
        try:
            cliente = ClienteWeb()
            cliente.force_login(User.objects.get(pk=vendedor.pk))
            barrera.wait(timeout=10)
            respuesta = _enviar(cliente, datos)
            assert respuesta.status_code == 200
            return respuesta.json()["id"]
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        uno, dos = [ejecutor.submit(enviar) for _ in range(2)]
        assert uno.result(timeout=15) == dos.result(timeout=15)
    assert IncidenciaSoporte.objects.count() == 1
    assert (
        NotificacionUsuario.objects.filter(usuario=admin, tipo="soporte_admin").count()
        == 1
    )


def test_cupo_storage_y_pos_sin_espera(client, vendedor, supabase):
    client.force_login(vendedor)
    datos = _datos(client)
    with ExitStack() as contextos:
        for _ in range(3):
            contextos.enter_context(cupo_almacenamiento("supabase"))
        fallo = _enviar(client, {**datos, "fotos": [_foto()]})
        assert fallo.status_code == 503 and "ocupada" in fallo.json()["mensaje"]
        assert client.get(reverse("punto_venta")).status_code == 200
        assert _enviar(client, {**datos, "accion": "sin_fotos"}).status_code == 200
        assert not supabase.llamadas


def test_arranque_gunicorn_reserva_hilos_para_operaciones(monkeypatch):
    from control_stock import arranque_web

    llamadas = []
    monkeypatch.setenv("STOCKEX_WEB_BOOT_ID", "arranque-de-prueba")
    monkeypatch.setattr(arranque_web.sys, "argv", ["arranque_web", "--workers", "1"])
    monkeypatch.setattr(arranque_web.os, "execvp", lambda *args: llamadas.append(args))
    monkeypatch.delenv("SOPORTE_SUPABASE_URL", raising=False)
    arranque_web.main()
    monkeypatch.setenv("SOPORTE_SUPABASE_URL", "https://prueba.supabase.co")
    arranque_web.main()
    assert llamadas[0][1] == [
        "gunicorn",
        "--workers",
        "1",
        "control_stock.wsgi:application",
    ]
    assert llamadas[1][1] == [
        "gunicorn",
        "--threads",
        "5",
        "--workers",
        "1",
        "control_stock.wsgi:application",
    ]
