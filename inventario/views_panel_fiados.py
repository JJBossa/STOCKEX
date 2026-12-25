from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import (
    BigIntegerField,
    Count,
    Exists,
    OuterRef,
    Q,
    Subquery,
    Sum,
)
from django.db.models.functions import Coalesce
from django.http import Http404, QueryDict
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from . import caja, fiados
from .access import permiso_requerido, ventas_visibles
from .bloqueo_caja import id_sesion_activa
from .busqueda_clientes import clientes_encontrados, tipo_coincidencia
from .historial_ventas import SANTIAGO
from .fiados import IMPORTE_DEUDA
from .models import Cliente, CuentaPorCobrar, PagoCliente
from .peticion_financiera import comprobar_cuenta
from .utils import es_administrador
from .views_fiados import LIMITE_PAGINA, cliente_existente, cuenta_json

CUENTAS = {
    "pendientes": fiados.PENDIENTES,
    "por_conciliar": Q(inconsistente=True),
    "pagadas": Q(estado="pagado"),
    "canceladas": Q(estado="cancelado"),
    "todas": Q(),
}
FILTROS_PANEL = ("q", "estado", "deuda", "vencidas", "activo", "orden", "page")
CURSORES_FICHA = ("cuentas_antes_de", "abonos_antes_de")
VISTAS = {"deuda": "Con deuda", "saldados": "Saldados", "todos": "Todos"}


def hoy_chile():
    return timezone.localdate(timezone=SANTIAGO)


def indicadores(auditadas, vencidas, hoy):
    totales = fiados.resumen_deuda(auditadas, vencidas)
    totales["abonos_hoy"] = fiados.resumen_abonos(
        PagoCliente.objects.filter(fecha_pago=hoy), auditadas
    )["importe"]
    return totales


def parametros_panel(consulta):
    return {nombre: consulta[nombre] for nombre in FILTROS_PANEL if nombre in consulta}


def lista_url(lista):
    consulta = QueryDict("", mutable=True)
    consulta.update(lista)
    return reverse("fiados_panel") + ("?" + consulta.urlencode() if consulta else "")


def id_consulta(raw):
    if raw and raw.isascii() and raw.isdecimal() and len(raw) <= 19:
        numero = int(raw)
        if 1 <= numero <= caja.MAX_ID:
            return numero
    return None


def pagina_cursor(request, registros, campo):
    raw = request.GET.get(campo)
    cursor = id_consulta(raw)
    if raw is not None and cursor is None:
        raise Http404("Página inválida.")
    pagina, siguiente = caja.pagina_por_id(registros, cursor, LIMITE_PAGINA)
    if siguiente is None:
        return pagina, ""
    parametros = request.GET.copy()
    parametros[campo] = str(siguiente)
    parametros.pop("fragmento", None)
    return pagina, "?" + parametros.urlencode()


