from decimal import Decimal

from django import template

from ..filtros_ventas import etiqueta_metodo, nombre_operador

register = template.Library()
SEPARADORES_CL = str.maketrans(",.", ".,")


@register.filter
def clp(importe, decimales=0):
    return "$" + format(Decimal(importe), f",.{decimales}f").translate(SEPARADORES_CL)


register.filter("nombre_operador", nombre_operador)
register.filter("metodo_venta", etiqueta_metodo)


@register.filter
def magnitud(importe):
    return abs(importe)
