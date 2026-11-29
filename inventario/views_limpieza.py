import logging

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import DatabaseError, IntegrityError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST, require_safe

from . import limpieza_financiera as limpieza
from .caja import ErrorCaja, MAX_ID
from .models import EliminacionFinanciera, SesionCaja

logger = logging.getLogger(__name__)


def tipos_autorizados(usuario):
    return [tipo for tipo in limpieza.PERMISOS if limpieza.autorizado(usuario, tipo)]


def ids_solicitados(valores):
    ids = []
    for valor in valores:
        if not (valor.isascii() and valor.isdecimal() and 1 <= len(valor) <= 19):
            raise limpieza.seleccion_invalida()
        pk = int(valor)
        if not 1 <= pk <= MAX_ID:
            raise limpieza.seleccion_invalida()
        ids.append(pk)
    return ids


def contexto_ventas(usuario, ventas):
    if not limpieza.habilitada() or not limpieza.autorizado(usuario, limpieza.VENTAS):
        return {}
    candidatas = [venta for venta in ventas if venta.cancelada]
    if not candidatas:
        return {"limpieza_ventas_disponible": True}
    ids = [venta.pk for venta in candidatas]
    try:
        plan = limpieza.planificar(usuario, limpieza.VENTAS, ids)
    except ErrorCaja as error:
        for venta in candidatas:
            venta.bloqueos_limpieza = [error.datos["mensaje"]]
        return {"limpieza_ventas_disponible": True}
    except DatabaseError:
        logger.exception("No se pudo evaluar la selección del historial")
        for venta in candidatas:
            venta.bloqueos_limpieza = [
                "Actualiza el historial para verificar si puedes eliminar la venta."
            ]
        return {"limpieza_ventas_disponible": True}
    permitidas = []
    for venta in candidatas:
        venta.bloqueos_limpieza = [
            *plan.problemas_ventas.get(venta.pk, ()),
            *plan.generales,
        ]
        if not venta.bloqueos_limpieza:
            venta.puede_limpiar = True
            permitidas.append(venta.pk)
    return {
        "limpieza_ventas_disponible": True,
        "sello_limpieza": (
            limpieza.firmar_pagina(usuario, limpieza.VENTAS, permitidas)
            if permitidas
            else ""
        ),
    }


def regreso_ventas(request):
    from .views_pos import parametros_historial, url_historial

    return url_historial(parametros_historial(request), "listar_ventas")


def regreso(request, tipo):
    return (
        regreso_ventas(request)
        if tipo == limpieza.VENTAS
        else reverse("mantenimiento_financiero")
    )


def error_limpieza(request, tipo, mensaje, estado):
    return render(
        request,
        "inventario/limpieza/error.html",
        {
            "mensaje": mensaje,
            "regreso": regreso(request, tipo),
        },
        status=estado,
    )


@never_cache
@login_required
@require_safe
def mantenimiento(request):
    tipos = tipos_autorizados(request.user)
    if not tipos:
        raise PermissionDenied
    sesiones = SesionCaja.objects.select_related("propietario").order_by("-pk")
    muestra_cajas = limpieza.CAJAS in tipos and limpieza.habilitada()
    originales = request.GET.get("cajas", "")
    if muestra_cajas and originales:
        if len(originales) > 500:
            raise Http404("Selección de cajas inválida.")
        try:
            sesiones = sesiones.filter(pk__in=ids_solicitados(originales.split(",")))
        except ErrorCaja as error:
            raise Http404("Selección de cajas inválida.") from error
    pagina = (
        Paginator(sesiones, limpieza.MAX_SELECCION[limpieza.CAJAS]).get_page(
            request.GET.get("page")
        )
        if muestra_cajas
        else None
    )
    habilitadas = (
        [sesion.pk for sesion in pagina if sesion.cerrada_en] if pagina else []
    )
    auditorias = EliminacionFinanciera.objects.filter(tipo__in=tipos).select_related(
        "usuario"
    )
    pagina_auditoria = Paginator(auditorias, 20).get_page(request.GET.get("audit"))
    return render(
        request,
        "inventario/limpieza/mantenimiento.html",
        {
            "habilitada": limpieza.habilitada(),
            "pagina": pagina,
            "auditorias": pagina_auditoria,
            "limite": limpieza.MAX_SELECCION[limpieza.CAJAS],
            "sello": limpieza.firmar_pagina(request.user, limpieza.CAJAS, habilitadas),
        },
    )


