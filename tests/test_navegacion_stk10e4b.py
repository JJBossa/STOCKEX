from django.contrib.auth.models import Group, Permission
from django.urls import reverse

import pytest

from inventario.models import NotificacionUsuario, Producto
from tests.cliente_web import ClienteWeb

pytestmark = pytest.mark.django_db
API = reverse("obtener_notificaciones_api")


@pytest.mark.parametrize("idioma", ("en", "pt", "en-US"))
def test_espanol_unico_e_idiomas_anteriores_ignorados(client, normal_user, idioma):
    normal_user.groups.add(Group.objects.get(name="Vendedor"))
    client.force_login(normal_user)
    sesion = client.session
    sesion["language"] = sesion["django_language"] = idioma
    sesion.save()
    client.cookies["django_language"] = idioma
    respuesta = client.get(reverse("inicio"), HTTP_ACCEPT_LANGUAGE=f"{idioma},en;q=0.9")
    assert respuesta.headers["Content-Language"] == "es"
    assert b'<html lang="es"' in respuesta.content
    assert respuesta.context["current_language"] == "es"
    assert respuesta.context["rol_navegacion"] == "Vendedor"
    assert b"stockex-idioma" not in respuesta.content
    assert b"btn-alto-contraste" not in respuesta.content
    for ruta in ("/cambiar-idioma/", "/i18n/setlang/"):
        assert client.get(ruta, {"idioma": idioma}).status_code == 404
        assert (
            client.post(ruta, {"idioma": idioma, "language": idioma}).status_code == 404
        )


def test_panel_reciente_privado_contador_y_revocacion(client, normal_user, admin_user):
    grupo = Group.objects.get(name="Vendedor")
    normal_user.groups.add(grupo)
    client.force_login(normal_user)
    assert client.get(API, {"vista": "contador"}).json() == {"total": 0}
    entradas = NotificacionUsuario.objects.bulk_create(
        [
            NotificacionUsuario(
                usuario=normal_user, tipo="info", titulo=f"Aviso {i}", mensaje="Privado"
            )
            for i in range(101)
        ]
    )
    leida = NotificacionUsuario.objects.create(
        usuario=normal_user,
        tipo="info",
        titulo="Ya leída",
        leida=True,
        mensaje="Privado",
    )
    soporte = NotificacionUsuario.objects.create(
        usuario=normal_user,
        tipo="soporte_propio",
        titulo="Asunto reservado",
        mensaje="Privado",
        url_relacionada="/ayuda/mis-reportes/",
    )
    externa = NotificacionUsuario.objects.create(
        usuario=normal_user,
        tipo="info",
        titulo="<b>Texto</b>",
        mensaje="Privado",
        url_relacionada="/\\sitio-externo.invalid",
    )
    NotificacionUsuario.objects.create(
        usuario=admin_user,
        tipo="info",
        titulo="Aviso ajeno",
        mensaje="Privado",
    )
    respuesta = client.get(API, {"vista": "panel"})
    assert "no-store" in respuesta.headers["Cache-Control"]
    datos = respuesta.json()
    assert datos["total"] == 103
    assert [n["id"] for n in datos["notificaciones"]] == [
        externa.pk,
        soporte.pk,
        leida.pk,
        entradas[-1].pk,
        entradas[-2].pk,
    ]
    assert datos["notificaciones"][0]["url"] == ""
    assert datos["notificaciones"][1]["url"] == "/ayuda/mis-reportes/"
    assert datos["notificaciones"][2]["leida"]
    assert (
        b"Asunto reservado" not in respuesta.content
        and b"Privado" not in respuesta.content
    )
    assert (
        NotificacionUsuario.objects.filter(usuario=normal_user, leida=True).count() == 1
    )
    grupo.permissions.remove(
        Permission.objects.get(codename="consultar_incidencias_propias")
    )
    datos = client.get(API, {"vista": "panel"}).json()
    assert datos["total"] == 102
    assert soporte.pk not in {n["id"] for n in datos["notificaciones"]}
    assert (
        client.post(reverse("marcar_notificacion_leida", args=[soporte.pk])).status_code
        == 404
    )
    assert client.post(reverse("marcar_todas_leidas")).json()["total"] == 0
    assert client.get(API, {"vista": "contador"}).json() == {"total": 0}


