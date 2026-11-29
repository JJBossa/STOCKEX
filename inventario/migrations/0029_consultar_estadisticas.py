from django.db import migrations


def conceder_permiso(apps, schema_editor):
    alias = schema_editor.connection.alias
    tipos = apps.get_model("contenttypes", "ContentType").objects.using(alias)
    permisos = apps.get_model("auth", "Permission").objects.using(alias)
    grupos = apps.get_model("auth", "Group").objects.using(alias)
    tipo, _ = tipos.get_or_create(app_label="inventario", model="venta")
    permiso, _ = permisos.get_or_create(
        content_type=tipo,
        codename="consultar_estadisticas",
        defaults={"name": "Puede consultar estadísticas administrativas"},
    )
    grupo, _ = grupos.get_or_create(name="Administrador")
    grupo.permissions.add(permiso)


def retirar_permiso(apps, schema_editor):
    alias = schema_editor.connection.alias
    permisos = apps.get_model("auth", "Permission").objects.using(alias)
    grupos = apps.get_model("auth", "Group").objects.using(alias)
    permiso = permisos.filter(
        content_type__app_label="inventario",
        content_type__model="venta",
        codename="consultar_estadisticas",
    ).first()
    grupo = grupos.filter(name="Administrador").first()
    if permiso and grupo:
        grupo.permissions.remove(permiso)


class Migration(migrations.Migration):
    dependencies = [("inventario", "0028_gestion_clientes")]

    operations = [
        migrations.AlterModelOptions(
            name="venta",
            options={
                "ordering": ["-fecha"],
                "permissions": (
                    ("registrar_venta", "Puede registrar ventas de punto de venta"),
                    ("anular_venta", "Puede anular ventas de punto de venta"),
                    ("registrar_venta_fiada", "Puede registrar ventas fiadas"),
                    (
                        "consultar_estadisticas",
                        "Puede consultar estadísticas administrativas",
                    ),
                ),
                "verbose_name": "Venta",
                "verbose_name_plural": "Ventas",
            },
        ),
        migrations.RunPython(conceder_permiso, retirar_permiso),
    ]