@never_cache
@login_required
@require_POST
@csrf_protect
def previa(request, tipo):
    if tipo not in limpieza.PERMISOS:
        raise Http404
    limpieza.exigir_acceso(request.user, tipo)
    try:
        ids = ids_solicitados(request.POST.getlist("ids"))
        plan, sello, solicitud = limpieza.preparar(
            request.user, tipo, ids, request.POST.get("pagina", "")
        )
    except ErrorCaja as error:
        return error_limpieza(request, tipo, error.datos["mensaje"], error.estado)
    except DatabaseError:
        logger.exception("No se pudo preparar la limpieza financiera")
        return error_limpieza(
            request, tipo, "No se pudo revisar la selección. Vuelve a intentar.", 503
        )
    relacionadas = ""
    if (
        plan.cajas_requeridas
        and len(set(ids) | plan.cajas_requeridas)
        <= limpieza.MAX_SELECCION[limpieza.CAJAS]
    ):
        relacionadas = ",".join(
            str(i) for i in sorted(set(ids) | plan.cajas_requeridas)
        )
    return render(
        request,
        "inventario/limpieza/previa.html",
        {
            "plan": plan,
            "bloqueadas": len(plan.ids) - plan.cantidad_elegibles,
            "sello": sello,
            "solicitud": solicitud,
            "regreso": regreso(request, tipo),
            "max_motivo": limpieza.MAX_MOTIVO,
            "relacionadas": relacionadas,
            "cajas_requeridas": sorted(plan.cajas_requeridas),
        },
        status=200 if plan.permitido else 409,
    )


@never_cache
@login_required
@require_POST
@csrf_protect
def confirmar(request, tipo):
    if tipo not in limpieza.PERMISOS:
        raise Http404
    limpieza.exigir_acceso(request.user, tipo)
    try:
        recibo = limpieza.confirmar(
            request.user,
            tipo,
            request.POST.get("sello", ""),
            request.POST.get("motivo", ""),
            request.POST.get("datos_prueba"),
            request.POST.get("confirmacion"),
        )
    except ErrorCaja as error:
        return error_limpieza(request, tipo, error.datos["mensaje"], error.estado)
    except IntegrityError:
        logger.exception("Se revirtió una limpieza financiera por integridad")
        return error_limpieza(
            request,
            tipo,
            "Cambió una relación financiera. Vuelve a revisar la selección.",
            409,
        )
    except DatabaseError:
        logger.exception("No se pudo confirmar la limpieza financiera")
        return error_limpieza(
            request,
            tipo,
            "No se pudo confirmar la limpieza. Consulta el comprobante antes de reintentar.",
            503,
        )
    ruta = reverse("limpieza_recibo", args=[recibo.pk])
    if tipo == limpieza.VENTAS and request.GET:
        consulta = regreso_ventas(request).partition("?")[2]
        if consulta:
            ruta += "?" + consulta
    return redirect(ruta)


@never_cache
@login_required
@require_safe
def recibo(request, solicitud):
    tipos = tipos_autorizados(request.user)
    if not tipos:
        raise PermissionDenied
    operacion = (
        EliminacionFinanciera.objects.filter(pk=solicitud, tipo__in=tipos)
        .select_related("usuario")
        .first()
    )
    if operacion is None:
        return render(
            request,
            "inventario/limpieza/error.html",
            {
                "mensaje": "Aún no hay un comprobante confirmado para esta solicitud.",
                "regreso": reverse("mantenimiento_financiero"),
            },
            status=404,
        )
    return render(
        request,
        "inventario/limpieza/recibo.html",
        {
            "operacion": operacion,
            "referencias": operacion.referencias.items(),
            "regreso": regreso(request, operacion.tipo),
        },
    )
