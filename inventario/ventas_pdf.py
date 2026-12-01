from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .templatetags.ventas_tags import clp

SANTIAGO = ZoneInfo("America/Santiago")


def generar_comprobante(venta, *, items=None):
    archivo = BytesIO()
    normal = ParagraphStyle("Texto", fontName="Helvetica", fontSize=10, leading=14)
    titulo = ParagraphStyle(
        "Título",
        parent=normal,
        fontName="Helvetica-Bold",
        alignment=TA_CENTER,
        fontSize=16,
        leading=20,
    )
    numero = ParagraphStyle("Importe", parent=normal, alignment=TA_RIGHT)

    def parrafo(texto, estilo=normal):
        return Paragraph(escape(str(texto)), estilo)

    fecha = timezone.localtime(venta.fecha, SANTIAGO)
    elementos = [
        parrafo("BOTILLERÍA LA PREVIA", titulo),
        parrafo("Lautaro 948 · Santa Juana, Chile"),
        parrafo("Teléfono: +56956499437"),
        Spacer(1, 6 * mm),
        parrafo("Comprobante interno de venta", titulo),
        parrafo(f"Venta: {venta.numero_venta}"),
        parrafo(f"Fecha y hora: {fecha:%d/%m/%Y %H:%M} (America/Santiago)"),
        parrafo(f"Medio de pago: {venta.get_metodo_pago_display()}"),
    ]
    if venta.usuario_id:
        elementos.append(parrafo(f"Vendedor: {venta.usuario.get_username()}"))
    if venta.modalidad in venta.Modalidad.values:
        elementos.append(parrafo(f"Modalidad: {venta.get_modalidad_display()}"))
    if venta.es_credito or venta.metodo_pago == "credito":
        elementos.append(
            parrafo("Venta a crédito. El comprobante registra la venta original.")
        )
    elementos.append(Spacer(1, 6 * mm))

    filas = [
        [
            parrafo(titulo)
            for titulo in ("Cant.", "Producto", "Precio unitario", "Subtotal")
        ]
    ]
    for item in venta.items.all() if items is None else items:
        filas.append(
            [
                parrafo(item.cantidad),
                parrafo(item.nombre_producto),
                parrafo(clp(item.precio_unitario), numero),
                parrafo(clp(item.subtotal), numero),
            ]
        )
    if len(filas) > 1:
        tabla = Table(
            filas, colWidths=[18 * mm, 72 * mm, 37 * mm, 37 * mm], repeatRows=1
        )
        tabla.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6F1F7")),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#536B77")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        elementos.extend([tabla, Spacer(1, 6 * mm)])
    else:
        elementos.append(parrafo("Sin líneas de producto registradas."))

    if len(filas) > 1 or venta.descuento:
        elementos.append(parrafo(f"Subtotal: {clp(venta.subtotal)}", numero))
    if venta.descuento:
        elementos.append(parrafo(f"Descuento: {clp(venta.descuento)}", numero))
    elementos.append(parrafo(f"Total CLP: {clp(venta.total)}", numero))
    if venta.metodo_pago in {"efectivo", "mixto"} and venta.monto_recibido > 0:
        elementos.extend(
            [
                parrafo(f"Recibido: {clp(venta.monto_recibido)}", numero),
                parrafo(f"Vuelto: {clp(venta.cambio)}", numero),
            ]
        )
    elementos.extend(
        [
            Spacer(1, 6 * mm),
            parrafo(
                "Documento interno sin validez tributaria. No es una boleta electrónica autorizada por el SII."
            ),
        ]
    )
    SimpleDocTemplate(
        archivo,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="Comprobante interno · La Previa",
    ).build(elementos)
    archivo.seek(0)
    return archivo
