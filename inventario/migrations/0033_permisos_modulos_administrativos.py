from django.db import migrations

PERMISOS = {
    "almacen": ("view", "add", "change"),
    "transferencia": ("view", "change"),
    "ajusteinventario": ("view", "add", "change"),
    "factura": ("view", "add", "change"),
    "ordencompra": ("view",),
    "devolucion": ("view",),
    "reporteprogramado": ("view", "add", "change"),
    "logaccion": ("view",),
}


def conceder_permisos(apps, schema_editor):
    alias = schema_editor.connection.alias
    tipos = apps.get_model("contenttypes", "ContentType").objects.using(alias)
    permisos = apps.get_model("auth", "Permission").objects.using(alias)
    grupos = apps.get_model("auth", "Group").objects.using(alias)
    grupo, _ = grupos.get_or_create(name="Administrador")
    for modelo, acciones in PERMISOS.items():
        tipo, _ = tipos.get_or_create(app_label="inventario", model=modelo)
        nombre = apps.get_model("inventario", modelo)._meta.verbose_name_raw
        for accion in acciones:
            permiso, _ = permisos.get_or_create(
                content_type=tipo,
                codename=f"{accion}_{modelo}",
                defaults={"name": f"Can {accion} {nombre}"},
            )
            grupo.permissions.add(permiso)


class Migration(migrations.Migration):
    dependencies = [("inventario", "0032_limite_autenticacion")]

    operations = [migrations.RunPython(conceder_permisos, migrations.RunPython.noop)]
