"""Escenarios de sesión de Chromium. Utilizar una base desechable."""

import json
from pathlib import Path
from uuid import uuid4

from django.contrib.auth.models import User
from django.core import serializers
from django.urls import reverse

from inventario import caja
from inventario.anulacion_ventas import anular_venta
from inventario.models import (
    AnulacionVenta,
    Cliente,
    ConsolidacionCliente,
    CuentaPorCobrar,
    EliminacionFinanciera,
    HistorialPrecio,
    ImportacionProductos,
    MovimientoCaja,
    PagoCliente,
    Producto,
    RegistroVenta,
    SesionCaja,
    Venta,
)
from tests.browser.punto_venta_django import preparar_datos
from tests.test_importacion_productos_excel import archivo_excel
from tests.test_limpieza_financiera import abrir, preparar, vender

MODELOS = (
    User,
    Cliente,
    Producto,
    Venta,
    RegistroVenta,
    MovimientoCaja,
    SesionCaja,
    PagoCliente,
    CuentaPorCobrar,
    AnulacionVenta,
    ConsolidacionCliente,
    EliminacionFinanciera,
    ImportacionProductos,
    HistorialPrecio,
)


def instantanea():
    return [
        serializers.serialize(
            "json",
            m.objects.order_by("pk"),
            **({"fields": ["username", "password", "is_active"]} if m is User else {}),
        )
        for m in MODELOS
    ]


def preparar_escenarios(carpeta):
    preparar_datos(con_caja=False)
    a = User.objects.get(username="pos-administrador")
    b = User.objects.get(username="pos-administrador-b")
    sesion, _ = abrir(a)
    cliente = Cliente.objects.create(nombre="Titular sintético")
    otra = Cliente.objects.create(nombre="Ficha sintética para vincular")
    fiada, _, cuerpo_fiado = vender(a, sesion, cliente=cliente)
    cuenta = CuentaPorCobrar.objects.get(venta=fiada)
    anulable, _, _ = vender(a, sesion)
    retirada, _, _ = vender(a, sesion)
    anular_venta(a, retirada.pk, "Anulación de la prueba")
    _, sello, _ = preparar(a, "ventas", retirada.pk)
    assert sello

    recuperacion = str(uuid4())
    ingreso = {"tipo": "ingreso", "importe": 70, "motivo": "Ingreso de prueba"}
    movimiento = caja.registrar_movimiento(a, sesion.pk, recuperacion, ingreso).registro
    sesion.refresh_from_db()
    casos = []

    def json_caso(nombre, vista, destino, datos, *args, clave=None):
        casos.append(
            {
                "nombre": nombre,
                "vista": (
                    reverse(vista, args=args)
                    if vista == "fiados_cuenta_html"
                    else reverse(vista)
                ),
                "destino": reverse(destino, args=args),
                "datos": datos,
                "clave": clave or str(uuid4()),
            }
        )

    json_caso("apertura", "caja_gestion", "caja_abrir", {"efectivo_inicial": 0})
    json_caso(
        "ingreso",
        "caja_gestion",
        "caja_movimiento",
        ingreso,
        sesion.pk,
        clave=recuperacion,
    )
    json_caso(
        "retiro",
        "caja_gestion",
        "caja_movimiento",
        {**ingreso, "tipo": "retiro"},
        sesion.pk,
    )
    json_caso(
        "cierre",
        "caja_gestion",
        "caja_cerrar",
        {
            "efectivo_contado": caja.resumir_caja(sesion)["efectivo_esperado"],
            "huella": str(sesion.version_resumen),
        },
        sesion.pk,
    )
    json_caso("venta fiada", "punto_venta", "registrar_venta_pos", cuerpo_fiado)
    json_caso(
        "abono",
        "fiados_cuenta_html",
        "fiados_abonar",
        {"importe": 100, "metodo_pago": "efectivo", "sesion_caja_id": sesion.pk},
        cuenta.pk,
    )
    json_caso(
        "alta rápida",
        "punto_venta",
        "crear_cliente_pos",
        {"nombre": "Alta breve sintética", "coincidencias_revisadas": False},
    )

    def formulario(nombre, vista, datos, *, args=(), destino=None, campos=()):
        casos.append(
            {
                "nombre": nombre,
                "vista": vista,
                "destino": (
                    reverse(destino, args=args) if destino else vista.split("?")[0]
                ),
                "datos": datos,
                "campos": campos,
            }
        )

    formulario(
        "anulación",
        reverse("detalle_venta", args=[anulable.pk]),
        {"motivo": "Anulación sintética"},
        args=(anulable.pk,),
        destino="cancelar_venta",
    )
    formulario(
        "alta de cliente",
        reverse("crear_cliente"),
        {"nombre": "Cliente de la pestaña anterior"},
        campos=("clave_alta",),
    )
    formulario(
        "edición de cliente",
        reverse("editar_cliente", args=[cliente.pk]),
        {"nombre": "Edición de la pestaña anterior", "activo": "on"},
    )
    formulario(
        "consolidación",
        f"{reverse('comparar_clientes')}?principal={cliente.pk}&duplicado={otra.pk}",
        {"motivo": "Revisión sintética", "confirmar": "si"},
        campos=("principal", "duplicado", "sello", "limite"),
    )
    formulario(
        "mantenimiento",
        reverse("mantenimiento_financiero"),
        {
            "sello": sello,
            "motivo": "Revisión sintética",
            "datos_prueba": "1",
            "confirmacion": "ELIMINAR",
        },
        args=("ventas",),
        destino="limpieza_confirmar",
    )
    formulario(
        "formulario de usuarios",
        reverse("crear_usuario"),
        {
            "username": "usuario-pestana-anterior",
            "password": "Prueba-usuario-generado!42",
            "password_confirm": "Prueba-usuario-generado!42",
        },
    )
    excel = archivo_excel([("STK10C-EXCEL", "Catálogo sintético", None, 50)])
    formulario(
        "importación Excel",
        reverse("importar_productos_excel"),
        {"accion": "confirmar"},
        campos=("vista_previa",),
    )

    configuracion = {
        "cuentas": [a.username, b.username],
        "ids": [a.pk, b.pk],
        "casos": casos,
        "movimiento": movimiento.pk,
        "permisos": a.groups.get(name="Administrador").pk,
    }
    Path(carpeta, "config.json").write_text(json.dumps(configuracion))
    Path(carpeta, "excel.xlsx").write_bytes(excel)