@never_cache
@permiso_requerido(fiados.CONSULTAR_CUENTAS)
@require_GET
def panel(request):
    comprobar_cuenta(request)
    admin = es_administrador(request.user)
    vistas = {**VISTAS, "archivados": "Archivados"} if admin else VISTAS
    filtros = parametros_panel(request.GET)
    vista = filtros.get("estado", "deuda")
    if vista == "archivados" and not admin:
        raise PermissionDenied
    vista = vista if vista in vistas else "deuda"

    hoy = hoy_chile()
    vencidas = fiados.PENDIENTES & Q(fecha_vencimiento__lt=hoy)
    auditadas = fiados.cuentas_auditadas(CuentaPorCobrar.objects.all())
    propias = auditadas.filter(
        Q(cliente_id=OuterRef("pk")) | Q(cliente__principal_id=OuterRef("pk"))
    )
    pendientes = propias.filter(fiados.PENDIENTES)
    saldos = (
        pendientes.order_by()
        .annotate(titular=Coalesce("cliente__principal_id", "cliente_id"))
        .values("titular")
        .annotate(total=Sum(IMPORTE_DEUDA), cantidad=Count("pk"))
    )
    clientes = Cliente.objects.filter(principal__isnull=True).annotate(
        saldo=Coalesce(
            Subquery(saldos.values("total")), 0, output_field=BigIntegerField()
        ),
        pendientes=Coalesce(Subquery(saldos.values("cantidad")), 0),
        vencidas=Exists(propias.filter(vencidas)),
        parciales=Exists(pendientes.filter(monto_pagado__gt=0)),
        conciliacion=Exists(propias.filter(inconsistente=True)),
        pagables=Exists(propias.filter(fiados.PAGABLES)),
        saldado=Exists(propias.filter(estado="pagado")),
    )
    titulares_con_deuda = (
        auditadas.filter(fiados.PENDIENTES | Q(inconsistente=True))
        .order_by()
        .values(titular=Coalesce("cliente__principal_id", "cliente_id"))
    )
    con_deuda = Q(pk__in=Subquery(titulares_con_deuda))
    archivados = Q(archivado_fiados=True) & ~con_deuda
    if vista == "archivados":
        clientes = clientes.filter(archivados)
    elif vista == "deuda":
        clientes = clientes.filter(con_deuda)
    elif vista == "saldados":
        clientes = clientes.filter(saldado=True, archivado_fiados=False).exclude(
            con_deuda
        )
    else:
        clientes = clientes.exclude(archivados)
    q = filtros.get("q", "").strip()[:100]
    prioridad = []
    if q:
        buscados = clientes_encontrados(Cliente.objects.all(), q)
        clientes = clientes.annotate(
            prioridad=Subquery(
                buscados.filter(Q(pk=OuterRef("pk")) | Q(principal_id=OuterRef("pk")))
                .order_by("prioridad")
                .values("prioridad")[:1]
            )
        ).filter(prioridad__isnull=False)
        prioridad = ["prioridad"]
    if filtros.get("vencidas") == "1":
        clientes = clientes.filter(vencidas=True)
    if filtros.get("activo") in {"1", "0"}:
        clientes = clientes.filter(activo=filtros["activo"] == "1")
    orden = ["conciliacion", "-saldo"] if filtros.get("orden") == "saldo" else []
    pagina = Paginator(
        clientes.order_by(*prioridad, *orden, "nombre", "pk"), 30
    ).get_page(request.GET.get("page"))
    if q:
        for ficha in pagina:
            ficha.coincidencia = tipo_coincidencia(ficha.prioridad)
    consulta = QueryDict("", mutable=True)
    consulta.update({k: v for k, v in filtros.items() if k != "page" and v})
    sin_pagina = consulta.urlencode()
    if pagina.number > 1 or "page" in filtros:
        consulta["page"] = str(pagina.number)
    fragmento = request.GET.get("fragmento") == "abono"
    return render(
        request,
        (
            "inventario/fiados/listado.html"
            if fragmento
            else "inventario/fiados/panel.html"
        ),
        {
            "totales": indicadores(auditadas, vencidas, hoy),
            "hoy": hoy,
            "pagina": pagina,
            "filtros": filtros,
            "q": q,
            "vista": vista,
            "vistas": vistas,
            "puede_abonar": request.user.has_perm(fiados.REGISTRAR_ABONO),
            "sin_pagina": sin_pagina,
            "lista": consulta.urlencode(),
        },
    )


def cliente_html(cliente_id):
    try:
        return cliente_existente(cliente_id)
    except caja.ErrorCaja as error:
        raise Http404("Cliente no encontrado.") from error


def cuenta_html(cuenta_id):
    try:
        return fiados.obtener_cuenta(cuenta_id)
    except caja.ErrorCaja as error:
        raise Http404("Cuenta no encontrada.") from error


def situacion_cliente(titular):
    try:
        return fiados.saldo_cliente(titular)
    except caja.ErrorCaja:
        return None


