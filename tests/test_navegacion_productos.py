import pytest
from django.urls import reverse

from inventario.models import Producto


@pytest.mark.parametrize(
    "parametros",
    [
        {"pagina": "-1", "q": "Bebidas"},
        {"codigo": "otro", "q": "Bebidas"},
        {"categoria": "Inexistente", "q": "Bebidas"},
        {"q": "x" * 201},
        {"origen": "https://example.invalid/", "next": "//example.invalid/"},
    ],
)
def test_edicion_con_contexto_invalido_vuelve_a_productos(
    client, admin_user, producto, parametros
):
    client.force_login(admin_user)
    url = reverse("editar_producto", args=[producto.pk], query=parametros)

    formulario = client.get(url)
    assert formulario.context["url_cancelar"] == reverse("productos")
    assert formulario.context["url_productos"] == reverse("productos")

    respuesta = client.post(
        url,
        {
            "nombre": producto.nombre,
            "sku": producto.sku,
            "precio": producto.precio,
            "stock": producto.stock,
            "stock_minimo": producto.stock_minimo,
            "activo": "on",
            "codigo_barras": "STK-REGRESION",
            "next": "https://example.invalid/",
        },
        follow=True,
    )
    assert respuesta.redirect_chain == [(reverse("productos"), 302)]
    assert "Producto actualizado correctamente" in respuesta.content.decode()
    producto.refresh_from_db()
    assert producto.codigo_barras == "STK-REGRESION"


def test_alta_vuelve_a_productos_con_contexto_y_un_solo_producto(
    client, admin_user, categoria
):
    client.force_login(admin_user)
    listado = {"q": "Bebida fría", "categoria": categoria.nombre, "codigo": "sin"}
    url = reverse("agregar_producto", query=listado)
    datos = {
        "nombre": "Bebida fría nueva",
        "precio": 1500,
        "stock": 0,
        "stock_minimo": 0,
    }

    error = client.post(url, {**datos, "precio": -1})
    assert error.status_code == 200
    assert error.context["form"].errors["precio"]
    assert error.context["form"]["nombre"].value() == datos["nombre"]

    resultado = client.post(url, datos, follow=True)
    destino = reverse("productos", query=listado)
    assert resultado.redirect_chain == [(destino, 302)]
    assert "Producto agregado correctamente" in resultado.content.decode()
    assert client.get(destino).status_code == 200
    assert Producto.objects.filter(nombre=datos["nombre"]).count() == 1
