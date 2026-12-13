from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django import forms
from django.db.models import BigIntegerField, Count, Q, Sum
from django.db.models.functions import Cast
from django.http import QueryDict
from django.utils import timezone

from .filtros_ventas import (
    fechas_periodo,
    filtrar_operador,
    opciones_metodos,
    opciones_operadores,
)
from .models import PagoCliente, Venta

SANTIAGO = ZoneInfo("America/Santiago")
PERIODOS = (
    ("hoy", "Hoy"),
    ("ayer", "Ayer"),
    ("semana", "Últimos 7 días"),
    ("mes", "Mes actual"),
    ("todas", "Todas las fechas"),
    ("personalizado", "Rango personalizado"),
)
PERIODOS_ADMIN = (
    *PERIODOS[:3],
    ("semana_actual", "Esta semana"),
    PERIODOS[3],
    ("mes_anterior", "Mes anterior"),
    ("anio", "Este año"),
    *PERIODOS[4:],
)
ESTADOS = (("", "Todos"), ("vigente", "Vigente"), ("anulada", "Anulada"))


def inicio_dia_chileno(dia):
    return datetime.combine(dia, time.min, tzinfo=SANTIAGO).astimezone(UTC)


def limites_periodo(periodo, desde=None, hasta=None):
    """Devuelve límites UTC semiabiertos a partir de fechas civiles de Chile."""
    hoy = timezone.localdate(timezone=SANTIAGO)
    desde, hasta = fechas_periodo(periodo, hoy, desde, hasta)
    return (
        inicio_dia_chileno(desde) if desde else None,
        inicio_dia_chileno(hasta + timedelta(days=1)) if hasta else None,
    )


class FiltrosHistorialVentas(forms.Form):
    periodo = forms.ChoiceField(label="Período", choices=PERIODOS)
    fecha_desde = forms.DateField(
        label="Desde",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        input_formats=["%Y-%m-%d"],
    )
    fecha_hasta = forms.DateField(
        label="Hasta",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        input_formats=["%Y-%m-%d"],
    )
    metodo_pago = forms.ChoiceField(
        label="Método de pago",
        choices=[("", "Todos"), *Venta.METODO_PAGO_CHOICES],
        required=False,
    )
    numero_venta = forms.CharField(
        label="Número de venta", max_length=50, required=False
    )
    modalidad = forms.ChoiceField(
        choices=[
            ("", "Todas"),
            *Venta.Modalidad.choices,
            ("historica", "Sin clasificar"),
        ],
        required=False,
    )
    estado = forms.ChoiceField(
        choices=ESTADOS,
        required=False,
    )
    vendedor = forms.ChoiceField(label="Operador", required=False)

    def __init__(
        self, parametros, *, es_admin, permite_abonos=False, cargar_opciones=True
    ):
        datos = parametros.copy()
        if "periodo" not in datos:
            datos["periodo"] = (
                "personalizado"
                if datos.get("fecha_desde") or datos.get("fecha_hasta")
                else "hoy"
            )
        if datos.get("periodo") != "personalizado":
            datos.pop("fecha_desde", None)
            datos.pop("fecha_hasta", None)
        super().__init__(datos, label_suffix="")
        if es_admin and cargar_opciones:
            self.fields["periodo"].choices = PERIODOS_ADMIN
            self.fields["vendedor"].choices = opciones_operadores(
                Venta.objects.all(),
                PagoCliente.objects.all() if permite_abonos else None,
            )
            self.fields["metodo_pago"].choices = opciones_metodos(Venta.objects.all())
        elif not es_admin:
            del self.fields["vendedor"]
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.Select):
                campo.widget.attrs["class"] = "form-select form-select-sm"
            else:
                campo.widget.attrs["class"] = "form-control form-control-sm"

    def clean(self):
        datos = super().clean()
        if datos.get("periodo") != "personalizado":
            return datos
        desde, hasta = datos.get("fecha_desde"), datos.get("fecha_hasta")
        if not desde and not hasta and not self.errors:
            raise forms.ValidationError(
                "Indica al menos una fecha para el rango personalizado."
            )
        if desde and hasta and desde > hasta:
            self.add_error(
                "fecha_hasta", "La fecha final debe ser igual o posterior a la inicial."
            )
        if hasta == date.max:
            self.add_error(
                "fecha_hasta", "Indica una fecha final anterior al 31/12/9999."
            )
        return datos

    def aplicar(self, ventas):
        if not self.is_valid():
            return ventas.none()

        datos = self.cleaned_data
        personalizado = datos["periodo"] == "personalizado"
        inicio, fin = limites_periodo(
            datos["periodo"],
            datos.get("fecha_desde") if personalizado else None,
            datos.get("fecha_hasta") if personalizado else None,
        )
        filtros = {}
        if inicio:
            filtros["fecha__gte"] = inicio
        if fin:
            filtros["fecha__lt"] = fin
        if datos["metodo_pago"]:
            filtros["metodo_pago"] = datos["metodo_pago"]
        if datos["numero_venta"]:
            filtros["numero_venta__icontains"] = datos["numero_venta"]
        modalidad = datos["modalidad"]
        if modalidad:
            if modalidad == "historica":
                filtros["modalidad__isnull"] = True
            else:
                filtros["modalidad"] = modalidad
        if datos["estado"]:
            filtros["cancelada"] = datos["estado"] == "anulada"
        return filtrar_operador(ventas.filter(**filtros), datos.get("vendedor"))

    def parametros(self, *, incluir_pagina=True):
        parametros = QueryDict(mutable=True)
        campos = list(self.fields)
        if incluir_pagina:
            campos.append("page")
        for campo in campos:
            if self.data.get(campo):
                parametros[campo] = self.data[campo]
        return parametros


