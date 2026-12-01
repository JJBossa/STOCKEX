from django.template.loader import render_to_string
from django.utils import timezone

from .historial_ventas import SANTIAGO
from .models import PagoCliente, Venta

METODOS = dict(Venta.METODO_PAGO_CHOICES)
DESCONOCIDO = "Sin información histórica"
CLASIFICACIONES = {
    "cuadrada": "Caja cuadrada",
    "faltante": "Faltante",
    "sobrante": "Sobrante",
}


def clp(importe):
    if importe is None:
        return DESCONOCIDO
    signo = "−" if importe < 0 else ""
    return f"{signo}${abs(importe):,}".replace(",", ".")


def cantidad(numero):
    return DESCONOCIDO if numero is None else f"{numero:,}".replace(",", ".")


def fecha_santiago(fecha):
    return timezone.localtime(fecha, SANTIAGO)


def mensaje_cierre(envio):
    sesion = envio.sesion
    resumen = sesion.resumen_cierre
    pagos = resumen.get("por_metodo") or {}
    abonos = resumen.get("abonos") or {}
    abonos_metodo = abonos.get("por_metodo") or {}
    recibido = resumen.get("recibido_por_metodo") or {}
    directos = PagoCliente.METODOS_ABONO
    metodos_ventas = [
        *directos,
        *(metodo for metodo in METODOS if metodo not in directos and metodo in pagos),
        *sorted(pagos.keys() - METODOS.keys()),
    ]

    def operaciones(etiqueta, registros):
        registros = registros or {}
        return (
            etiqueta,
            cantidad(registros.get("cantidad")),
            clp(registros.get("importe")),
        )

    credito = pagos.get("credito") or {}
    recepcion = []
    for metodo in directos:
        totales = recibido.get(metodo) or {}
        abono = abonos_metodo.get(metodo) or {}
        venta = pagos.get(metodo) or {}
        recepcion.append(
            (
                METODOS[metodo],
                clp(totales.get("ventas_directas", venta.get("importe"))),
                cantidad(abono.get("cantidad")),
                clp(abono.get("importe")),
                clp(totales.get("total")),
            )
        )

    contexto = {
        "id_sesion": sesion.pk,
        "comercio": envio.comercio,
        "apertura": fecha_santiago(sesion.abierta_en).strftime("%d/%m/%Y %H:%M %z"),
        "cierre": fecha_santiago(sesion.cerrada_en).strftime("%d/%m/%Y %H:%M %z"),
        "responsable_apertura": envio.responsable_apertura or DESCONOCIDO,
        "responsable_cierre": envio.responsable_cierre or DESCONOCIDO,
        "propietario": envio.responsable_apertura if sesion.propietario_id else None,
        "observaciones": sesion.observaciones_cierre,
        "clasificacion": CLASIFICACIONES.get(resumen.get("clasificacion"), DESCONOCIDO),
        "vendido": clp(resumen.get("total_vigente")),
        "abonos_recibidos": clp(abonos.get("importe")),
        "diferencia": clp(resumen.get("diferencia")),
        "ventas": [
            operaciones(
                "Ventas vigentes",
                {
                    "cantidad": resumen.get("cantidad_vigente"),
                    "importe": resumen.get("total_vigente"),
                },
            ),
            operaciones("Ventas directas", resumen.get("ventas_directas", {})),
            operaciones("Ventas fiadas", resumen.get("fiados", {})),
            operaciones(
                "Ventas anuladas",
                {
                    "cantidad": resumen.get("cantidad_anulada"),
                    "importe": resumen.get("monto_anulado"),
                },
            ),
        ],
        "ventas_metodo": [
            operaciones(METODOS.get(metodo, "Otros históricos"), pagos.get(metodo))
            for metodo in metodos_ventas
            if metodo != "credito"
            or (
                credito.get("cantidad")
                or credito.get("importe")
                or resumen.get("fiados")
            )
        ],
        "recepcion": recepcion,
        "cantidad_abonos": cantidad(abonos.get("cantidad")),
        "efectivo": [
            ("Efectivo inicial", clp(resumen.get("efectivo_inicial"))),
            ("Ventas en efectivo", clp((pagos.get("efectivo") or {}).get("importe"))),
            (
                "Abonos en efectivo",
                clp((abonos_metodo.get("efectivo") or {}).get("importe")),
            ),
            ("Ingresos adicionales", clp(resumen.get("ingresos"))),
            ("Retiros", clp(resumen.get("retiros"))),
            ("Efectivo esperado", clp(resumen.get("efectivo_esperado"))),
            ("Efectivo contado", clp(sesion.efectivo_contado)),
            ("Diferencia", clp(resumen.get("diferencia"))),
        ],
        "referencia": envio.pk,
    }
    # Los campos financieros se leen de la instantánea y los metadatos del cierre inmutable.
    fecha = fecha_santiago(sesion.cerrada_en).strftime("%d/%m/%Y")
    return {
        "asunto": f"[STOCKEX] Cierre de caja #{sesion.pk} - {fecha}",
        "texto": render_to_string("inventario/correo_cierre/mensaje.txt", contexto),
        "html": render_to_string("inventario/correo_cierre/mensaje.html", contexto),
    }
