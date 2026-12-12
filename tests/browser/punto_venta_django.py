"""Datos sintéticos para ejecutar el navegador contra una base SQLite temporal."""

from uuid import uuid4

from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command

from inventario.caja import abrir_caja
from inventario.models import Categoria, Cliente, Producto


def preparar_codigos_stk10i(productos):
    preparar_datos()
    # Reutiliza el importe de control de las pruebas POS en la base temporal.
    agua = Producto.objects.get(sku="000019")
    importe_prueba = agua.precio
    agua.codigo_barras = "000STK-ANTERIOR"
    agua.save(update_fields=["codigo_barras"])
    Producto.objects.bulk_create(
        [
            Producto(
                nombre=f"Prueba STK-10I · {nombre}",
                sku=f"INT-STK10I-{i}",
                codigo_barras=codigo,
                precio=importe_prueba,
            )
            for i, (codigo, nombre) in enumerate(productos)
        ]
        + [
            Producto(
                nombre="Prueba STK-10I · Coincidencia parcial",
                sku="INT-STK10I-PARCIAL",
                codigo_barras=f"{productos[0][0]}-PREFIJO",
                precio=importe_prueba,
            ),
            Producto(
                nombre="Prueba STK-10I · Producto inactivo",
                sku="INT-STK10I-INACTIVO",
                codigo_barras="7801610001530",
                precio=importe_prueba,
                activo=False,
            ),
            Producto(
                nombre="Prueba STK-10I · Sin precio válido",
                sku="INT-STK10I-SIN-PRECIO",
                codigo_barras="STK-SIN-PRECIO",
                precio=0,
            ),
            Producto(
                nombre="Prueba STK-10I · UPC-A",
                sku="INT-STK10I-UPC",
                codigo_barras="036000291452",
                precio=importe_prueba,
            ),
            Producto(
                nombre="Prueba STK-10I · EAN con cero",
                sku="INT-STK10I-EAN",
                codigo_barras="0036000291452",
                precio=importe_prueba,
            ),
        ]
    )


def preparar_datos(*, con_caja=True):
    call_command("crear_grupos_permisos", verbosity=0)
    cuentas = [
        ("pos-vendedor-a", "Vendedor"),
        ("pos-vendedor-b", "Vendedor"),
        ("pos-administrador", "Administrador"),
        ("pos-consulta", None),
    ]
    if not con_caja:
        cuentas.append(("pos-administrador-b", "Administrador"))
        Cliente.objects.create(nombre="Cliente sintético para fiado")
        Cliente.objects.bulk_create(
            [
                Cliente(nombre="Coincidente <em>Cliente</em>"),
                Cliente(nombre="Coincidente <em>Cliente</em>", rut="11111111-1"),
                Cliente(nombre="Coincidente inactivo", activo=False),
            ]
        )
    for nombre, grupo in cuentas:
        usuario = User.objects.create_user(nombre, password="Prueba-local-STK04B!")
        if grupo:
            usuario.groups.add(Group.objects.get(name=grupo))
        else:
            usuario.user_permissions.add(Permission.objects.get(codename="view_venta"))

    if con_caja:
        for usuario in User.objects.filter(
            username__in=[
                "pos-administrador",
                "pos-vendedor-a",
                "pos-vendedor-b",
            ]
        ):
            abrir_caja(usuario, str(uuid4()), {"efectivo_inicial": 0})

    bebidas = Categoria.objects.create(nombre="Bebidas frías")
    Producto.objects.bulk_create(
        [
            Producto(
                nombre="Agua con gas",
                sku="000019",
                categoria=bebidas,
                precio=1,
                stock=0,
            ),
            Producto(
                nombre="Jugo de manzana",
                sku="000020",
                categoria=bebidas,
                precio=1700,
                stock=5,
            ),
            Producto(
                nombre="Caja <b data-producto-prueba>Frágil</b>",
                sku="000021",
                precio=450,
                stock=3,
            ),
            *[
                Producto(
                    nombre=f"Bebida sintética {i}",
                    sku=f"STK04B-{i:04}",
                    categoria=bebidas,
                    precio=1200,
                )
                for i in range(528)
            ],
        ]
    )
