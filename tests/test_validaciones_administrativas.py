import pytest
from django.urls import reverse

from inventario.models import Categoria, Cliente, Producto

pytestmark = pytest.mark.django_db


def datos_alta(client, usuario, **campos):
    return {
        "cuenta_alta": str(usuario.pk),
        "clave_alta": client.get(reverse("crear_cliente")).context["clave_alta"],
        "nombre": "Cliente sintético",
        **campos,
    }


def test_alta_rut_invalido_conserva_datos_y_reintenta(client, admin_user):
    client.force_login(admin_user)
    url = reverse("crear_cliente")
    datos = datos_alta(client, admin_user, rut="12.345.678-0", telefono="911112222")
    respuesta = client.post(url, datos)
    assert 'id="alta-rut-error"' in respuesta.content.decode()
    assert "dígito verificador" in respuesta.context["error_campo"]["rut"]
    assert respuesta.context["datos"]["telefono"] == "911112222"
    assert not Cliente.objects.exists()

    datos["rut"] = "1.000.005-k"
    primera = client.post(url, datos)
    assert primera.status_code == 302
    assert client.post(url, datos)["Location"] == primera["Location"]
    ficha = Cliente.objects.get()
    assert ficha.rut == ficha.rut_busqueda == "1000005-K"
    respuesta = client.post(url, {**datos, "nombre": "Otros datos"})
    assert not respuesta.context["error_campo"]
    assert Cliente.objects.get().nombre == "Cliente sintético"


def test_rut_duplicado_en_formatos_equivalentes_y_homonimos(client, admin_user):
    antigua = Cliente.objects.create(nombre="Nombre similar", rut="12.345.678-5")
    client.force_login(admin_user)
    url = reverse("crear_cliente")
    datos = datos_alta(
        client, admin_user, rut="  12345678-5  ", nombre="Nombre similar"
    )
    respuesta = client.post(url, datos)
    assert "ya está registrado" in respuesta.context["error_campo"]["rut"]
    assert Cliente.objects.get().pk == antigua.pk
    assert client.post(url, {**datos, "rut": "  "}).status_code == 302
    assert (
        client.post(
            url, datos_alta(client, admin_user, nombre="Nombre similar")
        ).status_code
        == 302
    )
    assert (
        Cliente.objects.filter(nombre="Nombre similar", rut__isnull=True).count() == 2
    )


def test_alta_html_requiere_la_clave_y_la_cuenta_del_formulario(client, admin_user):
    client.force_login(admin_user)
    url = reverse("crear_cliente")
    datos = datos_alta(client, admin_user)
    assert client.post(url, {"nombre": datos["nombre"]})["Location"] == url
    otro = type(admin_user).objects.create_superuser(username="admin-sintetico-2")
    client.force_login(otro)
    assert client.post(url, datos)["Location"] == url
    assert not Cliente.objects.exists()


def test_edicion_rut_rechaza_error_y_conserva_dato_historico(client, admin_user):
    ficha = Cliente.objects.create(nombre="Histórica", rut="12.345.678-9")
    client.force_login(admin_user)
    url = reverse("editar_cliente", args=[ficha.pk])
    datos = {"nombre": "Nombre corregido", "telefono": "911112234", "activo": "on"}
    respuesta = client.post(url, {**datos, "rut": "12.345.678-0"})
    assert "dígito verificador" in respuesta.context["errores"]["rut"][0]
    assert respuesta.context["cliente"].telefono == "911112234"
    ficha.refresh_from_db()
    assert ficha.nombre == "Histórica"
    assert client.post(url, {**datos, "rut": ficha.rut}).status_code == 302
    ficha.refresh_from_db()
    assert ficha.rut == "12.345.678-9"
    assert client.post(url, {**datos, "rut": "12.345.678-5"}).status_code == 302
    ficha.refresh_from_db()
    assert ficha.rut == "12345678-5"


def test_django_admin_valida_rut_y_respeta_su_caracter_opcional(client, admin_user):
    client.force_login(admin_user)
    url = reverse("admin:inventario_cliente_add")
    datos = {
        "nombre": "Ficha desde Admin",
        "tipo_cliente": "natural",
        "limite_credito": "0",
    }
    respuesta = client.post(url, {**datos, "rut": "12.345.678-0"})
    assert "dígito verificador" in respuesta.context["adminform"].form.errors["rut"][0]
    assert not Cliente.objects.exists()
    assert client.post(url, datos).status_code == 302
    assert Cliente.objects.get().rut is None


def test_limite_credito_invalido_aparece_en_su_campo(client, admin_user):
    client.force_login(admin_user)
    ficha = Cliente.objects.create(nombre="Nombre original")
    url = reverse("editar_cliente", args=[ficha.pk])
    respuesta = client.post(url, {"nombre": "Nombre editado", "limite_credito": "1.5"})
    assert "limite_credito" in respuesta.context["errores"]
    assert respuesta.context["cliente"].nombre == "Nombre editado"
    ficha.refresh_from_db()
    assert ficha.nombre == "Nombre original" and ficha.limite_credito == 0


def test_producto_muestra_los_dos_errores_de_precio(client, admin_user):
    client.force_login(admin_user)
    respuesta = client.post(
        reverse("agregar_producto"),
        {
            "nombre": "Producto sintético",
            "precio": 1000,
            "precio_compra": 2000,
            "precio_promo": 1000,
            "stock": 0,
            "stock_minimo": 0,
        },
    )
    form = respuesta.context["form"]
    assert set(form.errors) == {"precio_compra", "precio_promo"}
    assert form["nombre"].value() == "Producto sintético"
    assert not Producto.objects.exists()


def test_categoria_rechaza_color_e_identificador_invalidos(client, admin_user):
    client.force_login(admin_user)
    url = reverse("gestionar_categorias")
    respuesta = client.post(url, {"nombre": "Categoría sintética", "color": "inválid"})
    assert "color" in respuesta.context["form"].errors
    assert respuesta.context["form"]["nombre"].value() == "Categoría sintética"
    for datos in (
        {"eliminar": "1"},
        {"categoria_id": "inválido"},
        {"categoria_id": "9" * 40},
    ):
        assert client.post(url, datos).status_code == 400
    assert not Categoria.objects.exists()
