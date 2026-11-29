"""Operaciones sintéticas compartidas por las pruebas de STK-09B2."""

from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.utils import timezone

from inventario import caja, consolidacion_clientes, fiados
from inventario.historial_ventas import SANTIAGO, inicio_dia_chileno
from inventario.models import AnulacionVenta, Cliente, SesionCaja, Venta

PASSWORD = "Prueba-local-STK09B2!"


def venta_sintetica(numero, fecha, *, usuario=None, total, metodo="efectivo", **otros):
    recibidos = (
        {"monto_recibido": total + 500, "cambio": 500} if metodo == "efectivo" else {}
    )
    venta = Venta.objects.create(
        numero_venta=numero,
        usuario=usuario,
        subtotal=total,
        total=total,
        metodo_pago=metodo,
        es_credito=metodo == "credito",
        **recibidos,
        **otros,
    )
    Venta.objects.filter(pk=venta.pk).update(fecha=fecha)
    venta.fecha = fecha
    return venta


def vincular(admin, principal, duplicado):
    revision = consolidacion_clientes.revisar(principal, duplicado)
    return consolidacion_clientes.consolidar(
        admin,
        principal.pk,
        duplicado.pk,
        sello=consolidacion_clientes.sellar_revision(
            principal, duplicado, revision, admin
        ),
        motivo="Consolidación sintética",
        limite=str(revision["limite"]),
    )


