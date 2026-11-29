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
    pagos = resumen["por_metodo"]
    abonos = resumen.get("abonos", {})
    recibido = resumen.get("recibido_por_metodo", {})
    metodos_ventas = [*METODOS.keys(), *sorted(pagos.keys() - METODOS.keys())]

    def operaciones(etiqueta, registros):
        return (
            etiqueta,
            cantidad(registros.get("cantidad")),
            clp(registros.get("importe")),
        )

    contexto = {
        "id_sesion": sesion.pk,
        "comercio": envio.comercio,
        "apertura": fecha_santiago(sesion.abierta_en).strftime("%d/%m/%Y %H:%M %z"),
        "cierre": fecha_santiago(sesion.cerrada_en).strftime("%d/%m/%Y %H:%M %z"),
        "responsable_apertura": envio.responsable_apertura,
        "responsable_cierre": envio.responsable_cierre,
        "propietario": envio.responsable_apertura if sesion.propietario_id else None,
        "observaciones": sesion.observaciones_cierre,
        "clasificacion": CLASIFICACIONES[resumen["clasificacion"]],
        "vendido": clp(resumen["total_vigente"]),
        "abonos_recibidos": clp(abonos.get("importe")),
        "diferencia": clp(resumen["diferencia"]),
        "ventas": [
            operaciones(
                "Ventas vigentes",
                {
                    "cantidad": resumen["cantidad_vigente"],
                    "importe": resumen["total_vigente"],
                },
            ),
            operaciones("Ventas directas", resumen.get("ventas_directas", {})),
            operaciones("Ventas fiadas", resumen.get("fiados", {})),
            operaciones(
                "Ventas anuladas",
                {
                    "cantidad": resumen["cantidad_anulada"],
                    "importe": resumen["monto_anulado"],
                },
            ),
        ],
        "ventas_metodo": [
            operaciones(METODOS.get(metodo, "Otros históricos"), pagos[metodo])
            for metodo in metodos_ventas
            if metodo in pagos
            and (
                metodo != "credito" or pagos[metodo]["cantidad"] or "fiados" in resumen
            )
        ],
        "recepcion": [
            (
                METODOS[metodo],
                clp(
                    recibido.get(metodo, {}).get(
                        "ventas_directas", pagos.get(metodo, {}).get("importe")
                    )
                ),
                cantidad(abonos.get("por_metodo", {}).get(metodo, {}).get("cantidad")),
                clp(abonos.get("por_metodo", {}).get(metodo, {}).get("importe")),
                clp(recibido.get(metodo, {}).get("total")),
            )
            for metodo in PagoCliente.METODOS_ABONO
        ],
        "cantidad_abonos": cantidad(abonos.get("cantidad")),
        "efectivo": [
            ("Efectivo inicial", clp(resumen["efectivo_inicial"])),
            ("Ventas en efectivo", clp(pagos["efectivo"]["importe"])),
            (
                "Abonos en efectivo",
                clp(abonos.get("por_metodo", {}).get("efectivo", {}).get("importe")),
            ),
            ("Ingresos adicionales", clp(resumen["ingresos"])),
            ("Retiros", clp(resumen["retiros"])),
            ("Efectivo esperado", clp(resumen["efectivo_esperado"])),
            ("Efectivo contado", clp(sesion.efectivo_contado)),
            ("Diferencia", clp(resumen["diferencia"])),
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
