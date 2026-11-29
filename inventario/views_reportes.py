from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .models import Categoria, Producto
from .views_administracion import acceso_estadisticas_heredado

reportes_avanzados = graficos_ventas = acceso_estadisticas_heredado


@login_required
def dashboard_usuario_normal(request):
    """Dashboard simplificado para usuarios normales"""
    # Estadísticas básicas
    total_productos = Producto.objects.filter(activo=True).count()
    categorias_count = Categoria.objects.count()

    # Productos recientes
    productos_recientes = Producto.objects.filter(activo=True).order_by(
        "-fecha_creacion"
    )[:5]

    # Productos favoritos del usuario
    from .models import ProductoFavorito

    favoritos = ProductoFavorito.objects.filter(usuario=request.user).select_related(
        "producto"
    )[:5]

    context = {
        "total_productos": total_productos,
        "categorias_count": categorias_count,
        "productos_recientes": productos_recientes,
        "favoritos": favoritos,
    }

    return render(request, "inventario/dashboard_usuario.html", context)
