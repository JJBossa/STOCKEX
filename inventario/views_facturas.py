import logging

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Count, Q
from django.core.paginator import Paginator
from django.http import JsonResponse
from .access import operaciones_financieras_suspendidas, permiso_requerido
from .models import Factura, ItemFactura, Proveedor, Producto
from .forms_facturas import FacturaForm, ItemFacturaForm, ProveedorForm
from .utils_ocr import extraer_texto_ocr, extraer_items_factura
from .utils import es_administrador
from django.conf import settings
from django.core.exceptions import PermissionDenied

logger = logging.getLogger(__name__)


@permiso_requerido("inventario.view_factura", administrativo=True)
def listar_facturas(request):
    """Lista todas las facturas"""
    facturas = Factura.objects.all().order_by('-fecha_subida')

    # Filtros
    estado = request.GET.get('estado', '')
    if estado:
        facturas = facturas.filter(estado=estado)

    proveedor_id = request.GET.get("proveedor", "")
    if proveedor_id.isascii() and proveedor_id.isdecimal() and len(proveedor_id) <= 10:
        facturas = facturas.filter(proveedor_id=proveedor_id)

    # Paginación
    paginator = Paginator(facturas, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    proveedores = Proveedor.objects.all().order_by('nombre')

    context = {
        'facturas': page_obj,
        'proveedores': proveedores,
        'estado_filtro': estado,
        'proveedor_filtro': proveedor_id,
        'es_admin': es_administrador(request.user),
    }

    return render(request, 'inventario/listar_facturas.html', context)


@login_required
def subir_factura(request):
    """Vista para subir una nueva factura"""
    if not es_administrador(request.user):
        messages.error(request, 'No tienes permisos para realizar esta acción.')
        return redirect("inicio")
    if not request.user.has_perm("inventario.add_factura"):
        raise PermissionDenied

    if request.method == 'POST':
        form = FacturaForm(request.POST, request.FILES)
        if form.is_valid():
            factura = form.save(commit=False)
            factura.save()  # Guardar primero para tener el archivo disponible

            texto_extraido = ""
            usar_celery = not getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False)
            if usar_celery:
                try:
                    from .tasks import procesar_factura_ocr_async

                    procesar_factura_ocr_async.delay(factura.id)
                except Exception:
                    logger.exception(
                        "No se pudo poner en cola la lectura de la factura."
                    )
                    usar_celery = False
            if usar_celery:
                messages.info(
                    request,
                    "Factura guardada como borrador. La lectura automática está en curso.",
                )
            else:
                try:
                    texto_extraido = extraer_texto_ocr(factura.archivo.path)
                    factura.texto_extraido = texto_extraido
                    factura.save()
                    items_detectados = (
                        extraer_items_factura(texto_extraido) if texto_extraido else []
                    )
                except Exception:
                    logger.exception("Falló la lectura de la factura guardada.")
                    items_detectados = []

                guardadas = 0
                for item in items_detectados:
                    try:
                        ItemFactura.objects.create(
                            factura=factura,
                            nombre_producto=item["nombre"],
                            cantidad=item["cantidad"],
                            precio_unitario=item["precio"],
                            subtotal=item["cantidad"] * item["precio"],
                        )
                        guardadas += 1
                    except Exception:
                        logger.exception(
                            "No se pudo guardar una línea detectada en la factura."
                        )
                if guardadas:
                    messages.success(
                        request,
                        f"Factura guardada como borrador. Revisa las líneas detectadas ({guardadas}).",
                    )
                if not guardadas or guardadas < len(items_detectados):
                    messages.info(
                        request,
                        "Puedes revisar la factura y completar las líneas manualmente.",
                    )

            if request.user.has_perm("inventario.change_factura"):
                return redirect("editar_factura", factura_id=factura.id)
            if request.user.has_perm("inventario.view_factura"):
                return redirect("detalle_factura", factura_id=factura.id)
            return redirect("inicio")
    else:
        form = FacturaForm()

    return render(request, 'inventario/subir_factura.html', {
        'form': form,
        'es_admin': True,
    })

@login_required
def editar_factura(request, factura_id):
    """Vista para editar y confirmar items de una factura"""
    if not es_administrador(request.user):
        messages.error(request, 'No tienes permisos para realizar esta acción.')
        return redirect("inicio")
    if not request.user.has_perm("inventario.change_factura"):
        raise PermissionDenied

    factura = get_object_or_404(Factura, id=factura_id)
    items = factura.items.select_related("producto")
    productos = list(
        Producto.objects.filter(activo=True)
        .order_by("nombre")
        .values_list("pk", "nombre")
    )
    post = request.POST if request.method == "POST" else {}
    if "confirmar" in post:
        return operaciones_financieras_suspendidas()

    guardar = "guardar_items" in post
    agregar = "agregar_item" in post
    lineas = [
        (
            item,
            ItemFacturaForm(
                post if guardar else None,
                instance=item,
                prefix=str(item.pk),
                opciones_productos=productos,
            ),
        )
        for item in items
    ]
    nueva = ItemFacturaForm(
        post if agregar else None, prefix="nuevo", opciones_productos=productos
    )
    if guardar and all([linea.is_valid() for _, linea in lineas]):
        for _, linea in lineas:
            linea.save()
        factura.total = items.aggregate(total=Sum("subtotal"))["total"] or 0
        factura.save()
        messages.success(request, "Cambios de la factura guardados.")
        return redirect("editar_factura", factura_id=factura.pk)
    if agregar and nueva.is_valid():
        item = nueva.save(commit=False)
        item.factura = factura
        item.save()
        messages.success(request, "Línea agregada a la factura.")
        return redirect("editar_factura", factura_id=factura.pk)

    return render(
        request,
        "inventario/editar_factura.html",
        {"factura": factura, "lineas": lineas, "nueva": nueva, "es_admin": True},
        status=400 if guardar or agregar else 200,
    )


