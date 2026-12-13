import logging

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import logout
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.urls import reverse
from django.utils import timezone
from django.http import JsonResponse
from django.db.models import CharField
from django.db.models.functions import Lower, Replace
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.core.exceptions import ValidationError
from .models import Producto, MovimientoStock
from .forms import ProductoForm, CategoriaForm
from .forms import FormularioInicioSesion
from .utils import es_administrador, registrar_cambio
from .access import permiso_requerido
from .bloqueo_caja import bloquear_caja
from .navegacion_productos import contexto_listado_productos
from .preferencias_operativas import destino_al_entrar, destino_siguiente
from .sesion_web import iniciar_sesion
from .views_administracion import inicio_administrativo
from .views_operaciones import inicio_operativo

logger = logging.getLogger(__name__)


@never_cache
@sensitive_post_parameters("password")
@csrf_protect
def login_view(request, administracion=False):
    siguiente = request.POST.get("next", request.GET.get("next", ""))
    if administracion and not siguiente:
        siguiente = reverse("admin:index")
    if request.user.is_authenticated and (not administracion or request.user.is_staff):
        return redirect(destino_siguiente(request, request.user, siguiente) or "inicio")
    clase_formulario = (
        AdminAuthenticationForm if administracion else FormularioInicioSesion
    )
    formulario = clase_formulario(
        request, data=request.POST if request.method == "POST" else None
    )
    if request.method == "POST" and formulario.is_valid():
        usuario = formulario.get_user()
        iniciar_sesion(request, usuario)
        return redirect(destino_al_entrar(request, usuario, siguiente))
    request.user = AnonymousUser()
    return render(
        request, "inventario/login.html", {"form": formulario, "next": siguiente}
    )


@require_POST
@csrf_protect
@login_required
def logout_view(request):
    logout(request)
    return redirect('login')

# registrar_cambio ahora está en utils.py

@permiso_requerido('inventario.add_producto', administrativo=True)
@transaction.atomic
def agregar_producto(request):
    """Vista para agregar un nuevo producto (requiere permiso de Django)"""
    contexto = contexto_listado_productos(request.GET)
    if request.method == 'POST':
        bloquear_caja()
        form = ProductoForm(request.POST, request.FILES)
        if form.is_valid():
            producto = form.save(commit=False)
            producto._request_user = request.user  # Pasar usuario para señales
            producto.save()
            registrar_cambio(
                producto,
                request.user,
                "crear",
                descripcion=f"Producto creado: {producto.nombre}",
            )
            messages.success(request, "Producto agregado correctamente")
            contexto.pop("fila", None)
            return redirect(reverse("productos", query=contexto))
    else:
        form = ProductoForm()

    return render(
        request,
        "inventario/agregar_producto.html",
        {
            "form": form,
            "es_admin": True,
            "url_productos": reverse("productos", query=contexto),
        },
    )


@permiso_requerido("inventario.change_producto", administrativo=True)
@transaction.atomic
def editar_producto(request, producto_id):
    """Vista para editar un producto existente (requiere permiso de Django)"""
    if request.method == "POST":
        # Serializa las asignaciones equivalentes antes de consultar sus propietarios.
        bloquear_caja()
    producto = get_object_or_404(Producto, id=producto_id)
    producto_original = Producto.objects.get(id=producto_id)
    contexto = contexto_listado_productos(request.GET)
    url_productos = reverse("productos", query=contexto)
    origen = request.GET.get("origen")
    ficha_origen = {"consulta": "consultar_producto", "ficha": "detalle_producto"}.get(
        origen
    )
    if ficha_origen == "consultar_producto" and not producto.activo:
        ficha_origen = None
    url_cancelar = (
        reverse(ficha_origen, args=[producto_id], query=contexto)
        if ficha_origen
        else url_productos
    )
    
    if request.method == 'POST':
        # Verificar si se quiere eliminar la imagen
        if 'eliminar_imagen' in request.POST:
            if producto.imagen:
                try:
                    import os
                    from django.conf import settings
                    old_image_path = settings.MEDIA_ROOT / producto.imagen.name
                    if old_image_path.exists():
                        os.remove(old_image_path)
                    producto.imagen = None
                    producto._request_user = request.user  # Pasar usuario para señales
                    producto.save()
                    registrar_cambio(producto, request.user, 'editar', 'imagen', 'Imagen eliminada', 'Sin imagen')
                    messages.success(request, 'Imagen eliminada exitosamente.')
                except Exception:
                    logger.exception("No se pudo eliminar la imagen del producto.")
                    messages.error(
                        request,
                        "No se pudo eliminar la imagen. Vuelve a intentarlo desde el producto.",
                    )
            else:
                messages.warning(request, "El producto no tiene imagen para eliminar.")
            if ficha_origen:
                contexto["origen"] = origen
            return redirect(
                reverse("editar_producto", args=[producto_id], query=contexto)
            )

        form = ProductoForm(request.POST, request.FILES, instance=producto)
        if form.is_valid():
            # Registrar cambios en campos
            cambios = []
            if producto_original.nombre != form.cleaned_data['nombre']:
                registrar_cambio(producto, request.user, 'editar', 'nombre', producto_original.nombre, form.cleaned_data['nombre'])
            if producto_original.precio != form.cleaned_data['precio']:
                registrar_cambio(producto, request.user, 'editar', 'precio', producto_original.precio, form.cleaned_data['precio'])
            if producto_original.stock != form.cleaned_data['stock']:
                registrar_cambio(producto, request.user, 'stock', 'stock', producto_original.stock, form.cleaned_data['stock'])
            
            # Si se sube una nueva imagen, eliminar la anterior si existe
            if 'imagen' in request.FILES and producto.imagen:
                try:
                    import os
                    from django.conf import settings
                    old_image_path = settings.MEDIA_ROOT / producto.imagen.name
                    if old_image_path.exists():
                        os.remove(old_image_path)
                except:
                    pass
            
            producto = form.save(commit=False)
            producto._request_user = request.user  # Pasar usuario para señales
            producto.save()
            messages.success(request, "Producto actualizado correctamente")
            contexto.pop("fila", None)
            return redirect(reverse("productos", query=contexto))
    else:
        form = ProductoForm(instance=producto)

    return render(
        request,
        "inventario/editar_producto.html",
        {
            "form": form,
            "producto": producto,
            "producto_original": producto_original,
            "es_admin": True,
            "url_productos": url_productos,
            "url_cancelar": url_cancelar,
        },
    )


