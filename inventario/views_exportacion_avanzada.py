"""
Vistas para exportación avanzada de datos
Incluye plantillas personalizables, múltiples formatos y envío por email
"""

from django import forms
from django.core.exceptions import PermissionDenied
from django.shortcuts import render, redirect
from django.views.decorators.http import require_safe
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.db.models import Q, Sum, Count, F
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
import json
import csv
import io
from datetime import datetime, timedelta
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from .models import (
    Producto, Cliente, Venta, Cotizacion, 
    Factura, Proveedor, OrdenCompra, LogAccion
)
from .utils import es_administrador, logger

PERMISOS_EXPORTACION = {
    "productos": "inventario.view_producto",
    "ventas": "inventario.view_venta",
}
FORMATOS_PRODUCTOS = ("excel", "pdf", "csv", "json", "xml")


class FechasExportacion(forms.Form):
    fecha_desde = forms.DateField(required=False)
    fecha_hasta = forms.DateField(required=False)

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("fecha_desde"), datos.get("fecha_hasta")
        if desde and hasta and desde > hasta:
            raise forms.ValidationError("Comprueba el período de exportación.")
        return datos


def exportaciones_autorizadas(usuario):
    return {
        tipo
        for tipo, permiso in PERMISOS_EXPORTACION.items()
        if usuario.has_perm(permiso)
    }


@login_required
@require_safe
def exportacion_avanzada(request):
    if not es_administrador(request.user):
        return redirect("inicio")
    tipos = exportaciones_autorizadas(request.user)
    if not tipos:
        raise PermissionDenied
    return render(request, "inventario/exportacion_avanzada.html", {"tipos": tipos})


@login_required
@require_safe
def exportar_datos_avanzado(request):
    if not es_administrador(request.user):
        raise PermissionDenied
    tipo = request.GET.get("tipo", "productos")
    if tipo not in PERMISOS_EXPORTACION:
        return JsonResponse(
            {"error": "Tipo de datos sin exportación disponible."}, status=400
        )
    if tipo not in exportaciones_autorizadas(request.user):
        raise PermissionDenied
    formatos = FORMATOS_PRODUCTOS if tipo == "productos" else ("json",)
    formato = request.GET.get("formato", formatos[0])
    if formato not in formatos:
        return JsonResponse(
            {"error": "Formato sin exportación disponible."}, status=400
        )
    fechas = FechasExportacion({} if tipo == "productos" else request.GET)
    if not fechas.is_valid():
        return JsonResponse(
            {"error": "Comprueba las fechas de exportación."}, status=400
        )
    exportar = {
        "json": exportar_json,
        "xml": exportar_xml,
        "excel": exportar_excel_avanzado,
        "pdf": exportar_pdf_avanzado,
        "csv": exportar_csv_avanzado,
    }[formato]
    try:
        return exportar(
            request,
            tipo,
            fechas.cleaned_data["fecha_desde"],
            fechas.cleaned_data["fecha_hasta"],
            request.GET.get("incluir_inactivos") in ("true", "on"),
        )
    except Exception:
        logger.exception("No se pudo completar la exportación.")
        return JsonResponse(
            {"error": "No se pudo completar la exportación."}, status=500
        )


def exportar_json(request, tipo_datos, fecha_desde, fecha_hasta, incluir_inactivos):
    """Exporta datos en formato JSON"""
    datos = {}
    
    if tipo_datos == 'productos':
        productos = Producto.objects.all()
        if not incluir_inactivos:
            productos = productos.filter(activo=True)
        productos = productos.select_related('categoria')
        
        datos['productos'] = [
            {
                'id': p.id,
                'nombre': p.nombre,
                'sku': p.sku,
                'categoria': p.categoria.nombre if p.categoria else None,
                'precio': float(p.precio),
                'precio_compra': float(p.precio_compra) if p.precio_compra else None,
                'stock': p.stock,
                'stock_minimo': p.stock_minimo,
                'descripcion': p.descripcion,
                'activo': p.activo,
            }
            for p in productos
        ]
    
    elif tipo_datos == 'ventas':
        ventas = Venta.objects.filter(cancelada=False).select_related('cliente', 'usuario')
        if fecha_desde:
            ventas = ventas.filter(fecha__date__gte=fecha_desde)
        if fecha_hasta:
            ventas = ventas.filter(fecha__date__lte=fecha_hasta)
        
        datos['ventas'] = [
            {
                'id': v.id,
                'numero_venta': v.numero_venta,
                'cliente': v.cliente.nombre if v.cliente else None,
                'total': float(v.total),
                'fecha': v.fecha.isoformat(),
                'metodo_pago': v.metodo_pago,
            }
            for v in ventas
        ]
    
    response = HttpResponse(json.dumps(datos, indent=2, ensure_ascii=False), content_type='application/json')
    response['Content-Disposition'] = f'attachment; filename="{tipo_datos}_{datetime.now().strftime("%Y%m%d")}.json"'
    return response