@permiso_requerido("inventario.view_factura", administrativo=True)
def detalle_factura(request, factura_id):
    """Vista de detalle de una factura"""
    factura = get_object_or_404(Factura, id=factura_id)
    items = factura.items.all()

    context = {
        'factura': factura,
        'items': items,
        'es_admin': es_administrador(request.user),
    }

    return render(request, 'inventario/detalle_factura.html', context)


@login_required
def eliminar_factura(request, factura_id):
    """Elimina una factura"""
    if not es_administrador(request.user):
        messages.error(request, 'No tienes permisos para realizar esta acción.')
        return redirect("inicio")
    if not request.user.has_perm("inventario.delete_factura"):
        raise PermissionDenied

    factura = get_object_or_404(Factura, id=factura_id)

    if request.method == 'POST':
        # Eliminar archivo
        if factura.archivo:
            try:
                import os
                from django.conf import settings
                file_path = settings.MEDIA_ROOT / factura.archivo.name
                if file_path.exists():
                    os.remove(file_path)
            except:
                pass

        factura.delete()
        messages.success(request, "Factura eliminada exitosamente.")
        return redirect("listar_facturas")

    return render(
        request,
        "inventario/eliminar_factura.html",
        {
            "factura": factura,
            "es_admin": True,
        },
    )


@permiso_requerido("inventario.view_proveedor", administrativo=True)
def gestionar_proveedores(request):
    """Gestionar proveedores"""
    proveedores = list(Proveedor.objects.order_by("nombre"))
    alta = ProveedorForm()
    edicion = None

    if request.method == "POST":
        if "agregar" in request.POST:
            if not request.user.has_perm("inventario.add_proveedor"):
                raise PermissionDenied
            alta = ProveedorForm(request.POST)
            if alta.is_valid():
                alta.save()
                messages.success(request, "Proveedor agregado exitosamente.")
                return redirect("gestionar_proveedores")
        elif "editar" in request.POST:
            if not request.user.has_perm("inventario.change_proveedor"):
                raise PermissionDenied
            proveedor_id = request.POST.get("proveedor_id")
            proveedor = get_object_or_404(Proveedor, id=proveedor_id)
            edicion = ProveedorForm(
                request.POST, instance=proveedor, auto_id=f"proveedor-{proveedor.pk}-%s"
            )
            if edicion.is_valid():
                edicion.save()
                messages.success(request, "Proveedor actualizado exitosamente.")
                return redirect("gestionar_proveedores")
        elif "eliminar" in request.POST:
            if not request.user.has_perm("inventario.delete_proveedor"):
                raise PermissionDenied
            proveedor_id = request.POST.get("proveedor_id")
            proveedor = get_object_or_404(Proveedor, id=proveedor_id)
            proveedor.delete()
            messages.success(request, "Proveedor eliminado exitosamente.")
            return redirect("gestionar_proveedores")

    return render(
        request,
        "inventario/gestionar_proveedores.html",
        {
            "proveedores": proveedores,
            "form": alta,
            "edicion_id": edicion.instance.pk if edicion else None,
            "formularios_edicion": [
                (
                    proveedor,
                    (
                        edicion
                        if edicion and edicion.instance.pk == proveedor.pk
                        else ProveedorForm(
                            instance=proveedor, auto_id=f"proveedor-{proveedor.pk}-%s"
                        )
                    ),
                )
                for proveedor in proveedores
            ],
            "es_admin": True,
        },
    )


@permiso_requerido("inventario.view_producto")
def buscar_producto_codigo_barras(request):
    """
    API endpoint para buscar producto por código de barras (SKU).
    Usado por el escáner de códigos de barras.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    codigo = request.POST.get('codigo', '').strip()
    
    if not codigo:
        return JsonResponse({'error': 'Código de barras requerido'}, status=400)
    
    try:
        # Buscar por SKU (código de barras)
        producto = Producto.objects.get(sku=codigo, activo=True)
        return JsonResponse({
            'encontrado': True,
            'producto': {
                'id': producto.id,
                'nombre': producto.nombre,
                'precio': float(producto.precio),
                'stock': producto.stock,
                'categoria': producto.categoria.nombre if producto.categoria else None,
            }
        })
    except Producto.DoesNotExist:
        return JsonResponse({
            'encontrado': False,
            'mensaje': f'Producto con código {codigo} no encontrado'
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
