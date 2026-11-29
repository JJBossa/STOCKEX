"""Prepara una jornada desechable para el navegador de STK-09B3."""

from django.contrib.auth.models import Group, User
from django.core.management import call_command

from inventario.anulacion_ventas import anular_venta
from inventario.models import Cliente, CuentaPorCobrar, Producto, Venta
from tests.test_limpieza_financiera import abonar, abrir, cerrar, vender

PASSWORD = "Prueba-local-STK09B3!"


def preparar_datos():
    call_command("crear_grupos_permisos", verbosity=0)
    admin = User.objects.create_user("admin-limpieza", password=PASSWORD)
    admin.groups.add(Group.objects.get(name="Administrador"))
    ana = User.objects.create_user("ana-limpieza", password=PASSWORD, first_name="Ana")
    bruno = User.objects.create_user(
        "bruno-limpieza", password=PASSWORD, first_name="Bruno"
    )
    ana.groups.add(Group.objects.get(name="Vendedor"))
    bruno.groups.add(Group.objects.get(name="Vendedor"))
    a, _ = abrir(ana)
    b, _ = abrir(bruno)
    cliente = Cliente.objects.create(nombre="Cliente sintético")
    fiada, _, _ = vender(ana, a, 2300, cliente=cliente)
    abonar(bruno, b, CuentaPorCobrar.objects.get(venta=fiada), 600)
    protegida, _, _ = vender(ana, a, 850)
    Venta.objects.filter(pk=protegida.pk).update(numero_venta="PRUEBA-CAJA")
    anular_venta(admin, protegida.pk, "Simulación de caja")
    cerrar(ana, a)
    cerrar(bruno, b)
    activa, _ = abrir(ana)
    producto = Producto.objects.create(nombre="Bebida sintética", precio=750, stock=12)
    for i, monto in enumerate((1200, 1900, 2600), start=1):
        venta, _, _ = vender(ana, activa, monto, producto=producto if i == 2 else None)
        Venta.objects.filter(pk=venta.pk).update(numero_venta=f"PRUEBA-{i:03}")
        anular_venta(admin, venta.pk, "Simulación de venta")
    vigente, _, _ = vender(ana, activa, 1700)
    Venta.objects.filter(pk=vigente.pk).update(numero_venta="VIGENTE-001")
