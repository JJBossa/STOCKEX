from datetime import timedelta
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from django.utils import timezone

from inventario.caja import abrir_caja
from inventario.historial_ventas import limites_periodo
from inventario.models import PreferenciasOperativas, Producto, Venta

pytestmark = pytest.mark.django_db
CLAVE = "Prueba-local-STK09B1!"


def otorgar(usuario, *codigos):
    usuario.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="inventario", codename__in=codigos
        )
    )


@pytest.fixture
def vendedor(django_user_model):
    usuario = django_user_model.objects.create_user(
        username="vendedor-sintetico", first_name="Nombre sintético", password=CLAVE
    )
    otorgar(usuario, "registrar_venta", "view_venta", "view_producto")
    return usuario


def entrar(client, usuario, **datos):
    return client.post(
        reverse("login"), {"username": usuario.username, "password": CLAVE, **datos}
    )


def venta(
    usuario, numero, fecha, *, total=1200, cancelada=False, metodo_pago="efectivo"
):
    registro = Venta.objects.create(
        numero_venta=numero,
        usuario=usuario,
        total=total,
        cancelada=cancelada,
        metodo_pago=metodo_pago,
    )
    Venta.objects.filter(pk=registro.pk).update(fecha=fecha)
    return registro


def test_inicio_operativo_aisla_ventas_y_respeta_dia_chileno(
    client, vendedor, normal_user, admin_user
):
    fecha, _ = limites_periodo("hoy")
    venta(vendedor, "OTRO-DIA", fecha - timedelta(seconds=1), total=500)
    for i in range(6):
        venta(vendedor, f"PROPIA-{i}", fecha + timedelta(minutes=i))
    venta(
        vendedor,
        "PROPIA-ANULADA",
        fecha + timedelta(hours=1),
        total=4000,
        cancelada=True,
    )
    venta(normal_user, "DE-OTRO-VENDEDOR", fecha, total=5000)

    client.force_login(vendedor)
    respuesta = client.get(reverse("inicio"))
    contenido = respuesta.content.decode()
    assert "Hola, Nombre sintético" in contenido
    assert "Caja cerrada" in contenido and "Solicita al responsable" in contenido
    assert ">Abrir caja</a>" not in contenido
    assert "DE-OTRO-VENDEDOR" not in contenido
    assert "Stock Bajo" not in contenido and "Mostrando" not in contenido
    assert (
        'id="productos"' in contenido and contenido.count('id="catalogo-consulta"') == 1
    )
    resumen = respuesta.context["resumen"]
    assert (resumen.total_vigente, resumen.cantidad_vigente) == (7200, 6)
    assert [v.numero_venta for v in respuesta.context["ultimas_ventas"]] == [
        "PROPIA-ANULADA",
        "PROPIA-5",
        "PROPIA-4",
        "PROPIA-3",
        "PROPIA-2",
    ]

    abrir_caja(admin_user, str(uuid4()), {"efectivo_inicial": 0})
    assert "Caja cerrada" in client.get(reverse("inicio")).content.decode()
    otorgar(vendedor, "abrir_caja")
    abrir_caja(vendedor, str(uuid4()), {"efectivo_inicial": 0})
    assert "Caja abierta" in client.get(reverse("inicio")).content.decode()


def test_inicio_delega_solo_operaciones_autorizadas(client, normal_user):
    otorgar(normal_user, "abrir_caja")
    client.force_login(normal_user)
    respuesta = client.get(reverse("inicio"))
    contenido = respuesta.content.decode()
    assert ">Abrir caja</a>" in contenido
    assert "catalogo-consulta" not in contenido
    assert "Mis ventas de hoy" not in contenido
    assert 'data-stockex-section="ventas"' not in contenido
    assert 'data-stockex-section="pos"' not in contenido


