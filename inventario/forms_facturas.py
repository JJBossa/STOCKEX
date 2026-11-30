from django import forms
from django.db.models import Q
from .models import Factura, ItemFactura, Proveedor


class FacturaForm(forms.ModelForm):
    class Meta:
        model = Factura
        fields = ["archivo", "proveedor", "fecha_emision", "numero_factura", "notas"]
        widgets = {
            "archivo": forms.FileInput(
                attrs={
                    "class": "form-control",
                    "accept": ".pdf,.jpg,.jpeg,.png",
                }
            ),
            "proveedor": forms.Select(
                attrs={
                    "class": "form-select",
                }
            ),
            "fecha_emision": forms.DateInput(
                format="%Y-%m-%d",
                attrs={
                    "class": "form-control",
                    "type": "date",
                },
            ),
            "numero_factura": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Número de factura (se detecta automáticamente)",
                }
            ),
            "notas": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Notas adicionales (opcional)",
                }
            ),
        }
        labels = {
            "archivo": "Archivo de Factura (PDF o Imagen)",
            "proveedor": "Proveedor",
            "fecha_emision": "Fecha de Emisión",
            "numero_factura": "Número de Factura",
            "notas": "Notas",
        }


class ItemFacturaForm(forms.ModelForm):
    cantidad = forms.IntegerField(min_value=1, max_value=2_147_483_647)
    precio_unitario = forms.DecimalField(
        required=False,
        min_value=0,
        max_value=9_999_999_999,
        max_digits=10,
        decimal_places=0,
    )

    class Meta:
        model = ItemFactura
        fields = ["producto", "nombre_producto", "cantidad", "precio_unitario"]
        labels = {
            "producto": "Producto vinculado",
            "nombre_producto": "Nombre del producto",
            "cantidad": "Cantidad",
            "precio_unitario": "Precio unitario (CLP)",
        }
        widgets = {
            "producto": forms.Select(
                attrs={
                    "class": "form-select",
                }
            ),
            "nombre_producto": forms.TextInput(
                attrs={
                    "class": "form-control",
                }
            ),
        }

    def __init__(self, *args, opciones_productos, **kwargs):
        super().__init__(*args, **kwargs)
        de_catalogo = Q(activo=True)
        opciones = [("", "Sin producto vinculado"), *opciones_productos]
        if self.instance.producto_id:
            de_catalogo |= Q(pk=self.instance.producto_id)
            if not self.instance.producto.activo:
                opciones.append(
                    (
                        self.instance.producto_id,
                        f"{self.instance.producto.nombre} (inactivo)",
                    )
                )
        producto = self.fields["producto"]
        producto.queryset = producto.queryset.filter(de_catalogo).order_by("nombre")
        producto.widget.choices = opciones
        for nombre, etiqueta in self.Meta.labels.items():
            self.fields[nombre].widget.attrs["aria-label"] = etiqueta
        for nombre in ("cantidad", "precio_unitario"):
            self.fields[nombre].widget.attrs.update(
                {"class": "form-control", "step": "1", "data-validar-numero": ""}
            )

    def add_prefix(self, field_name):
        if self.prefix == "nuevo" and field_name == "nombre_producto":
            field_name = "nombre"
        return f"{field_name}_{self.prefix}"

    def clean_precio_unitario(self):
        return self.cleaned_data["precio_unitario"] or 0

    def clean(self):
        datos = super().clean()
        cantidad, precio = datos.get("cantidad"), datos.get("precio_unitario")
        if (
            cantidad is not None
            and precio is not None
            and cantidad * precio > 9_999_999_999
        ):
            self.add_error(
                "precio_unitario",
                "La cantidad y el precio exceden el importe admitido por línea.",
            )
        return datos


class ProveedorForm(forms.ModelForm):
    class Meta:
        model = Proveedor
        fields = ['nombre', 'rut', 'contacto', 'telefono', 'email', 'direccion']
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
            }),
            'rut': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'contacto': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'telefono': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
            }),
            'direccion': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
            }),
        }

