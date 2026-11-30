from datetime import time

import pytest
from django.contrib.auth.models import Group, Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from inventario.models import (
    Almacen,
    Factura,
    NotificacionUsuario,
    OrdenCompra,
    Proveedor,
    ReporteProgramado,
)

pytestmark = pytest.mark.django_db


DESTINOS = {
    "listar_almacenes": "almacenes",
    "listar_movimientos": "movimientos",
    "listar_ajustes": "ajustes",
    "gestionar_proveedores": "proveedores",
    "listar_facturas": "facturas",
    "listar_ordenes_compra": "compras",
    "listar_devoluciones": "devoluciones",
    "listar_reportes_programados": "reportes",
    "exportacion_avanzada": "exportaciones",
    "listar_logs": "auditoria",
    "mantenimiento_financiero": "mantenimiento",
}


@pytest.fixture
def admin_grupo():
    call_command("crear_grupos_permisos", verbosity=0)
    usuario = User.objects.create_user("administrador-sintetico")
    usuario.groups.add(Group.objects.get(name="Administrador"))
    return usuario


def test_administrador_de_grupo_navega_y_no_descarga_copias(client, admin_grupo):
    client.force_login(admin_grupo)
    respuesta = client.get(reverse("inicio"))
    assert respuesta.status_code == 200
    contenido = respuesta.content.decode()
    for nombre, clave in DESTINOS.items():
        assert f'href="{reverse(nombre)}"' in contenido
        modulo = client.get(reverse(nombre))
        assert modulo.status_code == 200, nombre
        assert (
            f'data-stockex-section="{clave}" aria-current="page"'
            in modulo.content.decode()
        )
    assert f'href="{reverse("gestionar_backups")}"' not in contenido
    assert client.get(reverse("gestionar_backups")).status_code == 403
    assert f'href="{reverse("centro_notificaciones")}"' in contenido


def test_permisos_parciales_y_revocacion(
    client, admin_grupo, settings, tmp_path, monkeypatch
):
    grupo = admin_grupo.groups.get()
    grupo.permissions.clear()
    admin_grupo.user_permissions.add(
        Permission.objects.get(codename="view_factura"),
        Permission.objects.get(codename="view_producto"),
    )
    client.force_login(admin_grupo)
    respuesta = client.get(reverse("inicio")).content.decode()
    assert f'href="{reverse("listar_facturas")}"' in respuesta
    assert f'href="{reverse("exportacion_avanzada")}"' in respuesta
    assert f'href="{reverse("gestionar_proveedores")}"' not in respuesta
    facturas = client.get(reverse("listar_facturas"))
    assert b"Subir Factura" not in facturas.content
    assert client.get(reverse("subir_factura")).status_code == 403
    assert client.get(reverse("gestionar_proveedores")).status_code == 403
    settings.MEDIA_ROOT = tmp_path
    settings.CELERY_TASK_ALWAYS_EAGER = True
    monkeypatch.setattr("inventario.views_facturas.extraer_texto_ocr", lambda ruta: "")
    admin_grupo.user_permissions.add(Permission.objects.get(codename="add_factura"))
    archivo = SimpleUploadedFile(
        "sintetica.pdf", b"%PDF-1.4 prueba", content_type="application/pdf"
    )
    respuesta = client.post(reverse("subir_factura"), {"archivo": archivo})
    assert respuesta.status_code == 302
    factura = Factura.objects.get()
    assert respuesta["Location"] == reverse("detalle_factura", args=[factura.pk])
    assert client.get(respuesta["Location"]).status_code == 200
    assert client.get(reverse("editar_factura", args=[factura.pk])).status_code == 403
    exportar = reverse("exportar_datos_avanzado")
    assert (
        client.get(exportar, {"tipo": "ventas", "formato": "json"}).status_code == 403
    )
    assert (
        client.get(exportar, {"tipo": "productos", "formato": "pdf"}).status_code == 200
    )
    assert (
        client.get(exportar, {"tipo": "clientes", "formato": "pdf"}).status_code == 400
    )
    NotificacionUsuario.objects.create(
        usuario=admin_grupo,
        tipo="orden_pendiente",
        titulo="Alerta de compra sintética",
        mensaje="Dato de compra sintético",
    )
    assert (
        client.get(reverse("obtener_notificaciones_api")).json()["notificaciones"] == []
    )
    permiso_compras = Permission.objects.get(codename="view_ordencompra")
    admin_grupo.user_permissions.add(permiso_compras)
    assert client.get(reverse("obtener_notificaciones_api")).json()["total"] == 1
    admin_grupo.user_permissions.remove(permiso_compras)
    assert client.get(reverse("obtener_notificaciones_api")).json()["total"] == 0
    admin_grupo.user_permissions.clear()
    assert (
        b'data-stockex-section="facturas"' not in client.get(reverse("inicio")).content
    )
    assert client.get(reverse("listar_facturas")).status_code == 403


def test_consulta_datos_y_proteccion_escrituras(client, admin_user, monkeypatch):
    proveedor = Proveedor.objects.create(nombre="Proveedor sintético")
    hoy = timezone.localdate()
    factura = Factura.objects.create(proveedor=proveedor, archivo="sintetica.pdf")
    orden = OrdenCompra.objects.create(
        proveedor=proveedor, fecha_orden=hoy, fecha_esperada=hoy
    )
    almacen = Almacen.objects.create(nombre="Local sintético", codigo="LOCAL")
    reporte = ReporteProgramado.objects.create(
        nombre="Reporte sintético",
        tipo_reporte="inventario",
        frecuencia="diario",
        hora_envio=time(12),
        creado_por=admin_user,
        destinatarios="reporte@example.invalid",
    )
    client.force_login(admin_user)
    for nombre, valor in (
        ("detalle_factura", factura.pk),
        ("detalle_orden_compra", orden.pk),
        ("detalle_almacen", almacen.pk),
        ("detalle_reporte_programado", reporte.pk),
    ):
        assert client.get(reverse(nombre, args=[valor])).status_code == 200
    assert client.get(reverse("detalle_log", args=[99999])).status_code == 404
    assert (
        client.get(reverse("listar_ordenes_compra"), {"orden": "invalido"}).status_code
        == 200
    )
    for nombre, args, datos in (
        ("editar_factura", (factura.pk,), {"confirmar": 1}),
        ("crear_orden_compra", (), {}),
        ("recibir_mercancia", (orden.pk,), {}),
        ("crear_devolucion", (), {}),
        ("ejecutar_reporte_ahora", (reporte.pk,), {}),
    ):
        assert client.post(reverse(nombre, args=args), datos).status_code == 423
    reporte.refresh_from_db()
    assert reporte.ultimo_envio is None


def test_copia_catalogo_local_sin_borrado(client, admin_user, monkeypatch, tmp_path):
    monkeypatch.setattr("inventario.views_backup.directorio_backups", lambda: tmp_path)
    client.force_login(admin_user)
    page = client.get(reverse("gestionar_backups"))
    assert page.status_code == 200 and "excluyen ventas" in page.content.decode()
    assert client.post(reverse("crear_backup")).status_code == 302
    (copia,) = tmp_path.glob("backup_*.json")
    assert "productos" in copia.read_text()
    enlace = reverse("descargar_backup", args=[copia.name])
    assert client.get(enlace)["Content-Disposition"].startswith("attachment;")
    assert (
        client.get(reverse("descargar_backup", args=["otro.json"])).status_code == 404
    )
    assert client.post(reverse("eliminar_backup", args=[copia.name])).status_code == 423
    assert copia.is_file()
