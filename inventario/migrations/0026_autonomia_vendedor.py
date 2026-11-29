from django.db import migrations

PERMISOS_VENDEDOR = {
    "producto": ("view_producto",),
    "categoria": ("view_categoria",),
    "venta": ("view_venta", "registrar_venta", "registrar_venta_fiada"),
    "sesioncaja": (
        "consultar_caja",
        "abrir_caja",
        "cerrar_caja",
        "registrar_movimiento_caja",
    ),
    "cuentaporcobrar": ("consultar_cuentas_por_cobrar",),
    "pagocliente": ("registrar_abono",),
    "cliente": ("crear_cliente_pos",),
}


def asignar_permisos(apps, schema_editor):
    alias = schema_editor.connection.alias
    tipos = apps.get_model("contenttypes", "ContentType").objects.using(alias)
    permisos = apps.get_model("auth", "Permission").objects.using(alias)
    grupos = apps.get_model("auth", "Group").objects.using(alias)
    vendedor, _ = grupos.get_or_create(name="Vendedor")
    administrador, _ = grupos.get_or_create(name="Administrador")
    delegados = []
    for modelo, codigos in PERMISOS_VENDEDOR.items():
        tipo, _ = tipos.get_or_create(app_label="inventario", model=modelo)
        meta = apps.get_model("inventario", modelo)._meta
        nombres = dict(meta.permissions)
        if "view" in meta.default_permissions:
            nombres[f"view_{modelo}"] = f"Can view {meta.verbose_name_raw}"
        for codigo in codigos:
            permiso, _ = permisos.get_or_create(
                content_type=tipo, codename=codigo, defaults={"name": nombres[codigo]}
            )
            delegados.append(permiso)
            if codigo == "crear_cliente_pos":
                administrador.permissions.add(permiso)
    vendedor.permissions.add(*delegados)


class Migration(migrations.Migration):

    dependencies = [("inventario", "0025_preferencias_operativas")]

    operations = [
        migrations.AlterModelOptions(
            name="cliente",
            options={
                "ordering": ["nombre"],
                "permissions": (
                    ("crear_cliente_pos", "Puede dar de alta clientes desde POS"),
                ),
                "verbose_name": "Cliente",
                "verbose_name_plural": "Clientes",
            },
        ),
        # No se puede distinguir una concesión previa de una añadida por esta migración.
        migrations.RunPython(asignar_permisos, migrations.RunPython.noop),
    ]
