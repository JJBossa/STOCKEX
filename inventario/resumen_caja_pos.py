from django.utils import timezone

from .bloqueo_caja import sesion_activa
from .historial_ventas import resumir_ventas
from .models import Venta

METODOS_POS = {
    "efectivo": "Efectivo",
    "tarjeta": "Tarjeta",
    "transferencia": "Transferencia",
    "credito": "Fiado",
}
METODOS_HISTORICOS = {"mixto": "Mixto"}


class ResumenCajaInestable(Exception):
    pass


def resumen_caja_pos(usuario):
    cajas = sesion_activa(usuario).values_list("pk", "version_resumen")
    for _ in range(2):
        caja = cajas.first()
        consulta = {
            "usuario_id": str(usuario.pk),
            "abierta": caja is not None,
            "sesion_caja_id": caja[0] if caja else None,
            "version_resumen": caja[1] if caja else None,
            "consultado_en": timezone.now(),
            "resumen": None,
        }
        if caja is None:
            return consulta

        ventas = Venta.objects.filter(sesion_caja_id=caja[0], usuario=usuario)
        totales = resumir_ventas(ventas)
        recientes = list(
            ventas.order_by("-fecha", "-pk").values(
                "id", "numero_venta", "fecha", "metodo_pago", "total", "cancelada"
            )[:5]
        )
        # Registro, anulación y limpieza invalidan la versión en la misma transacción.
        # Una lectura nueva confirma que ni esas ventas ni la caja activa cambiaron.
        if cajas.first() != caja:
            continue

        pagos = {pago.metodo: pago for pago in totales.pagos}
        otros = [pago for metodo, pago in pagos.items() if metodo not in METODOS_POS]
        desglose = {metodo: str(pagos[metodo].total) for metodo in METODOS_POS}
        if any(pago.cantidad for pago in otros):
            desglose["otros"] = str(sum(pago.total for pago in otros))
        for venta in recientes:
            metodo = venta.pop("metodo_pago")
            venta["metodo"] = METODOS_POS.get(
                metodo, METODOS_HISTORICOS.get(metodo, "Otro histórico")
            )
            venta["total"] = str(int(venta["total"]))
        consulta["resumen"] = {
            "total": str(totales.total_vigente),
            "cantidad": totales.cantidad_vigente,
            "pagos": desglose,
            "recientes": recientes,
        }
        return consulta

    raise ResumenCajaInestable