def test_catalogo_independiente_consulta_datos_operativos(
    client, vendedor, normal_user, producto
):
    producto.stock = 0
    producto.save(update_fields=["stock"])
    inactivo = Producto.objects.create(nombre="Oculto", precio=7, activo=False)
    ficha = reverse("consultar_producto", args=[producto.pk])

    client.force_login(normal_user)
    assert client.get(reverse("productos")).status_code == 403
    assert client.get(ficha).status_code == 403
    client.force_login(vendedor)
    respuesta = client.get(reverse("productos"))
    assert respuesta.status_code == 200
    assert "data-catalogo-tabla" in respuesta.content.decode()
    alternativa = client.get(reverse("productos"), {"vista": "lista"}).content.decode()
    assert producto.nombre in alternativa and "Oculto" not in alternativa
    contenido_ficha = client.get(ficha).content.decode()
    assert all(
        campo in contenido_ficha for campo in (producto.nombre, producto.sku, "$10.000")
    )
    assert "Precio de Compra" not in contenido_ficha and "$5.000" not in contenido_ficha
    assert (
        client.get(reverse("consultar_producto", args=[inactivo.pk])).status_code == 404
    )
    assert (
        client.get(reverse("detalle_producto", args=[producto.pk])).status_code == 200
    )


def test_historial_oculta_mixto_si_no_aplica(client, vendedor):
    client.force_login(vendedor)
    ruta = reverse("listar_ventas")
    assert "<dt>Mixto</dt>" not in client.get(ruta).content.decode()
    venta(vendedor, "HISTORICA-MIXTA", timezone.now(), metodo_pago="mixto")
    assert "<dt>Mixto</dt>" in client.get(ruta).content.decode()


@pytest.mark.parametrize(
    "pantalla", ["inicio", "punto_venta", "productos", "listar_ventas"]
)
def test_pantalla_individual_y_ajustes_limitados(
    client, vendedor, admin_user, pantalla
):
    grupo = list(vendedor.groups.all())
    password = vendedor.password
    client.force_login(admin_user)
    respuesta = client.post(
        reverse("editar_usuario", args=[vendedor.pk]),
        {
            "accion": "personalizacion",
            "pantalla_inicial": pantalla,
            "loader_habilitado": "on",
            "mensaje_bienvenida": "Buenas tardes",
            "is_superuser": "on",
            "password": "no corresponde a este formulario",
        },
    )
    assert respuesta.status_code == 302
    vendedor.refresh_from_db()
    assert vendedor.preferencias_operativas.pantalla_inicial == pantalla
    assert vendedor.password == password and list(vendedor.groups.all()) == grupo
    assert not vendedor.is_superuser and vendedor.is_active
    client.logout()
    assert entrar(client, vendedor).url == reverse(pantalla)


def test_preferencias_no_autorizadas_por_permiso_o_longitud(
    client, vendedor, normal_user, admin_user
):
    ruta = reverse("editar_usuario", args=[normal_user.pk])
    datos = {
        "accion": "personalizacion",
        "pantalla_inicial": "punto_venta",
        "mensaje_bienvenida": "x" * 141,
    }
    client.force_login(vendedor)
    assert client.post(ruta, datos).status_code == 403
    client.force_login(admin_user)
    respuesta = client.post(ruta, datos)
    assert set(respuesta.context["personalizacion"].errors) == {
        "pantalla_inicial",
        "mensaje_bienvenida",
    }
    assert not PreferenciasOperativas.objects.filter(usuario=normal_user).exists()


def test_revocar_acceso_y_edicion_regular_conservan_preferencias(
    client, vendedor, admin_user
):
    PreferenciasOperativas.objects.create(
        usuario=vendedor, pantalla_inicial="punto_venta"
    )
    vendedor.user_permissions.remove(
        Permission.objects.get(
            content_type__app_label="inventario", codename="registrar_venta"
        )
    )
    client.force_login(admin_user)
    ruta = reverse("editar_usuario", args=[vendedor.pk])
    assert (
        client.post(
            ruta, {"username": vendedor.username, "is_active": "on"}
        ).status_code
        == 302
    )
    assert (
        PreferenciasOperativas.objects.get(usuario=vendedor).pantalla_inicial
        == "punto_venta"
    )
    client.logout()
    assert entrar(client, vendedor).url == "/"


