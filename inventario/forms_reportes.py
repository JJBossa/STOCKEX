from django import forms
from django.core.validators import validate_email

from .models import ReporteProgramado


class FormularioReporte(forms.ModelForm):
    dia_semana = forms.TypedChoiceField(
        label="Día de la semana",
        choices=list(
            enumerate(
                (
                    "Lunes",
                    "Martes",
                    "Miércoles",
                    "Jueves",
                    "Viernes",
                    "Sábado",
                    "Domingo",
                )
            )
        ),
        coerce=int,
        empty_value=None,
        required=False,
    )
    dia_mes = forms.IntegerField(
        label="Día del mes", min_value=1, max_value=31, required=False
    )

    class Meta:
        model = ReporteProgramado
        fields = (
            "nombre",
            "tipo_reporte",
            "formato",
            "frecuencia",
            "dia_semana",
            "dia_mes",
            "hora_envio",
            "destinatarios",
            "activo",
        )
        widgets = {
            "hora_envio": forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
            "destinatarios": forms.EmailInput(attrs={"multiple": True}),
        }
        help_texts = {"destinatarios": "Separa los correos con comas."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, label_suffix="", **kwargs)
        if not self.instance.pk:
            del self.fields["activo"]
            self.initial.update(
                hora_envio="09:00", tipo_reporte="ventas", frecuencia="diario"
            )
        if self.initial.get("dia_mes") is None:
            self.initial["dia_mes"] = 1
        for campo in self.fields.values():
            widget = campo.widget
            if isinstance(widget, forms.Select):
                widget.attrs["class"] = "form-select"
            elif isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "form-check-input"
            else:
                widget.attrs["class"] = "form-control"
        self.fields["dia_mes"].widget.attrs.update(
            step="1", **{"data-validar-numero": ""}
        )
        self.fields["destinatarios"].widget.attrs["data-validar-correo"] = ""

    def clean_destinatarios(self):
        destinatarios = self.cleaned_data["destinatarios"]
        for correo in destinatarios.split(","):
            try:
                validate_email(correo.strip())
            except forms.ValidationError as error:
                raise forms.ValidationError(
                    "Revisa los correos y sepáralos con comas."
                ) from error
        return destinatarios

    def clean(self):
        datos = super().clean()
        for campo, frecuencia in (("dia_semana", "semanal"), ("dia_mes", "mensual")):
            if datos.get("frecuencia") != frecuencia:
                self.errors.pop(campo, None)
                datos[campo] = None
        return datos
