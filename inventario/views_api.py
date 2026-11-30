"""
Vistas API para funcionalidades AJAX y autocompletado
"""

from django.http import JsonResponse
from django.db import DatabaseError
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.db.models import Q
from .models import Producto
from .access import permiso_requerido
from .utils import logger


@never_cache
@permiso_requerido("inventario.view_producto")
@require_GET
def buscar_productos_api(request):
    """API para autocompletado de búsqueda de productos"""
    query = request.GET.get("q", "").strip()
    if len(query) > 100:
        return JsonResponse(
            {"productos": [], "error": "La búsqueda admite hasta 100 caracteres."},
            status=400,
        )

    if len(query) < 2:
        return JsonResponse({"productos": []})

    try:
        # Buscar productos activos
        productos = Producto.objects.filter(activo=True).select_related("categoria")

        # Búsqueda optimizada
        q_objects = Q(nombre__icontains=query) | Q(sku__icontains=query)

        productos_filtrados = productos.filter(q_objects)[
            :10
        ]  # Limitar a 10 resultados

        resultados = []
        for producto in productos_filtrados:
            resultados.append(
                {
                    "id": producto.id,
                    "nombre": producto.nombre,
                    "sku": producto.sku or "",
                    "precio": float(producto.precio_promo or producto.precio),
                    "stock": producto.stock,
                    "categoria": (
                        producto.categoria.nombre if producto.categoria else ""
                    ),
                }
            )

        return JsonResponse({"productos": resultados})

    except DatabaseError:
        logger.exception("No se pudo consultar el catálogo.")
        return JsonResponse(
            {"productos": [], "error": "No se pudo consultar el catálogo."},
            status=503,
        )