@pytest.mark.parametrize(
    ("siguiente", "esperado"),
    [
        ("/ventas/?periodo=ayer", "/ventas/?periodo=ayer"),
        ("http://testserver/productos/#referencia", "/productos/#referencia"),
        ("/caja/", "/"),
        ("/usuarios/", "/"),
        ("/logout/", "/"),
        ("https://ejemplo.invalid/pos/", "/"),
        ("//ejemplo.invalid/pos/", "/"),
        ("/\\ejemplo.invalid/pos/", "/"),
    ],
)
def test_next_seguro_y_autorizado(client, vendedor, siguiente, esperado):
    assert entrar(client, vendedor, next=siguiente).url == esperado


def test_detalle_de_venta_ajena_no_es_destino_autorizado(client, vendedor, normal_user):
    ajena = venta(normal_user, "AJENA", timezone.now())
    assert (
        entrar(client, vendedor, next=reverse("detalle_venta", args=[ajena.pk])).url
        == "/"
    )


def test_loader_aislado_despues_de_autenticar_y_escapa_mensaje(
    client, vendedor, django_user_model
):
    otra = django_user_model.objects.create_user(
        username="otra-cuenta-sintetica", password=CLAVE
    )
    PreferenciasOperativas.objects.create(
        usuario=vendedor,
        pantalla_inicial="productos",
        loader_habilitado=True,
        mensaje_bienvenida="<em>¡Hola!</em>",
    )
    assert b"stockex-bienvenida-entrada" not in client.get(reverse("login")).content
    assert entrar(client, vendedor).url == "/productos/"
    bienvenida = client.get("/productos/").content.decode()
    assert 'id="stockex-bienvenida"' in bienvenida
    assert (
        "&lt;em&gt;¡Hola!&lt;/em&gt;" in bienvenida
        and "<em>¡Hola!</em>" not in bienvenida
    )
    assert 'id="stockex-bienvenida"' not in client.get("/productos/").content.decode()
    client.logout()
    assert entrar(client, otra).url == "/"
    assert b"bienvenida.css" not in client.get("/").content
    assert not PreferenciasOperativas.objects.filter(usuario=otra).exists()


def test_edicion_loader_solo_persiste_diseno_autorizado(client, vendedor, admin_user):
    client.force_login(admin_user)
    respuesta = client.post(
        reverse("editar_usuario", args=[vendedor.pk]),
        {
            "accion": "personalizacion",
            "pantalla_inicial": "inicio",
            "mensaje_bienvenida": "Un saludo",
            "tipo_loader": "gif",
            "recurso": "https://externo.invalid/inexistente.gif",
        },
    )
    assert respuesta.status_code == 302
    assert not PreferenciasOperativas.objects.get(usuario=vendedor).loader_habilitado
    client.logout()
    assert entrar(client, vendedor).url == "/"
    assert b"externo.invalid" not in client.get("/").content


@pytest.mark.django_db(transaction=True)
def test_migracion_aditiva_conserva_cuenta_y_aplica_predeterminados(
    client, django_user_model
):
    anterior = [("inventario", "0024_correos_cierre_caja")]
    ejecutor = MigrationExecutor(connection)
    final = ejecutor.loader.graph.leaf_nodes()
    ejecutor.migrate(anterior)
    try:
        usuario = django_user_model.objects.create_user(
            username="previo-sintetico", password=CLAVE
        )
    finally:
        MigrationExecutor(connection).migrate(final)
    assert usuario.is_active and usuario.check_password(CLAVE)
    assert not PreferenciasOperativas.objects.filter(usuario=usuario).exists()
    assert entrar(client, usuario).url == "/"
    assert b"bienvenida.css" not in client.get("/").content
