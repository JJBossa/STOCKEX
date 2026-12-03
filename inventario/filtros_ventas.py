from datetime import date, timedelta

from django.contrib.auth.models import Permission, User
from django.db.models import Exists, OuterRef, Q
from django.http import QueryDict
from django.urls import reverse

from .models import Venta

SIN_USUARIO = "sin_usuario"
NOMBRE_SIN_USUARIO = "Sin usuario asignado"
METODOS_VIGENTES = ("efectivo", "tarjeta", "transferencia", "credito")
CAMPOS_ESTADISTICAS = (
    "periodo",
    "fecha_desde",
    "fecha_hasta",
    "vendedor",
    "metodo_pago",
    "estado",
    "modalidad",
)
CAMPOS_PANEL = (*CAMPOS_ESTADISTICAS, "categoria", "comparar", "limite")


def nombre_operador(usuario):
    if usuario is None:
        return NOMBRE_SIN_USUARIO
    nombre = usuario.get_full_name() or usuario.get_username()
    return nombre if usuario.is_active else f"{nombre} (inactivo)"


def opciones_operadores(ventas, abonos=None):
    puede_vender = Permission.objects.filter(
        content_type__app_label="inventario", codename="registrar_venta"
    ).filter(Q(user=OuterRef("pk")) | Q(group__user=OuterRef("pk")))
    elegible = Q(Exists(ventas.filter(usuario_id=OuterRef("pk")))) | (
        Q(is_active=True) & (Q(is_superuser=True) | Q(Exists(puede_vender)))
    )
    if abonos is not None:
        elegible |= Q(Exists(abonos.filter(usuario_id=OuterRef("pk"))))
    operadores = (
        User.objects.filter(elegible)
        .only("username", "first_name", "last_name", "is_active")
        .order_by("first_name", "last_name", "username")
    )
    opciones = [("", "Todos")]
    opciones.extend((str(user.pk), nombre_operador(user)) for user in operadores)
    sin_usuario = ventas.filter(usuario_id=None).order_by().values("pk")
    if abonos is not None:
        sin_usuario = sin_usuario.union(
            abonos.filter(usuario_id=None).order_by().values("pk"), all=True
        )
    if sin_usuario.exists():
        opciones.append((SIN_USUARIO, NOMBRE_SIN_USUARIO))
    return opciones


def filtrar_operador(registros, operador):
    if operador == SIN_USUARIO:
        return registros.filter(usuario_id=None)
    return registros.filter(usuario_id=operador) if operador else registros


def etiqueta_metodo(codigo):
    if codigo == "credito":
        return "Fiado"
    nombre = dict(Venta.METODO_PAGO_CHOICES).get(codigo, codigo or "Sin método")
    return nombre if codigo in METODOS_VIGENTES else f"{nombre} (histórico)"


def opciones_metodos(ventas):
    historicos = (
        ventas.exclude(metodo_pago__in=METODOS_VIGENTES)
        .exclude(metodo_pago="")
        .order_by("metodo_pago")
        .values_list("metodo_pago", flat=True)
        .distinct()
    )
    return [
        ("", "Todos"),
        *((m, etiqueta_metodo(m)) for m in (*METODOS_VIGENTES, *historicos)),
    ]


def parametros_estadisticas(datos, *, panel=True):
    consulta = QueryDict(mutable=True)
    for campo in CAMPOS_PANEL if panel else CAMPOS_ESTADISTICAS:
        if datos.get(campo):
            consulta[campo] = datos[campo]
    return consulta


def url_con_filtros(ruta, parametros, **extras):
    consulta = parametros_estadisticas(parametros, panel=ruta == "estadisticas")
    consulta.update(extras)
    enlace = reverse(ruta)
    return f"{enlace}?{consulta.urlencode()}" if consulta else enlace


def fechas_periodo(periodo, hoy, desde=None, hasta=None):
    """Fechas civiles inclusivas. El historial conserva su ventana de 7 días."""
    if periodo == "hoy":
        return hoy, hoy
    if periodo == "ayer":
        ayer = hoy - timedelta(days=1)
        return ayer, ayer
    if periodo == "semana":
        return hoy - timedelta(days=6), hoy
    if periodo == "semana_actual":
        lunes = hoy - timedelta(days=hoy.weekday())
        return lunes, lunes + timedelta(days=6)
    if periodo == "mes":
        primero = hoy.replace(day=1)
        siguiente = (primero + timedelta(days=32)).replace(day=1)
        return primero, siguiente - timedelta(days=1)
    if periodo == "mes_anterior":
        ultimo = hoy.replace(day=1) - timedelta(days=1)
        return ultimo.replace(day=1), ultimo
    if periodo == "anio":
        return hoy.replace(month=1, day=1), hoy.replace(month=12, day=31)
    if periodo == "todas":
        return None, None
    return desde, hasta


FECHA_FINAL_MAXIMA = date.max - timedelta(days=1)