def test_destino_de_avisos_historicos_es_consistente_en_las_tres_vistas(
    client, admin_user
):
    admin_user.is_superuser = True
    admin_user.save(update_fields=["is_superuser"])
    client.force_login(admin_user)
    producto = Producto.objects.create(nombre="Producto sintético", precio=500)
    rutas = {
        "stock_bajo": reverse("detalle_producto", args=[producto.pk]),
        "cuenta_vencida": "/cuentas-cobrar/",
        "orden_pendiente": "/compras/",
        "soporte_admin": "/ayuda/mesa/",
        "soporte_propio": "/ayuda/mis-reportes/",
    }
    for tipo, ruta in rutas.items():
        NotificacionUsuario.objects.create(
            usuario=admin_user, tipo=tipo, titulo=tipo, url_relacionada=ruta
        )
    urls_invalidas = (
        "",
        "https://externo.invalid/",
        "//externo.invalid/",
        "/%2fexterno.invalid/",
        "/login/",
        "/ruta-sin-destino/",
        "/producto/999999/",
    )
    for url in urls_invalidas:
        NotificacionUsuario.objects.create(
            usuario=admin_user,
            tipo="info",
            titulo="Aviso sin destino",
            url_relacionada=url,
        )
    centro = client.get(reverse("centro_notificaciones"))
    assert centro.status_code == 200
    assert centro.content.count(b'/ver/" class="btn btn-sm btn-primary"') == len(
        urls_invalidas
    )
    for ruta in rutas.values():
        assert f'href="{ruta}?aviso_abierto='.encode() in centro.content
    for parametros in ({}, {"vista": "panel"}):
        avisos = client.get(API, parametros).json()
        assert avisos["total"] == len(rutas) + len(urls_invalidas)
        assert all(
            aviso["url"] == ""
            for aviso in avisos["notificaciones"]
            if aviso["titulo"] == "Aviso sin destino"
        )


def test_api_exige_sesion_y_solo_lectura(client, admin_user):
    assert client.get(API, {"vista": "panel"}).status_code == 302
    client.force_login(admin_user)
    assert client.post(API + "?vista=panel").status_code == 405
    respuesta = client.get(
        API,
        {"vista": "panel"},
        HTTP_X_STOCKEX_TAB="obsoleta",
        HTTP_SEC_FETCH_MODE="cors",
    )
    assert respuesta.status_code == 200


@pytest.mark.parametrize(
    "perfil,destino",
    [("Administrador", "soporte_admin"), ("Vendedor", "soporte_propios")],
)
def test_apertura_autorizada_identifica_lectura_sin_escribir(
    client, normal_user, admin_user, perfil, destino
):
    usuario = admin_user if perfil == "Administrador" else normal_user
    usuario.groups.add(Group.objects.get(name=perfil))
    privado = NotificacionUsuario.objects.create(
        usuario=usuario,
        tipo="info",
        titulo="Mensaje privado",
        mensaje="Solo el titular",
    )
    aviso = NotificacionUsuario.objects.create(
        usuario=usuario,
        tipo="info",
        titulo="Abrir soporte",
        url_relacionada=reverse(destino) + "?estado=abierto",
    )
    client = ClienteWeb(enforce_csrf_checks=True)
    client.force_login(usuario)
    api = client.get(API, {"vista": "panel"})
    assert api.json()["total"] == 2
    enlaces = {n["id"]: n["enlace"] for n in api.json()["notificaciones"]}
    centro = client.get(reverse("centro_notificaciones"))
    marcador = b'<meta name="stockex-notificacion-abierta" content='
    assert marcador not in centro.content
    lectura = reverse("marcar_notificacion_leida", args=[aviso.pk])
    apertura = client.get(enlaces[aviso.pk])
    assert apertura.status_code == 200
    assert marcador + f'"{lectura}"'.encode() in apertura.content
    assert (
        marcador
        not in client.get(reverse("inicio"), {"aviso_abierto": aviso.pk}).content
    )
    assert (
        marcador
        not in client.get(reverse(destino), {"aviso_abierto": aviso.pk}).content
    )
    assert client.get(API, {"vista": "contador"}).json() == {"total": 2}
    assert client.get(lectura).status_code == 405
    assert client.post(lectura).status_code == 403
    csrf = client.cookies["csrftoken"].value
    for _ in range(2):
        assert client.post(lectura, HTTP_X_CSRFTOKEN=csrf).json() == {
            "success": True,
            "total": 1,
        }
    assert marcador not in client.get(enlaces[aviso.pk]).content
    detalle = client.get(enlaces[privado.pk])
    assert b"Solo el titular" in detalle.content
    assert marcador in detalle.content
    assert not NotificacionUsuario.objects.get(pk=privado.pk).leida

    ajeno = normal_user if usuario == admin_user else admin_user
    client.force_login(ajeno)
    assert client.get(enlaces[privado.pk]).status_code == 404
    client.get(reverse("inicio"))
    assert (
        client.post(
            lectura, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value
        ).status_code
        == 404
    )


def test_destino_rechazado_no_identifica_apertura(client, normal_user):
    normal_user.groups.add(Group.objects.get(name="Vendedor"))
    aviso = NotificacionUsuario.objects.create(
        usuario=normal_user,
        tipo="info",
        titulo="Aviso",
        url_relacionada=reverse("soporte_admin"),
    )
    client.force_login(normal_user)
    respuesta = client.get(reverse("soporte_admin"), {"aviso_abierto": aviso.pk})
    assert respuesta.status_code == 403
    assert (
        b'<meta name="stockex-notificacion-abierta" content=' not in respuesta.content
    )
    assert not NotificacionUsuario.objects.get(pk=aviso.pk).leida
