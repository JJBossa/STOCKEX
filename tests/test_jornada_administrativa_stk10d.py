from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from inventario.models import (
    Categoria,
    Cliente,
    Cotizacion,
    HistorialPrecio,
    Producto,
    SesionCaja,
)
from tests.datos_estadisticas import PASSWORD, jornada
from tests.test_gestion_clientes import datos_confirmacion
from tests.test_importacion_productos_excel import archivo_excel, enviar


@pytest.mark.django_db
def test_jornada_con_cuentas_y_catalogo_sinteticos(client):
    datos = jornada(consolidada=False)
    admin, ana, bruno = datos["admin"], datos["ana"], datos["bruno"]
    assert not admin.is_superuser
    assert (
        client.post(
            reverse("login"), {"username": admin.username, "password": PASSWORD}
        ).status_code
        == 302
    )
    assert client.get(reverse("inicio")).status_code == 200
    assert client.get(reverse("estadisticas")).status_code == 200
    assert client.get(reverse("estadisticas"), {"vendedor": ana.pk}).status_code == 200
    sesiones = list(SesionCaja.objects.filter(propietario__in=[ana, bruno]).values())
    supervision = client.get(reverse("caja_supervision"))
    assert supervision.status_code == 200
    for sesion in sesiones:
        assert (
            client.get(
                reverse("caja_supervision_detalle", args=[sesion["id"]])
            ).status_code
            == 200
        )
    assert (
        list(SesionCaja.objects.filter(propietario__in=[ana, bruno]).values())
        == sesiones
    )
    assert client.get(reverse("caja_historial")).status_code == 200

    categorias = reverse("gestionar_categorias")
    assert (
        client.post(
            categorias, {"nombre": "Categoría de aceptación", "color": "#237c91"}
        ).status_code
        == 302
    )
    categoria = Categoria.objects.get(nombre="Categoría de aceptación")
    assert (
        client.post(
            categorias,
            {
                "categoria_id": categoria.pk,
                "nombre": "Categoría editada",
                "color": "#237c91",
            },
        ).status_code
        == 302
    )
    campos = {
        "sku": "SINT-ADMIN",
        "nombre": "Bebida de aceptación",
        "precio": 1200,
        "stock": 0,
        "stock_minimo": 4,
        "activo": "on",
        "categoria": categoria.pk,
    }
    respuesta = client.post(reverse("agregar_producto"), campos)
    assert respuesta.status_code == 302, getattr(respuesta, "context", None)
    producto = Producto.objects.get(sku="SINT-ADMIN")
    assert (
        client.post(
            reverse("editar_producto", args=[producto.pk]), {**campos, "precio": 1300}
        ).status_code
        == 302
    )
    producto.refresh_from_db()
    assert producto.precio == Decimal(1300)
    assert HistorialPrecio.objects.filter(producto=producto).exists()
    assert client.get(reverse("historial_precios_general")).status_code == 200

    archivo = archivo_excel([("SINT-EXCEL", "Bebida de Excel", "Categoría editada", 1)])
    previa = enviar(client, archivo)
    confirmacion = enviar(
        client, archivo, token=previa.context["vista_previa"], accion="confirmar"
    )
    assert confirmacion.status_code == 303
    assert client.get(confirmacion["Location"]).context["resumen"]["nuevos"] == 1
    assert Producto.objects.get(sku="SINT-EXCEL").precio == Decimal(1)
    assert (
        client.get(
            reverse("exportar_datos_avanzado"),
            {"tipo": "productos", "formato": "excel"},
        ).status_code
        == 200
    )

    for destino in ("listar_clientes", "fiados_panel", "posibles_duplicados"):
        assert client.get(reverse(destino)).status_code == 200
    principal = Cliente.objects.create(nombre="Ficha sintética de aceptación")
    duplicado = Cliente.objects.create(nombre=principal.nombre)
    _, solicitud = datos_confirmacion(client, principal, duplicado)
    assert client.post(reverse("comparar_clientes"), solicitud).status_code == 302
    duplicado.refresh_from_db()
    assert duplicado.principal_id == principal.pk and not duplicado.activo

    nueva_cuenta = "operador-stk10d"
    assert (
        client.post(
            reverse("crear_usuario"),
            {
                "username": nueva_cuenta,
                "password": PASSWORD,
                "password_confirm": PASSWORD,
            },
        ).status_code
        == 302
    )
    usuario = User.objects.get(username=nueva_cuenta)
    assert usuario.groups.get().name == "Vendedor"
    assert client.get(reverse("editar_usuario", args=[usuario.pk])).status_code == 200

    for vendedor in (ana, bruno):
        cotizacion = Cotizacion.objects.create(
            usuario=vendedor, fecha_vencimiento=timezone.localdate()
        )
        assert (
            cotizacion.numero_cotizacion
            in client.get(reverse("listar_cotizaciones")).content.decode()
        )
    assert client.get(reverse("listar_logs")).status_code == 200
    assert client.get(reverse("mantenimiento_financiero")).status_code == 200
    assert client.post(reverse("logout")).status_code == 302
    assert client.get(reverse("inicio")).status_code == 302
