from django.core.exceptions import PermissionDenied
from django.db.models import Case, Exists, OuterRef, Q, Value, When
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.contrib import messages
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .access import permiso_requerido
from .busqueda_clientes import id_cliente, similitud_nombre
from .caja import ErrorCaja
from .consolidacion_clientes import (
    CAMPOS_COMPARACION,
    PERMISO,
    consolidar,
    resumir_fichas,
    revisar,
    sellar_revision,
)
from .models import Cliente

POR_PAGINA = 8
VECINOS_POR_FICHA = 12
CLAVES = ("rut_busqueda", "nombre_busqueda", "telefono_busqueda", "bloque_nombre")


def pares_pagina(despues):
    fichas = Cliente.objects.filter(principal__isnull=True)
    posible = Q(pk__in=[])
    for campo in CLAVES:
        posible |= Q(**{campo: OuterRef(campo)}) & ~Q(**{campo: ""})
    origenes = list(
        fichas.filter(pk__gt=despues)
        .filter(Exists(fichas.filter(pk__gt=OuterRef("pk")).filter(posible)))
        .order_by("pk")[: POR_PAGINA + 1]
    )
    siguiente = origenes[POR_PAGINA - 1].pk if len(origenes) > POR_PAGINA else None
    origenes = origenes[:POR_PAGINA]
    consultas = []
    for origen in origenes:
        criterios = [
            Q(**{campo: valor}) for campo in CLAVES if (valor := getattr(origen, campo))
        ]
        combinado = Q(pk__in=[])
        for criterio in criterios:
            combinado |= criterio
        prioridad = Case(
            *(When(criterio, then=Value(i)) for i, criterio in enumerate(criterios)),
            default=Value(len(criterios)),
        )
        vecinos = (
            fichas.filter(combinado, pk__gt=origen.pk)
            .order_by(prioridad, "pk")
            .values("pk")[:VECINOS_POR_FICHA]
        )
        consultas.append(
            fichas.filter(pk__in=vecinos)
            .order_by()
            .annotate(origen=Value(origen.pk))
            .values_list("origen", "pk")
        )
    if not consultas:
        return [], siguiente
    pares = (
        consultas[0].union(*consultas[1:], all=True)
        if len(consultas) > 1
        else consultas[0]
    )
    origen_por_id = {ficha.pk: ficha for ficha in origenes}
    pares = sorted(pares)
    vecinos = Cliente.objects.in_bulk({destino for _, destino in pares})
    candidatos = []
    for primero, segundo in pares:
        origen, vecino = origen_por_id[primero], vecinos.get(segundo)
        if vecino is None or vecino.principal_id is not None:
            continue
        motivos = []
        if origen.rut_busqueda and origen.rut_busqueda == vecino.rut_busqueda:
            motivos.append("RUT coincidente")
        if origen.nombre_busqueda and origen.nombre_busqueda == vecino.nombre_busqueda:
            motivos.append("Nombre coincidente")
        elif similitud_nombre(origen.nombre_busqueda, vecino.nombre_busqueda) >= 0.8:
            motivos.append("Nombre similar")
        if (
            origen.telefono_busqueda
            and origen.telefono_busqueda == vecino.telefono_busqueda
        ):
            motivos.append("Teléfono coincidente")
        if motivos:
            candidatos.append((primero, segundo, motivos, "RUT coincidente" in motivos))
    candidatos.sort(key=lambda par: (not par[3], par[0], par[1]))
    ids = {pk for primero, segundo, *_ in candidatos for pk in (primero, segundo)}
    completas = resumir_fichas(Cliente.objects.filter(pk__in=ids)).in_bulk()
    return [
        (completas[a], completas[b], motivos, fuerte)
        for a, b, motivos, fuerte in candidatos
        if a in completas and b in completas
    ], siguiente


def comprobar_lectura(request):
    if not request.user.has_perm("inventario.view_cliente"):
        raise PermissionDenied


@never_cache
@permiso_requerido(PERMISO, administrativo=True)
@require_GET
def posibles_duplicados(request):
    comprobar_lectura(request)
    cursor = request.GET.get("despues")
    despues = id_cliente(cursor) if cursor else 0
    if despues is None:
        raise Http404("Página inválida.")
    pares, siguiente = pares_pagina(despues)
    return render(
        request,
        "inventario/clientes/duplicados.html",
        {"pares": pares, "siguiente": siguiente},
    )


@never_cache
@permiso_requerido(PERMISO, administrativo=True)
@require_http_methods(["GET", "POST"])
def comparar_clientes(request):
    comprobar_lectura(request)
    datos = request.POST if request.method == "POST" else request.GET
    principal_id = id_cliente(datos.get("principal", "").strip().lower())
    duplicado_id = id_cliente(datos.get("duplicado", "").strip().lower())
    if not principal_id or not duplicado_id:
        messages.error(request, "Indica los identificadores de ambas fichas.")
        return redirect("posibles_duplicados")

    error = None
    if request.method == "POST":
        try:
            if datos.get("confirmar") != "si":
                raise ErrorCaja(
                    "confirmacion_requerida", "Confirma que revisaste ambas fichas."
                )
            consolidar(
                request.user,
                principal_id,
                duplicado_id,
                sello=datos.get("sello", ""),
                motivo=datos.get("motivo", ""),
                limite=datos.get("limite", ""),
            )
        except ErrorCaja as conflicto:
            if conflicto.estado == 503:
                return HttpResponse(
                    conflicto.datos["mensaje"], status=503, headers={"Retry-After": "1"}
                )
            error = conflicto
        else:
            messages.success(
                request,
                "Las fichas quedaron vinculadas. Las operaciones conservan su ficha de origen.",
            )
            return redirect("detalle_cliente", cliente_id=principal_id)

    fichas = resumir_fichas(
        Cliente.objects.filter(pk__in=(principal_id, duplicado_id))
    ).in_bulk()
    principal, duplicado = fichas.get(principal_id), fichas.get(duplicado_id)
    if principal is None or duplicado is None:
        raise Http404("No se encontró una de las fichas.")
    resumen = sello = bloqueo = None
    try:
        resumen = revisar(principal, duplicado)
        sello = sellar_revision(principal, duplicado, resumen, request.user)
    except ErrorCaja as conflicto:
        bloqueo = conflicto.datos["mensaje"]
    return render(
        request,
        "inventario/clientes/comparar.html",
        {
            "principal": principal,
            "duplicado": duplicado,
            "filas": [
                (etiqueta, getattr(principal, campo), getattr(duplicado, campo))
                for campo, etiqueta in CAMPOS_COMPARACION
            ],
            "invertir": f"{reverse('comparar_clientes')}?principal={duplicado.pk}&duplicado={principal.pk}",
            "resumen": resumen,
            "sello": sello,
            "bloqueo": bloqueo,
            "error": error.datos["mensaje"] if error else "",
            "motivo": datos.get("motivo", ""),
        },
        status=error.estado if error else 200,
    )
