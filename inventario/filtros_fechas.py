from django import forms


class RangoFechas(forms.Form):
    fecha_desde = forms.DateField(
        label="Desde",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(
            format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}
        ),
        error_messages={"invalid": "Ingresa una fecha inicial válida."},
    )
    fecha_hasta = forms.DateField(
        label="Hasta",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(
            format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}
        ),
        error_messages={"invalid": "Ingresa una fecha final válida."},
    )

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("fecha_desde"), datos.get("fecha_hasta")
        if desde and hasta and desde > hasta:
            self.add_error(
                "fecha_hasta", "La fecha final debe ser igual o posterior a la inicial."
            )
        return datos

    def filtrar(self, filas, campo):
        if not self.is_valid():
            return filas.none()
        for nombre, comparacion in (("fecha_desde", "gte"), ("fecha_hasta", "lte")):
            fecha = self.cleaned_data[nombre]
            if fecha:
                filas = filas.filter(**{f"{campo}__date__{comparacion}": fecha})
        return filas