@permiso_requerido("inventario.delete_producto", administrativo=True)
def eliminar_producto(request, producto_id):
    """Vista para eliminar un producto (requiere permiso de Django)"""
    producto = get_object_or_404(Producto, id=producto_id)
    
    if request.method == 'POST':
        nombre_producto = producto.nombre
        try:
            with transaction.atomic():
                registrar_cambio(
                    producto,
                    request.user,
                    "eliminar",
                    descripcion=f"Producto eliminado: {nombre_producto}",
                )
                producto.delete()
        except ProtectedError:
            messages.error(
                request, "No se puede eliminar un producto con ventas asociadas."
            )
            return redirect("inicio")
        # Eliminar imagen si existe
        if producto.imagen:
            try:
                import os
                from django.conf import settings

                image_path = settings.MEDIA_ROOT / producto.imagen.name
                if image_path.exists():
                    os.remove(image_path)
            except:
                pass
        messages.success(
            request, f'Producto "{nombre_producto}" eliminado exitosamente.'
        )
        return redirect("inicio")

    return render(
        request,
        "inventario/eliminar_producto.html",
        {
            "producto": producto,
            "es_admin": True,
        },
    )


@never_cache
@login_required
def inicio(request):
    if not es_administrador(request.user):
        return inicio_operativo(request)
    return inicio_administrativo(request)


@permiso_requerido("inventario.change_producto", administrativo=True)
def actualizar_stock_rapido(request, producto_id):
    """Vista AJAX para actualizar stock rápidamente con botones +/-"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido'}, status=405)
    
    producto = get_object_or_404(Producto, id=producto_id)
    accion = request.POST.get('accion')  # 'sumar', 'restar', o 'set'
    cantidad = request.POST.get('cantidad', '0')
    
    try:
        cantidad = int(cantidad)
        stock_anterior = producto.stock
        
        if accion == 'sumar':
            nuevo_stock = producto.stock + cantidad
        elif accion == 'restar':
            nuevo_stock = max(0, producto.stock - cantidad)  # No permitir negativo
        elif accion == 'set':
            nuevo_stock = max(0, cantidad)  # No permitir negativo
        else:
            return JsonResponse({'error': 'Acción no válida'}, status=400)
        
        producto.stock = nuevo_stock
        producto.save()
        
        # Registrar movimiento de stock
        tipo_movimiento = 'entrada' if accion == 'sumar' else 'salida' if accion == 'restar' else 'ajuste'
        MovimientoStock.objects.create(
            producto=producto,
            tipo=tipo_movimiento,
            cantidad=abs(nuevo_stock - stock_anterior),
            motivo='ajuste_inventario' if accion == 'set' else 'otro',
            stock_anterior=stock_anterior,
            stock_nuevo=nuevo_stock,
            usuario=request.user,
            notas=f'Actualización rápida: {accion} {cantidad if accion != "set" else ""}',
        )
        
        # Registrar cambio
        registrar_cambio(
            producto, 
            request.user, 
            'stock', 
            'stock', 
            stock_anterior, 
            nuevo_stock,
            f'Stock actualizado rápidamente: {accion} {cantidad if accion != "set" else ""}',
        )

        return JsonResponse(
            {
                "success": True,
                "nuevo_stock": nuevo_stock,
                "stock_anterior": stock_anterior,
                "stock_minimo": producto.stock_minimo,
                "stock_bajo": producto.stock_bajo,
                "mensaje": f"Stock actualizado: {stock_anterior} → {nuevo_stock}",
            }
        )
    except ValueError:
        return JsonResponse({'error': 'Cantidad inválida. Debe ser un número.'}, status=400)
    except Exception as e:
        return JsonResponse({'error': f'Error: {str(e)}'}, status=500)
