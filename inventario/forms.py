from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from typing import Optional
from .models import Producto, Categoria
from .codigos_barras import normalizar_codigo, validar_disponible
from .validators import (
    validate_precio_positivo, validate_stock_positivo,
    validate_nombre_producto, validate_precio_promo_menor_precio,
    validate_precio_compra_menor_precio, validate_sku_unico
)
from .constants import PRECIO_MINIMO, PRECIO_MAXIMO

class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = [
            "nombre",
            "sku",
            "codigo_barras",
            "descripcion",
            "categoria",
            "precio_compra",
            "precio",
            "precio_promo",
            "stock",
            "stock_minimo",
            "imagen",
            "activo",
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Nombre del producto',
                'data-bs-toggle': 'tooltip',
                'data-bs-placement': 'top',
                'title': 'Ingresa el nombre completo del producto. Ejemplo: "Coca Cola 500ml"'
            }),
            'sku': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'SKU/Código (se genera automáticamente si se deja vacío)'
            }),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Descripción del producto',
                'rows': 3
            }),
            'categoria': forms.Select(attrs={
                'class': 'form-select form-select-lg'
            }),
            'precio_compra': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Precio de compra (opcional)',
                'min': '0',
                'step': '1',
                'data-bs-toggle': 'tooltip',
                'data-bs-placement': 'top',
                'title': 'Precio al que compraste el producto. Se usa para calcular el margen de ganancia.'
            }),
            'precio': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Precio de venta',
                'min': '0',
                'step': '1',
                'data-bs-toggle': 'tooltip',
                'data-bs-placement': 'top',
                'title': 'Precio de venta al público. Solo números enteros (sin decimales).'
            }),
            'precio_promo': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Precio promocional (opcional)',
                'min': '0',
                'step': '1'
            }),
            'stock': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Stock',
                'min': '0',
                'step': '1',
                'data-bs-toggle': 'tooltip',
                'data-bs-placement': 'top',
                'title': 'Cantidad actual en inventario. Debe ser 0 o mayor.'
            }),
            'stock_minimo': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Stock mínimo',
                'min': '0',
                'step': '1',
                'data-bs-toggle': 'tooltip',
                'data-bs-placement': 'top',
                'title': 'Cantidad mínima antes de recibir alerta de stock bajo. Recomendado: 10 unidades.'
            }),
            'imagen': forms.FileInput(attrs={
                'class': 'form-control form-control-lg',
                'accept': 'image/*'
            }),
            'activo': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }
        labels = {
            'nombre': 'Nombre del Producto',
            'sku': 'SKU/Código de Barras',
            'descripcion': 'Descripción',
            'categoria': 'Categoría',
            'precio_compra': 'Precio de Compra',
            'precio': 'Precio de Venta',
            'precio_promo': 'Precio Promo',
            'stock': 'Stock',
            'stock_minimo': 'Stock Mínimo',
            'imagen': 'Imagen del Producto',
            'activo': 'Producto Activo',
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        sku = self.fields["sku"]
        sku.label = "SKU interno"
        sku.widget.attrs["placeholder"] = "Se genera automáticamente si se deja vacío"
        codigo = self.fields["codigo_barras"]
        codigo.label = "Código de barras (opcional)"
        codigo.widget.attrs.update(
            {"class": "form-control form-control-lg", "autocomplete": "off"}
        )
        self.fields['imagen'].required = False
        self.fields['sku'].required = False
        self.fields['descripcion'].required = False
        self.fields['categoria'].required = False
        self.fields['precio_compra'].required = False
        self.fields['precio_promo'].required = False
        self.fields['categoria'].queryset = Categoria.objects.all().order_by('nombre')
    
    def clean_precio_compra(self) -> Optional[float]:
        """Valida el precio de compra"""
        precio_compra = self.cleaned_data.get('precio_compra')
        if precio_compra is not None:
            validate_precio_positivo(precio_compra)
        return precio_compra
    
    def clean_precio(self) -> float:
        precio = self.cleaned_data["precio"]
        validate_precio_positivo(precio)
        if precio == 0:
            raise ValidationError(
                "El precio de venta debe ser mayor a 0. Si el producto es gratuito, ingresa 1."
            )
        return precio

    def clean_precio_promo(self) -> Optional[float]:
        precio_promo = self.cleaned_data["precio_promo"]
        if precio_promo is not None:
            validate_precio_positivo(precio_promo)
        return precio_promo

    def clean_stock(self) -> int:
        """Valida el stock"""
        stock = self.cleaned_data.get('stock')
        if stock is not None:
            validate_stock_positivo(stock)
        return stock or 0
    
    def clean_stock_minimo(self) -> int:
        """Valida el stock mínimo"""
        stock_minimo = self.cleaned_data.get('stock_minimo')
        if stock_minimo is not None:
            validate_stock_positivo(stock_minimo)
        return stock_minimo or 0
    
    def clean_nombre(self) -> str:
        """Valida el nombre del producto"""
        nombre = self.cleaned_data.get('nombre')
        if nombre:
            validate_nombre_producto(nombre)
            nombre = nombre.strip()
        return nombre
    
    def clean_sku(self) -> Optional[str]:
        """Valida el SKU"""
        sku = self.cleaned_data.get('sku')
        if self.instance.pk and (
            not sku or self.data.get(self.add_prefix("sku")) == self.instance.sku
        ):
            return self.instance.sku
        if sku:
            sku = sku.strip().upper()
            validate_sku_unico(sku, self.instance)
        return sku
    
    def clean(self) -> dict:
        """Validación cruzada de campos"""
        cleaned_data = super().clean()
        precio = cleaned_data.get("precio")

        for campo, validar in (
            ("precio_compra", validate_precio_compra_menor_precio),
            ("precio_promo", validate_precio_promo_menor_precio),
        ):
            try:
                validar(cleaned_data.get(campo), precio)
            except ValidationError as error:
                self.add_error(campo, error)

        return cleaned_data

    def clean_codigo_barras(self):
        if self.add_prefix("codigo_barras") not in self.data:
            return self.instance.codigo_barras
        codigo = normalizar_codigo(self.cleaned_data["codigo_barras"])
        marca_original = self.data.get("codigo_barras_original")
        if self.instance.pk and marca_original is not None:
            original = normalizar_codigo(marca_original)
            if original != self.instance.codigo_barras:
                if codigo in (original, self.instance.codigo_barras):
                    return self.instance.codigo_barras
                raise ValidationError(
                    "El código cambió mientras editabas. Vuelve a abrir el producto."
                )
        validar_disponible(codigo, self.instance)
        return codigo

class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ['nombre', 'descripcion', 'color']
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Nombre de la categoría'
            }),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Descripción de la categoría',
                'rows': 3
            }),
            'color': forms.TextInput(attrs={
                'class': 'form-control form-control-lg',
                'type': 'color',
                'style': 'height: 50px;'
            }),
        }


class FormularioInicioSesion(AuthenticationForm):
    mensaje_credenciales = "El usuario o la contraseña son incorrectos."
    error_messages = {
        "invalid_login": mensaje_credenciales,
        "inactive": mensaje_credenciales,
    }

    def __init__(self, request=None, **kwargs):
        super().__init__(request, **kwargs)
        usuario = self.fields["username"]
        usuario.error_messages.update(
            required="Ingresa tu nombre de usuario.",
            max_length="El nombre de usuario admite hasta %(limit_value)s caracteres.",
            null_characters_not_allowed="Ingresa un nombre de usuario válido.",
        )
        usuario.widget.attrs.pop("autofocus", None)
        usuario.widget.attrs.update({"class": "form-control", "spellcheck": "false"})

        contrasena = self.fields["password"]
        contrasena.error_messages.update(
            required="Ingresa tu contraseña.",
            null_characters_not_allowed="Ingresa una contraseña válida.",
        )
        contrasena.widget.attrs.update(
            {"class": "form-control", "autocapitalize": "none", "spellcheck": "false"}
        )