@never_cache
@permiso_requerido(fiados.CONSULTAR_CUENTAS)
@require_GET
def cliente(request, cliente_id):
    titular = cliente_html(cliente_id)
    lista = request.GET.get("lista", "")
    situacion = situacion_cliente(titular)
    propias = CuentaPorCobrar.objects.filter(titular.titularidad_financiera())
    auditadas = fiados.cuentas_auditadas(propias)
    predeterminado = "pendientes"
    if situacion is None:
        predeterminado = "por_conciliar"
    elif not situacion["pendientes"]:
        predeterminado = "pagadas"
    estado = request.GET.get("estado", predeterminado)
    estado = estado if estado in CUENTAS else predeterminado
    cuentas, mas_cuentas = pagina_cursor(
        request,
        auditadas.filter(CUENTAS[estado]),
        "cuentas_antes_de",
    )
    pagos, mas_pagos = pagina_cursor(
        request,
        PagoCliente.objects.filter(
            titular.titularidad_financiera("cuenta_por_cobrar__cliente")
        ).select_related("usuario", "cuenta_por_cobrar"),
        "abonos_antes_de",
    )
    cuentas = [cuenta_json(c) for c in cuentas]
    puede_abonar = request.user.has_perm(fiados.REGISTRAR_ABONO)
    cuenta_unica = None
    hay_cuentas_para_abonar = bool(situacion and situacion["pendientes"])
    if puede_abonar and situacion is None:
        pagables = list(
            auditadas.filter(fiados.PAGABLES).values("id", "numero_documento")[:2]
        )
        hay_cuentas_para_abonar = bool(pagables)
        if len(pagables) == 1:
            cuenta_unica = pagables[0]
    elif puede_abonar and situacion and situacion["pendientes"] == 1:
        if estado == "pendientes" and not request.GET.get("cuentas_antes_de"):
            cuenta_unica = next(iter(cuentas), None)
        else:
            cuenta_unica = (
                propias.filter(fiados.PENDIENTES)
                .values("id", "numero_documento")
                .first()
            )
    origen_cuenta = QueryDict(mutable=True)
    origen_cuenta.update({"lista": lista, "estado": estado, "ficha": titular.pk})
    for campo in CURSORES_FICHA:
        if campo in request.GET:
            origen_cuenta["ficha_" + campo] = request.GET[campo]
    consulta = QueryDict(lista)
    admin = es_administrador(request.user)
    if not admin and consulta.get("estado") == "archivados":
        consulta = consulta.copy()
        consulta.pop("estado")
    archivado = (
        titular.archivado_fiados
        and situacion is not None
        and not situacion["pendientes"]
    )
    return render(
        request,
        "inventario/fiados/cliente.html",
        {
            "cliente": titular,
            "situacion": situacion,
            "estado": estado,
            "estados": {
                "pendientes": "Pendientes",
                "pagadas": "Fiados pagados",
                "canceladas": "Canceladas",
                "todas": "Todas",
                **({"por_conciliar": "Por conciliar"} if situacion is None else {}),
            },
            "limite_valido": titular.limite_credito >= 0,
            "credito_disponible": (
                max(0, titular.limite_credito - situacion["saldo"])
                if situacion is not None and titular.limite_credito > 0
                else None
            ),
            "cuentas": cuentas,
            "puede_abonar": puede_abonar,
            "cuenta_unica": cuenta_unica,
            "hay_cuentas_para_abonar": hay_cuentas_para_abonar,
            "origen_cuenta": origen_cuenta.urlencode(),
            "pagos": pagos,
            "mas_pagos": mas_pagos,
            "mas_cuentas": mas_cuentas,
            "lista": lista,
            "volver": lista_url(parametros_panel(consulta)),
            "archivado": archivado and admin,
            "puede_archivar": (
                admin
                and not titular.principal_id
                and request.user.has_perm("inventario.change_cliente")
                and (
                    archivado
                    or (
                        titular.limite_credito >= 0
                        and situacion is not None
                        and not situacion["pendientes"]
                    )
                )
            ),
            "puede_eliminar": admin
            and request.user.has_perm("inventario.delete_cliente"),
        },
    )


@never_cache
@permiso_requerido(fiados.CONSULTAR_CUENTAS)
@require_GET
def cuenta(request, cuenta_id):
    comprobar_cuenta(request)
    registro = cuenta_html(cuenta_id)
    lista = request.GET.get("lista", "")
    pagos, mas_pagos = pagina_cursor(
        request,
        registro.pagos.select_related("usuario", "cuenta_por_cobrar"),
        "abonos_antes_de",
    )
    puede_abonar = request.user.has_perm(fiados.REGISTRAR_ABONO)
    sesion_id = id_sesion_activa(request.user) if puede_abonar else None
    venta = None
    if registro.venta_id:
        venta = (
            ventas_visibles(request.user)
            .filter(pk=registro.venta_id)
            .values("id", "numero_venta", "cancelada")
            .first()
        )
    plantilla = (
        "inventario/fiados/fragmento_cuenta.html"
        if request.GET.get("fragmento") == "abono"
        else "inventario/fiados/cuenta.html"
    )
    datos = cuenta_json(registro)
    cliente = registro.cliente
    ficha_id = id_consulta(request.GET.get("ficha"))
    titular = (
        cliente.principal if ficha_id and ficha_id == cliente.principal_id else cliente
    )
    regreso = QueryDict(mutable=True)
    regreso["lista"] = lista
    estado = request.GET.get("estado")
    if estado in CUENTAS:
        regreso["estado"] = estado
    for campo in CURSORES_FICHA:
        cursor = id_consulta(request.GET.get("ficha_" + campo))
        if cursor is not None:
            regreso[campo] = str(cursor)
    volver = (
        reverse("fiados_cliente_html", args=(titular.pk,)) + "?" + regreso.urlencode()
    )
    return render(
        request,
        plantilla,
        {
            "registro": registro,
            "cuenta": datos,
            "cliente": cliente,
            "situacion": situacion_cliente(titular),
            "titular": titular,
            "volver": volver,
            "venta": venta,
            "pagos": pagos,
            "mas_pagos": mas_pagos,
            "lista": lista,
            "puede_abonar": puede_abonar,
            "caja_abierta": sesion_id is not None,
            "sesion_caja_id": sesion_id,
            "cuenta_pagable": datos["saldo"] is not None and datos["saldo"] > 0,
        },
    )
