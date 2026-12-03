"""Rangos civiles de Santiago con límites de consulta UTC semiabiertos."""

from calendar import monthrange
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from .historial_ventas import SANTIAGO, inicio_dia_chileno

DIA = timedelta(days=1)
FECHA_INICIAL_MINIMA = date(2, 1, 1)


@dataclass(frozen=True)
class RangoComercial:
    desde: date
    hasta: date
    inicio: datetime
    corte: datetime
    fin: datetime

    @property
    def parcial(self):
        return self.corte < self.fin

    @property
    def ultima_fecha(self):
        return (self.corte - timedelta(microseconds=1)).astimezone(SANTIAGO).date()

    def filtrar(self, filas, campo="fecha"):
        return filas.filter(
            **{f"{campo}__gte": self.inicio, f"{campo}__lt": self.corte}
        )


def rango(desde, hasta, ahora):
    inicio = inicio_dia_chileno(desde)
    fin = inicio_dia_chileno(hasta + DIA)
    return RangoComercial(desde, hasta, inicio, max(inicio, min(fin, ahora)), fin)


def mes_previo(dia):
    return (dia.replace(day=1) - DIA).replace(day=1)


def trasladar_hora(origen, destino, fold):
    local = origen.astimezone(SANTIAGO)
    reloj = datetime.combine(destino, local.time(), tzinfo=SANTIAGO)
    primero = reloj.replace(fold=0).astimezone(UTC)
    segundo = reloj.replace(fold=1).astimezone(UTC)
    if primero > segundo:  # Hora inexistente. El salto termina al inicio del día civil.
        return inicio_dia_chileno(destino)
    return (primero, segundo)[fold]


def comparables(periodo, actual, ahora):
    """Alinea por día ordinal del período y por reloj civil para cortes parciales."""
    desde, hasta = actual.desde, actual.hasta
    if periodo in {"mes", "mes_anterior", "anio"}:
        if desde.year <= FECHA_INICIAL_MINIMA.year:
            return None
        inicio = (
            desde.replace(year=desde.year - 1)
            if periodo == "anio"
            else mes_previo(desde)
        )
        fin = (
            inicio.replace(month=12, day=31)
            if periodo == "anio"
            else inicio.replace(day=monthrange(inicio.year, inicio.month)[1])
        )
    else:
        dias = (hasta - desde).days + 1
        if (desde - FECHA_INICIAL_MINIMA).days < dias:
            return None
        inicio, fin = desde - dias * DIA, desde - DIA
    previo = rango(inicio, fin, ahora)
    if not actual.parcial:
        return actual, previo
    local = actual.corte.astimezone(SANTIAGO)
    ordinal = (local.date() - desde).days
    comparable = min(ordinal, (fin - inicio).days)
    corte_previo = trasladar_hora(actual.corte, inicio + comparable * DIA, local.fold)
    if comparable < ordinal:
        actual = replace(
            actual,
            corte=trasladar_hora(actual.corte, desde + comparable * DIA, local.fold),
        )
    return actual, replace(
        previo, corte=min(previo.fin, max(previo.inicio, corte_previo))
    )
