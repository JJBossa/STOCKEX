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


def generar_pdf(cotizacion, *, termica, items=None):
    archivo = BytesIO()
    pagina = (80 * mm, 300 * mm) if termica else A4
    margen = (3 if termica else 16) * mm
    ancho = pagina[0] - 2 * margen - 12  # Relleno lateral del Frame de ReportLab.
    texto = ParagraphStyle(
        "Texto",
        fontName="Helvetica",
        fontSize=8 if termica else 10,
        leading=10 if termica else 13,
        splitLongWords=True,
        spaceAfter=3,
    )
    titulo = ParagraphStyle(
        "Título",
        parent=texto,
        alignment=TA_CENTER,
        fontName="Helvetica-Bold",
        fontSize=11 if termica else 16,
        leading=15 if termica else 19,
    )
    numero = ParagraphStyle("Importe", parent=texto, alignment=TA_RIGHT)
    encabezado = ParagraphStyle("Columna", parent=texto, fontName="Helvetica-Bold")

    def parrafo(valor, estilo=texto):
        escapado = escape(str(valor)).replace("\n", "<br/>")
        return Paragraph(escapado, estilo)

    vendedor = cotizacion.usuario
    responsable = (
        (vendedor.get_full_name() or vendedor.username) if vendedor else "Sin asignar"
    )
    emision = timezone.localtime(
        cotizacion.fecha_creacion, ZoneInfo("America/Santiago")
    )
    elementos = [
        parrafo("BOTILLERÍA LA PREVIA", titulo),
        parrafo("Lautaro 948 · Santa Juana, Chile"),
        parrafo("Cotización", titulo),
        parrafo(f"Número: {cotizacion.numero_cotizacion}"),
        parrafo(f"Emisión: {emision:%d/%m/%Y %H:%M}"),
        parrafo(f"Válida hasta: {cotizacion.fecha_vencimiento:%d/%m/%Y}"),
        parrafo(f"Estado: {cotizacion.estado_visible}"),
        parrafo(f"Vendedor: {responsable}"),
        parrafo(f"Cliente: {cotizacion.cliente_nombre or 'Sin identificar'}"),
    ]
    for etiqueta, dato in (
        ("Contacto", cotizacion.cliente_contacto),
        ("Teléfono", cotizacion.cliente_telefono),
        ("Correo", cotizacion.cliente_email),
    ):
        if dato:
            elementos.append(parrafo(f"{etiqueta}: {dato}"))
    elementos.append(Spacer(1, 3 * mm))

    filas = [
        [
            parrafo(etiqueta, encabezado)
            for etiqueta in ("Cant.", "Producto", "Precio", "Subtotal")
        ]
    ]
    for item in cotizacion.items.all() if items is None else items:
        filas.append(
            [
                parrafo(item.cantidad),
                parrafo(item.nombre_producto),
                parrafo(clp(item.precio_unitario), numero),
                parrafo(clp(item.subtotal), numero),
            ]
        )
    tabla = Table(
        filas,
        colWidths=[ancho * fraccion for fraccion in (0.13, 0.42, 0.22, 0.23)],
        repeatRows=1,
        hAlign="LEFT",
        splitByRow=True,
    )
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6F1F7")),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#536B77")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    elementos.extend(
        [
            tabla,
            Spacer(1, 3 * mm),
            parrafo(f"Subtotal: {clp(cotizacion.subtotal)}", numero),
            parrafo(f"Descuento: {clp(cotizacion.descuento)}", numero),
            parrafo(f"Total CLP: {clp(cotizacion.total)}", numero),
        ]
    )
    if cotizacion.notas:
        elementos.extend([parrafo("Notas", encabezado), parrafo(cotizacion.notas)])
    elementos.append(parrafo("Cotización sin validez tributaria."))

    def pie(canvas, documento):
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(pagina[0] - margen, margen, f"Página {documento.page}")

    documento = SimpleDocTemplate(
        archivo,
        pagesize=pagina,
        leftMargin=margen,
        rightMargin=margen,
        topMargin=7 * mm,
        bottomMargin=8 * mm,
        title="Cotización · La Previa",
    )
    documento.build(elementos, onFirstPage=pie, onLaterPages=pie)
    archivo.seek(0)
    return archivo
