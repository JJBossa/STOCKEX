# Vistas adicionales para las nuevas funcionalidades
from django.shortcuts import render, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST
import csv
import io
import json
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from .access import permiso_requerido
from .models import Producto, HistorialCambio
from .navegacion_productos import contexto_listado_productos
from .forms import ProductoForm, CategoriaForm
from .utils import es_administrador, registrar_cambio, logger
from .views_administracion import acceso_estadisticas_heredado

dashboard = acceso_estadisticas_heredado

@login_required
@require_POST
def guardar_orden_dashboard(request):
    """Guarda el orden de los widgets del dashboard"""
    try:
        data = json.loads(request.body)
        orden = data.get('orden', [])
        
        # Guardar en perfil de usuario o en sesión
        if hasattr(request.user, 'userprofile'):
            request.user.userprofile.dashboard_config = {'orden': orden}
            request.user.userprofile.save()
        else:
            # Guardar en sesión como fallback
            request.session['dashboard_widgets_order'] = orden
        
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

@login_required
def detalle_producto(request, producto_id):
    """Vista de detalles de un producto"""
    # Optimización: usar select_related y prefetch_related
    producto = get_object_or_404(
        Producto.objects.select_related("categoria"), id=producto_id
    )
    es_admin = es_administrador(request.user)
    historial = HistorialCambio.objects.filter(producto=producto).select_related(
        "usuario"
    )
    if not es_admin:
        historial = historial.exclude(campo_modificado="precio_compra")

    contexto = contexto_listado_productos(request.GET)
    context = {
        "producto": producto,
        "historial": historial.order_by("-fecha")[:10],
        "es_admin": es_admin,
        "url_productos": reverse("productos", query=contexto),
        "url_editar": reverse(
            "editar_producto", args=[producto_id], query={**contexto, "origen": "ficha"}
        ),
    }

    return render(request, "inventario/detalle_producto.html", context)


@permiso_requerido("inventario.view_producto")
def exportar_excel(request):
    """Exporta productos a Excel"""
    # Optimización: usar select_related para evitar N+1 queries
    productos = Producto.objects.filter(activo=True).select_related('categoria').order_by('nombre')
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Productos"
    
    # Encabezados
    headers = ['SKU', 'Nombre', 'Categoría', 'Precio', 'Stock', 'Stock Mínimo', 'Valor Inventario', 'Descripción']
    ws.append(headers)
    
    # Estilo para encabezados
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    
    # Datos
    for producto in productos:
        ws.append([
            producto.sku or '',
            producto.nombre,
            producto.categoria.nombre if producto.categoria else '',
            producto.precio,
            producto.stock,
            producto.stock_minimo,
            producto.valor_inventario,
            producto.descripcion or ''
        ])
    
    # Ajustar ancho de columnas
    column_widths = [15, 30, 20, 12, 10, 12, 15, 40]
    for i, width in enumerate(column_widths, 1):
        ws.column_dimensions[chr(64 + i)].width = width
    
    # Crear respuesta
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="productos.xlsx"'
    
    wb.save(response)
    return response


@permiso_requerido("inventario.view_producto")
def exportar_pdf(request):
    """Exporta productos a PDF"""
    # Optimización: usar select_related para evitar N+1 queries
    productos = Producto.objects.filter(activo=True).select_related('categoria').order_by('nombre')
    
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    elements = []
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#667eea'),
        spaceAfter=30,
        alignment=1
    )
    
    # Título
    elements.append(Paragraph("Lista de Productos", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    # Tabla de datos
    data = [['SKU', 'Nombre', 'Categoría', 'Precio', 'Stock']]
    
    for producto in productos:
        data.append([
            producto.sku or '-',
            producto.nombre[:30],
            producto.categoria.nombre[:15] if producto.categoria else '-',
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
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
    ]))
    
    elements.append(table)
    doc.build(elements)
    
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="productos.pdf"'
    return response


@permiso_requerido("inventario.view_producto")
def exportar_csv(request):
    """Exporta productos a CSV"""
    # Optimización: usar select_related para evitar N+1 queries
    productos = Producto.objects.filter(activo=True).select_related('categoria').order_by('nombre')
    
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="productos.csv"'
    
    writer = csv.writer(response)
    writer.writerow(['SKU', 'Nombre', 'Categoría', 'Precio', 'Stock', 'Stock Mínimo', 'Descripción'])
    
    for producto in productos:
        writer.writerow([
            producto.sku or '',
            producto.nombre,
            producto.categoria.nombre if producto.categoria else '',
            producto.precio,
            producto.stock,
            producto.stock_minimo,
            producto.descripcion or ''
        ])
    
    return response