@dataclass(frozen=True)
class TotalesPago:
    metodo: str
    etiqueta: str
    total: int
    cantidad: int


@dataclass(frozen=True)
class ResumenVentas:
    total_vigente: int
    cantidad_vigente: int
    promedio: Decimal
    monto_anulado: int
    cantidad_anulada: int
    pagos: tuple[TotalesPago, ...]


def resumir_ventas(ventas):
    """Agrega el queryset autorizado y filtrado antes de paginarlo."""
    vigente = Q(cancelada=False)
    anulada = Q(cancelada=True)
    monto = Cast("total", BigIntegerField())
    operaciones = {
        "total_vigente": Sum(monto, filter=vigente, default=0),
        "cantidad_vigente": Count("pk", filter=vigente),
        "monto_anulado": Sum(monto, filter=anulada, default=0),
        "cantidad_anulada": Count("pk", filter=anulada),
    }
    metodos = dict(Venta.METODO_PAGO_CHOICES)
    por_metodo = {metodo: Q(metodo_pago=metodo) for metodo in metodos}
    por_metodo["otros"] = ~Q(metodo_pago__in=metodos)
    for metodo, condicion in por_metodo.items():
        operaciones[f"total_{metodo}"] = Sum(
            monto, filter=vigente & condicion, default=0
        )
        operaciones[f"cantidad_{metodo}"] = Count("pk", filter=vigente & condicion)

    totales = ventas.aggregate(**operaciones)
    total, cantidad = int(totales["total_vigente"]), totales["cantidad_vigente"]
    promedio = (
        (Decimal(total) / cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if cantidad
        else Decimal(0)
    )
    pagos = tuple(
        TotalesPago(
            metodo,
            etiqueta,
            int(totales[f"total_{metodo}"]),
            totales[f"cantidad_{metodo}"],
        )
        for metodo, etiqueta in [*metodos.items(), ("otros", "Otros históricos")]
        if metodo != "otros" or totales["cantidad_otros"]
    )
    return ResumenVentas(
        total,
        cantidad,
        promedio,
        int(totales["monto_anulado"]),
        totales["cantidad_anulada"],
        pagos,
    )
