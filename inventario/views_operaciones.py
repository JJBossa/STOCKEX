from django.shortcuts import render

from .access import ventas_visibles
from .bloqueo_caja import sesion_activa
from .historial_ventas import limites_periodo, resumir_ventas


def inicio_operativo(request):
    usuario = request.user
    puede_vender = usuario.has_perm("inventario.registrar_venta")
    puede_abrir = usuario.has_perm("inventario.abrir_caja")
    puede_consultar = usuario.has_perm("inventario.consultar_caja")
    context = {"caja_abierta": None}
    puede_abonar = usuario.has_perm("inventario.registrar_abono")
    if puede_vender or puede_abrir or puede_consultar or puede_abonar:
        context["caja_abierta"] = sesion_activa(usuario).exists()
    if usuario.has_perm("inventario.view_venta"):
        propias = ventas_visibles(usuario).filter(usuario_id=usuario.pk)
        inicio, fin = limites_periodo("hoy")
        context["resumen"] = resumir_ventas(
            propias.filter(fecha__gte=inicio, fecha__lt=fin)
        )
        context["ultimas_ventas"] = propias.only(
            "numero_venta", "fecha", "total", "cancelada"
        ).order_by("-fecha", "-pk")[:5]
    return render(request, "inventario/inicio_vendedor.html", context)