def exportar_xml(request, tipo_datos, fecha_desde, fecha_hasta, incluir_inactivos):
    """Exporta datos en formato XML"""
    from xml.etree.ElementTree import Element, SubElement, tostring
    
    root = Element('datos')
    root.set('tipo', tipo_datos)
    root.set('fecha_exportacion', datetime.now().isoformat())
    
    if tipo_datos == 'productos':
        productos = Producto.objects.all()
        if not incluir_inactivos:
            productos = productos.filter(activo=True)
        
        productos_elem = SubElement(root, 'productos')
        for p in productos:
            prod_elem = SubElement(productos_elem, 'producto')
            SubElement(prod_elem, 'id').text = str(p.id)
            SubElement(prod_elem, 'nombre').text = p.nombre
            SubElement(prod_elem, 'sku').text = p.sku or ''
            SubElement(prod_elem, 'precio').text = str(p.precio)
            SubElement(prod_elem, 'stock').text = str(p.stock)
    
    xml_str = tostring(root, encoding='utf-8').decode('utf-8')
    response = HttpResponse(xml_str, content_type='application/xml')
    response['Content-Disposition'] = f'attachment; filename="{tipo_datos}_{datetime.now().strftime("%Y%m%d")}.xml"'
    return response

def exportar_excel_avanzado(request, tipo_datos, fecha_desde, fecha_hasta, incluir_inactivos):
    """Exporta datos a Excel con formato avanzado"""
    wb = Workbook()
    ws = wb.active
    ws.title = tipo_datos.title()
    
    if tipo_datos == 'productos':
        productos = Producto.objects.all()
        if not incluir_inactivos:
            productos = productos.filter(activo=True)
        productos = productos.select_related('categoria').order_by('nombre')
        
        headers = ['SKU', 'Nombre', 'Categoría', 'Precio', 'Precio Compra', 'Stock', 'Stock Mínimo', 'Valor Inventario', 'Activo']
        ws.append(headers)
        
        for producto in productos:
            ws.append([
                producto.sku or '',
                producto.nombre,
                producto.categoria.nombre if producto.categoria else '',
                producto.precio,
                producto.precio_compra or 0,
                producto.stock,
                producto.stock_minimo,
                producto.valor_inventario,
                'Sí' if producto.activo else 'No'
            ])
    
    # Estilo de encabezados
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{tipo_datos}_{datetime.now().strftime("%Y%m%d")}.xlsx"'
    wb.save(response)
    return response

def exportar_pdf_avanzado(request, tipo_datos, fecha_desde, fecha_hasta, incluir_inactivos):
    """Exporta datos a PDF con formato avanzado"""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    elements = []
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=20,
        textColor=colors.HexColor('#667eea'),
        spaceAfter=20,
        alignment=1
    )
    
    elements.append(Paragraph(f"Reporte de {tipo_datos.title()}", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    if tipo_datos == 'productos':
        productos = Producto.objects.all()
        if not incluir_inactivos:
            productos = productos.filter(activo=True)
        productos = productos.select_related('categoria')
        
        data = [['SKU', 'Nombre', 'Categoría', 'Precio', 'Stock']]
        for producto in productos:
            data.append([
                producto.sku or '-',
                producto.nombre[:30],
                (producto.categoria.nombre[:15] if producto.categoria else '-'),
                f"${producto.precio:,.0f}",
                str(producto.stock)
            ])
    
    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))
    
    elements.append(table)
    doc.build(elements)
    
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{tipo_datos}_{datetime.now().strftime("%Y%m%d")}.pdf"'
    return response

def exportar_csv_avanzado(request, tipo_datos, fecha_desde, fecha_hasta, incluir_inactivos):
    """Exporta datos a CSV con opciones avanzadas"""
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{tipo_datos}_{datetime.now().strftime("%Y%m%d")}.csv"'
    
    writer = csv.writer(response)
    
    if tipo_datos == 'productos':
        productos = Producto.objects.all()
        if not incluir_inactivos:
            productos = productos.filter(activo=True)
        productos = productos.select_related('categoria')
        
        writer.writerow(['SKU', 'Nombre', 'Categoría', 'Precio', 'Stock', 'Stock Mínimo'])
        for producto in productos:
            writer.writerow([
                producto.sku or '',
                producto.nombre,
                producto.categoria.nombre if producto.categoria else '',
                producto.precio,
                producto.stock,
                producto.stock_minimo
            ])
    
    return response
