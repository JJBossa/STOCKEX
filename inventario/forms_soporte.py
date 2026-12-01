from django import forms

from .soporte_opciones import (
    CategoriaSoporte,
    Estado,
    Impacto,
    Modulo,
    Prioridad,
    TRANSICIONES,
)


class FormularioSoporte(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if field.widget.is_hidden:
                continue
            clase = (
                "form-select"
                if isinstance(field.widget, forms.Select)
                else "form-control"
            )
            if isinstance(field.widget, forms.CheckboxInput):
                clase = "form-check-input"
            field.widget.attrs["class"] = clase


class ReporteForm(FormularioSoporte):
    envio = forms.CharField(widget=forms.HiddenInput, max_length=250)
    modulo = forms.ChoiceField(
        label="Módulo afectado", choices=[("", "Selecciona un módulo"), *Modulo.choices]
    )
    categoria = forms.ChoiceField(
        label="Categoría",
        choices=[("", "Selecciona una categoría"), *CategoriaSoporte.choices],
    )
    asunto = forms.CharField(label="Asunto", max_length=140)
    descripcion = forms.CharField(
        label="Descripción",
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    impacto = forms.ChoiceField(
        label="Impacto en tu trabajo",
        choices=[("", "Selecciona el impacto"), *Impacto.choices],
    )


class AccionVendedorForm(FormularioSoporte):
    operacion = forms.UUIDField(widget=forms.HiddenInput)
    texto = forms.CharField(
        label="Agregar información",
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def __init__(self, *args, reabrir=False, **kwargs):
        super().__init__(*args, **kwargs)
        if reabrir:
            self.fields["texto"].label = "¿Por qué necesitas reabrir el reporte?"


class AccionAdminForm(FormularioSoporte):
    operacion = forms.UUIDField(widget=forms.HiddenInput)
    texto = forms.CharField(
        label="Respuesta al vendedor",
        required=False,
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def __init__(self, *args, incidencia, gestionar, **kwargs):
        super().__init__(*args, **kwargs)
        if not gestionar:
            return
        if incidencia.estado != Estado.CERRADO:
            self.fields["estado"] = forms.ChoiceField(
                label="Estado",
                required=False,
                widget=forms.Select(attrs={"class": "form-select"}),
                choices=[
                    ("", "Conservar estado"),
                    *[(s.value, s.label) for s in TRANSICIONES[incidencia.estado]],
                ],
            )
        self.fields["prioridad"] = forms.ChoiceField(
            label="Prioridad",
            required=False,
            widget=forms.Select(attrs={"class": "form-select"}),
            choices=[("", "Conservar prioridad"), *Prioridad.choices],
        )
        if incidencia.reapertura_pendiente:
            self.fields["rechazar_reapertura"] = forms.BooleanField(
                label="Rechazar solicitud de reapertura",
                required=False,
                widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
            )

    def clean(self):
        datos = super().clean()
        if not self.errors and not any(
            datos.get(c)
            for c in ("texto", "estado", "prioridad", "rechazar_reapertura")
        ):
            raise forms.ValidationError("Escribe una respuesta o selecciona un cambio.")
        return datos


def _fecha():
    return forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


class FiltrosSoporteForm(FormularioSoporte):
    q = forms.CharField(label="Identificador o asunto", required=False, max_length=140)
    estado = forms.ChoiceField(
        label="Estado", required=False, choices=[("", "Todos"), *Estado.choices]
    )
    categoria = forms.ChoiceField(
        label="Categoría",
        required=False,
        choices=[("", "Todas"), *CategoriaSoporte.choices],
    )
    prioridad = forms.ChoiceField(
        label="Prioridad", required=False, choices=[("", "Todas"), *Prioridad.choices]
    )
    vendedor = forms.CharField(
        label="Usuario del vendedor", required=False, max_length=150
    )
    modulo = forms.ChoiceField(
        label="Módulo", required=False, choices=[("", "Todos"), *Modulo.choices]
    )
    desde = _fecha()
    hasta = _fecha()

    def clean(self):
        datos = super().clean()
        if (
            datos.get("desde")
            and datos.get("hasta")
            and datos["desde"] > datos["hasta"]
        ):
            self.add_error(
                "hasta", "La fecha final debe ser igual o posterior a la inicial."
            )
        return datos
