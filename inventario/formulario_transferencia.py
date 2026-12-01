import json

from django import forms

from .models import Almacen, Producto, StockAlmacen

MAX_CANTIDAD = 2_147_483_647


class FormularioTransferencia(forms.Form):
    almacen_origen = forms.ModelChoiceField(
        Almacen.objects.filter(activo=True).order_by("nombre"),
        label="Almacén origen",
        empty_label="Seleccionar almacén origen…",
        widget=forms.Select(
            attrs={"class": "form-select", "id": "selectAlmacenOrigen"}
        ),
    )
    almacen_destino = forms.ModelChoiceField(
        Almacen.objects.filter(activo=True).order_by("nombre"),
        label="Almacén destino",
        empty_label="Seleccionar almacén destino…",
        widget=forms.Select(
            attrs={"class": "form-select", "id": "selectAlmacenDestino"}
        ),
    )
    notas = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )
    items = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.lineas = []
        for nombre in ("almacen_origen", "almacen_destino"):
            self.fields[nombre].label_from_instance = (
                lambda almacen: f"{almacen.nombre} ({almacen.codigo})"
            )

    def clean_items(self):
        try:
            items = json.loads(self.cleaned_data["items"] or "[]")
        except (ValueError, RecursionError):
            items = None
        if not isinstance(items, list):
            raise forms.ValidationError("Revisa la lista de productos.")
        if not items:
            raise forms.ValidationError(
                "Agrega al menos un producto a la transferencia."
            )

        cantidades = {}
        errores = []
        for item in items:
            if not isinstance(item, dict):
                errores.append("Revisa el producto y la cantidad de cada línea.")
                continue
            producto_id = item.get("producto_id")
            if (
                isinstance(producto_id, str)
                and producto_id.isascii()
                and producto_id.isdecimal()
                and len(producto_id) <= 19
            ):
                producto_id = int(producto_id)
            cantidad = item.get("cantidad")
            if type(producto_id) is not int or not 0 < producto_id < 2**63:
                errores.append("Selecciona un producto válido.")
            elif producto_id in cantidades:
                errores.append("Cada producto se puede agregar una sola vez.")
            elif type(cantidad) is not int or not 0 < cantidad <= MAX_CANTIDAD:
                errores.append("Ingresa cantidades enteras dentro del rango permitido.")
            else:
                cantidades[producto_id] = cantidad

        productos = Producto.objects.filter(activo=True).in_bulk(cantidades)
        for producto_id, cantidad in cantidades.items():
            producto = productos.get(producto_id)
            if producto is None:
                errores.append("Un producto de la lista ya no está disponible.")
                continue
            self.lineas.append(
                {
                    "producto_id": str(producto_id),
                    "nombre": producto.nombre,
                    "cantidad": cantidad,
                }
            )
        if errores:
            raise forms.ValidationError(list(dict.fromkeys(errores)))
        return cantidades

    def clean(self):
        datos = super().clean()
        origen = datos.get("almacen_origen")
        destino = datos.get("almacen_destino")
        cantidades = datos.get("items")
        if origen and origen == destino:
            self.add_error(
                "almacen_destino", "El almacén origen y destino deben ser distintos."
            )
        elif origen and cantidades:
            existencias = dict(
                StockAlmacen.objects.filter(
                    almacen=origen, producto_id__in=cantidades
                ).values_list("producto_id", "cantidad")
            )
            for linea in self.lineas:
                if existencias.get(int(linea["producto_id"]), 0) < linea["cantidad"]:
                    self.add_error(
                        "items",
                        f"Stock insuficiente de {linea['nombre']} en {origen.nombre}.",
                    )
        return datos
