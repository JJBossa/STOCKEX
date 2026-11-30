from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.http import JsonResponse
from .models import Categoria
from .forms import CategoriaForm
from .utils import es_administrador, invalidar_cache_categorias


@login_required
def gestionar_categorias(request):
    """Vista para listar, agregar y editar categorías (solo admin)"""
    if not es_administrador(request.user):
        messages.error(request, "No tienes permisos para realizar esta acción.")
        return redirect("inicio")
    if not request.user.has_perm("inventario.view_categoria"):
        raise PermissionDenied

    categorias = (
        Categoria.objects.all()
        .annotate(producto_count=models.Count("producto"))
        .order_by("nombre")
    )

    form = CategoriaForm()
    categoria_id = None
    error_categoria = ""
    if request.method == "POST":
        valor_id = request.POST.get("categoria_id", "")
        eliminar = "eliminar" in request.POST
        accion = "delete" if eliminar else "change" if valor_id else "add"
        if not request.user.has_perm(f"inventario.{accion}_categoria"):
            raise PermissionDenied

        categoria = None
        if accion != "add":
            try:
                categoria_id = Categoria._meta.pk.clean(valor_id, None)
                if not categoria_id or categoria_id < 1:
                    raise ValidationError("Identificador inválido.")
            except ValidationError:
                error_categoria = (
                    "Selecciona una categoría válida y vuelve a intentarlo."
                )
            else:
                categoria = get_object_or_404(Categoria, pk=categoria_id)

        if not error_categoria:
            if eliminar:
                categoria.delete()
                mensaje = f'Categoría "{categoria.nombre}" eliminada exitosamente.'
            else:
                form = CategoriaForm(request.POST, instance=categoria)
                if form.is_valid():
                    categoria = form.save()
                    resultado = "actualizada" if categoria_id else "creada"
                    mensaje = (
                        f'Categoría "{categoria.nombre}" {resultado} exitosamente.'
                    )
            if eliminar or not form.errors:
                invalidar_cache_categorias()
                messages.success(request, mensaje)
                return redirect("gestionar_categorias")

    context = {
        "categorias": categorias,
        "form": form,
        "categoria_id": categoria_id if form.is_bound and categoria_id else "",
        "error_categoria": error_categoria,
        "es_admin": True,
    }

    return render(
        request,
        "inventario/gestionar_categorias.html",
        context,
        status=400 if error_categoria else 200,
    )


@login_required
def editar_categoria_ajax(request, categoria_id):
    """Obtener datos de una categoría para edición via AJAX"""
    if not es_administrador(request.user) or not request.user.has_perms(
        ("inventario.view_categoria", "inventario.change_categoria")
    ):
        return JsonResponse({"error": "Sin permisos"}, status=403)

    categoria = get_object_or_404(Categoria, id=categoria_id)
    return JsonResponse(
        {
            "id": categoria.id,
            "nombre": categoria.nombre,
            "descripcion": categoria.descripcion or "",
            "color": categoria.color,
        }
    )
