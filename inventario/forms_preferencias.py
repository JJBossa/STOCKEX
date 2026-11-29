from django import forms

from .models import PreferenciasOperativas
from .preferencias_operativas import pantalla_permitida


class PersonalizacionForm(forms.ModelForm):
    class Meta:
        model = PreferenciasOperativas
        fields = ("pantalla_inicial", "loader_habilitado", "mensaje_bienvenida")
        labels = {
            "pantalla_inicial": "Pantalla al iniciar sesión",
            "loader_habilitado": "Mostrar bienvenida al iniciar sesión",
            "mensaje_bienvenida": "Mensaje de bienvenida (opcional)",
        }
        widgets = {
            "pantalla_inicial": forms.Select(attrs={"class": "form-select"}),
            "loader_habilitado": forms.CheckboxInput(
                attrs={"class": "form-check-input"}
            ),
            "mensaje_bienvenida": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "aria-describedby": "mensaje-bienvenida-ayuda",
                }
            ),
        }

    def __init__(self, usuario, *args, **kwargs):
        super().__init__(
            *args, instance=getattr(usuario, "preferencias_operativas", None), **kwargs
        )
        self.usuario = usuario
        self.fields["pantalla_inicial"].choices = [
            (pantalla, etiqueta)
            for pantalla, etiqueta in PreferenciasOperativas.Pantalla.choices
            if pantalla_permitida(usuario, pantalla)
        ]
