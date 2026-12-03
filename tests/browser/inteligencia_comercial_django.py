"""Semilla de Chromium para una base SQLite temporal previamente migrada."""

from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.utils import timezone

from inventario import caja, fiados
from inventario.models import Categoria, Cliente, Producto, Venta
from inventario.registro_ventas import registrar_venta

PASSWORD = "Prueba-local-STK10F!"


def preparar_datos():
    if User.objects.exists() or Venta.objects.exists():
        raise RuntimeError("Utiliza una base de navegador vacía.")
    call_command("crear_grupos_permisos", verbosity=0)
    admin = User.objects.create_user("comercial-admin", password=PASSWORD)
    admin.groups.add(Group.objects.get(name="Administrador"))
    vendedor = User.objects.create_user("comercial-vendedor", password=PASSWORD)
    vendedor.groups.add(Group.objects.get(name="Vendedor"))
    sesion = caja.abrir_caja(
        vendedor, str(uuid4()), {"efectivo_inicial": 25000}
    ).registro
    bebidas = Categoria.objects.create(nombre="Bebidas")
    despensa = Categoria.objects.create(nombre="Despensa")
    a = Producto.objects.create(
        nombre="Agua con gas", precio=1390, precio_compra=630, categoria=bebidas
    )
    b = Producto.objects.create(
        nombre="Galletas", precio=1050, precio_compra=780, categoria=despensa
    )
    c = Producto.objects.create(nombre="Jugo del día", precio=1790, categoria=bebidas)
    Producto.objects.create(
        nombre="Té en hojas", precio=3600, precio_compra=1700, categoria=despensa
    )
    cliente = Cliente.objects.create(nombre="Cuenta sintética")
    ahora = timezone.now()
    for dia in range(18):
        registros = [
            ("detallada", "tarjeta", [(a, 2 + dia % 4), (b, 1 + dia % 3)]),
            ("detallada", "efectivo", [(a, 3)]),
            ("rapida", "efectivo", []),
        ]
        if dia % 3 == 0:
            registros.append(("detallada", "transferencia", [(c, 2)]))
        if dia == 0:
            registros.append(("detallada", "credito", [(a, 4)]))
        for i, (modalidad, medio, filas) in enumerate(registros):
            datos = {
                "modalidad": modalidad,
                "metodo_pago": medio,
                "sesion_caja_id": sesion.pk,
            }
            if filas:
                datos["items"] = [
                    {"producto_id": prod.pk, "precio_visto": prod.precio, "cantidad": n}
                    for prod, n in filas
                ]
            else:
                datos["monto"] = 3200 + dia * 35
            if medio == "credito":
                datos["cliente_id"] = cliente.pk
            registro = registrar_venta(vendedor, str(uuid4()), datos)
            Venta.objects.filter(pk=registro.venta.pk).update(
                fecha=ahora - timedelta(days=dia, minutes=22 + i * 19)
            )
            if registro.cuenta_id:
                fiados.registrar_abono(
                    vendedor,
                    registro.cuenta_id,
                    str(uuid4()),
                    {
                        "importe": 1100,
                        "metodo_pago": "transferencia",
                        "sesion_caja_id": sesion.pk,
                    },
                )