def jornada(*, consolidada=True):
    call_command("crear_grupos_permisos", verbosity=0)
    admin_grupo = Group.objects.get(name="Administrador")
    vendedor_grupo = Group.objects.get(name="Vendedor")
    ana = User.objects.create_user(
        "stk-ana", password=PASSWORD, first_name="Ana", last_name="Rojas"
    )
    bruno = User.objects.create_user(
        "stk-bruno", password=PASSWORD, first_name="Bruno", last_name="Vera"
    )
    admin = User.objects.create_user(
        "stk-admin", password=PASSWORD, first_name="Elena", last_name="Soto"
    )
    historico = User.objects.create_user(
        "stk-luis", first_name="Luis", last_name="Oyarzún", is_active=False
    )
    ana.groups.add(vendedor_grupo)
    bruno.groups.add(vendedor_grupo)
    admin.groups.add(admin_grupo)

    hoy = timezone.localdate(timezone=SANTIAGO)
    inicio = inicio_dia_chileno(hoy)
    hoy_m = inicio + timedelta(hours=10)
    ayer_m = inicio_dia_chileno(hoy - timedelta(days=1)) + timedelta(hours=12)
    anterior_m = inicio_dia_chileno(hoy - timedelta(days=2)) + timedelta(hours=12)
    caja_a = caja.abrir_caja(ana, str(uuid4()), {"efectivo_inicial": 10_000}).registro
    caja_b = caja.abrir_caja(bruno, str(uuid4()), {"efectivo_inicial": 7_000}).registro
    caja_admin = caja.abrir_caja(
        admin, str(uuid4()), {"efectivo_inicial": 20_000}
    ).registro
    SesionCaja.objects.filter(pk__in=[caja_a.pk, caja_b.pk, caja_admin.pk]).update(
        abierta_en=inicio + timedelta(hours=8)
    )
    compartida = SesionCaja.objects.create(
        abierta_por=admin,
        efectivo_inicial=0,
        clave_apertura=uuid4(),
        cerrada_en=ayer_m,
        cerrada_por=admin,
        efectivo_contado=0,
        clave_cierre=uuid4(),
        resumen_cierre={},
    )
    SesionCaja.objects.filter(pk=compartida.pk).update(abierta_en=anterior_m)

    principal = Cliente.objects.create(nombre="Camila Campos", limite_credito=50_000)
    duplicado = Cliente.objects.create(nombre="Cami Campos", limite_credito=40_000)
    efectivo = venta_sintetica(
        "SINT-101",
        hoy_m,
        usuario=ana,
        total=1030,
        sesion_caja=caja_a,
    )
    fiado_a = venta_sintetica(
        "SINT-102",
        hoy_m,
        usuario=ana,
        total=5200,
        metodo="credito",
        sesion_caja=caja_a,
        cliente=principal,
    )
    anulada = venta_sintetica(
        "SINT-103",
        hoy_m,
        usuario=ana,
        total=911,
        cancelada=True,
        sesion_caja=caja_a,
    )
    auditoria = AnulacionVenta.objects.create(
        venta=anulada, usuario=admin, motivo="Duplicada"
    )
    AnulacionVenta.objects.filter(pk=auditoria.pk).update(
        fecha=hoy_m + timedelta(hours=1)
    )
    venta_sintetica(
        "SINT-104",
        hoy_m + timedelta(hours=1),
        usuario=bruno,
        total=2700,
        metodo="tarjeta",
        sesion_caja=caja_b,
    )
    fiado_b = venta_sintetica(
        "SINT-105",
        hoy_m + timedelta(hours=2),
        usuario=bruno,
        total=1800,
        metodo="credito",
        sesion_caja=caja_b,
        cliente=duplicado,
    )
    venta_sintetica(
        "SINT-106",
        hoy_m + timedelta(hours=3),
        usuario=bruno,
        total=3050,
        metodo="transferencia",
        sesion_caja=caja_b,
    )
    venta_sintetica(
        "SINT-107",
        hoy_m + timedelta(hours=4),
        usuario=admin,
        total=990,
        sesion_caja=caja_admin,
    )
    venta_sintetica(
        "SINT-098",
        ayer_m,
        usuario=historico,
        total=6500,
        metodo="mixto",
        sesion_caja=compartida,
    )
    venta_sintetica(
        "SINT-099",
        ayer_m,
        usuario=ana,
        total=1250,
        metodo="cheque",
        sesion_caja=compartida,
    )
    compartida.resumen_cierre = {
        **caja.resumir_caja(compartida),
        "diferencia": 0,
        "clasificacion": "cuadrada",
    }
    compartida.save(update_fields=["resumen_cierre"])
    venta_sintetica("SINT-100", ayer_m, total=750)
    venta_sintetica(
        "SINT-097",
        anterior_m,
        usuario=historico,
        total=460,
        metodo="transferencia",
    )

    cuenta_a = fiados.crear_deuda(
        fiado_a, {"fecha_vencimiento": hoy - timedelta(days=1), "notas": ""}
    )
    cuenta_b = fiados.crear_deuda(fiado_b, {"fecha_vencimiento": None, "notas": ""})
    # Cada abono se registra en la caja del operador que lo recibe.
    for operador, sesion, cuenta, importe in (
        (bruno, caja_b, cuenta_a, 1100),
        (ana, caja_a, cuenta_b, 200),
    ):
        fiados.registrar_abono(
            operador,
            cuenta.pk,
            str(uuid4()),
            {
                "importe": importe,
                "metodo_pago": "efectivo",
                "sesion_caja_id": sesion.pk,
            },
        )
    for tipo, importe in (("ingreso", 350), ("retiro", 100)):
        caja.registrar_movimiento(
            ana,
            caja_a.pk,
            str(uuid4()),
            {"tipo": tipo, "importe": importe, "motivo": "Sintético"},
        )
    if consolidada:
        vincular(admin, principal, duplicado)
    return {
        "admin": admin,
        "ana": ana,
        "bruno": bruno,
        "historico": historico,
        "hoy": hoy,
        "principal": principal,
        "duplicado": duplicado,
        "compartida": compartida,
        "efectivo": efectivo,
        "anulada": anulada,
        "cuenta_a": cuenta_a,
    }


def volumen(datos, cantidad, dias):
    """Distribución determinista, con jornada actual intacta y sin datos reales."""
    hoy = datos["hoy"]
    operadores = [datos[nombre] for nombre in ("ana", "bruno", "admin", "historico")]
    metodos = ("efectivo", "tarjeta", "transferencia")
    lote = []
    fechas = {}
    for i in range(cantidad):
        desplazamiento = 2 + i % dias
        total = 700 + (i * 293 % 8200)
        metodo = metodos[i % len(metodos)]
        numero = f"VOLUMEN-{i:05}"
        lote.append(
            Venta(
                numero_venta=numero,
                usuario=operadores[i % len(operadores)],
                total=total,
                subtotal=total,
                metodo_pago=metodo,
                monto_recibido=total if metodo == "efectivo" else 0,
            )
        )
        fechas[numero] = inicio_dia_chileno(
            hoy - timedelta(days=desplazamiento)
        ) + timedelta(hours=10 + i % 7)
    ventas = Venta.objects.bulk_create(lote, batch_size=500)
    for venta in ventas:
        venta.fecha = fechas[venta.numero_venta]
    Venta.objects.bulk_update(ventas, ["fecha"], batch_size=500)
