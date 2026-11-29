"""Búsqueda acotada para selección y revisión de fichas."""

import re
from difflib import SequenceMatcher

from django.db.models import Case, Q, Value, When

from .identidad_clientes import bloque_nombre, normalizar_nombre, normalizar_telefono
from .models import Cliente
from .rut_clientes import normalizar_rut

MAX_ID = 2**63 - 1
MAX_RESULTADOS = 20
MAX_CANDIDATOS = 160


def id_cliente(consulta):
    coincidencia = re.fullmatch(r"(?:cliente\s*#|#)?([0-9]{1,19})", consulta)
    if coincidencia:
        numero = int(coincidencia[1])
        if 0 < numero <= MAX_ID:
            return numero
    return None


def similitud_nombre(primero, segundo):
    if min(len(primero), len(segundo)) < 4 or primero == segundo:
        return 0
    return SequenceMatcher(None, primero, segundo, autojunk=False).ratio()


def coincidencias(consulta, *, email=False):
    nombre = normalizar_nombre(consulta)
    pk = id_cliente(nombre)
    rut = normalizar_rut(consulta)
    telefono = normalizar_telefono(consulta)
    exactas = Q(pk=pk) if pk else Q(pk__in=[])
    identidad = exactas
    parciales = Q(pk__in=[])
    if rut:
        identidad |= Q(rut_busqueda=rut)
    if len(telefono) >= 7:
        identidad |= Q(telefono_busqueda=telefono)
    exactas = identidad
    if nombre.isalnum() or len(nombre) >= 2:
        exactas |= Q(nombre_busqueda=nombre)
    if len(nombre) >= 2:
        parciales |= Q(nombre_busqueda__contains=nombre)
        if telefono or rut:
            parciales |= Q(rut__icontains=consulta)
        if len(telefono) >= 5:
            parciales |= Q(telefono_busqueda__endswith=telefono)
        if email:
            exactas |= Q(email__iexact=consulta)
            parciales |= Q(email__icontains=consulta)
    return nombre, identidad, exactas, parciales


def clientes_encontrados(clientes, consulta, *, email=False):
    if "#" in consulta and (pk := id_cliente(normalizar_nombre(consulta))):
        return clientes.filter(pk=pk).annotate(prioridad=Value(0))
    nombre, identidad, exactas, parciales = coincidencias(consulta, email=email)
    similares = []
    bloque = bloque_nombre(nombre)
    if bloque and len(nombre) >= 4 and any(c.isalpha() for c in nombre):
        candidatos = (
            clientes.filter(bloque_nombre=bloque)
            .exclude(exactas | parciales)
            .order_by("pk")
            .values_list("pk", "nombre_busqueda")[:MAX_CANDIDATOS]
        )
        puntuados = sorted(
            ((similitud_nombre(nombre, otro), pk) for pk, otro in candidatos),
            key=lambda par: (-par[0], par[1]),
        )
        similares = [pk for puntuacion, pk in puntuados if puntuacion >= 0.8][:8]
    orden = Case(
        When(identidad, then=Value(0)),
        When(exactas, then=Value(1)),
        When(parciales, then=Value(2)),
        default=Value(3),
    )
    return clientes.filter(exactas | parciales | Q(pk__in=similares)).annotate(
        prioridad=orden
    )


def tipo_coincidencia(prioridad):
    return ("exacta", "exacta", "parcial", "aproximada")[prioridad]


def cliente_json(cliente):
    return {"id": cliente.pk, "nombre": cliente.nombre, "rut": cliente.rut}


def clientes_pos(consulta, *, clasificar=False):
    activos = Cliente.objects.filter(Q(activo=True) | Q(principal__activo=True))
    resultados = (
        clientes_encontrados(activos, consulta)
        .select_related("principal")
        .order_by("prioridad", "nombre_busqueda", "pk")[: MAX_RESULTADOS * 3]
    )
    seleccionables = {}
    for resultado in resultados:
        cliente = resultado.principal or resultado
        if cliente.pk in seleccionables:
            continue
        datos = cliente_json(cliente)
        if clasificar:
            datos.update(
                identificador=cliente.identificador,
                coincidencia=tipo_coincidencia(resultado.prioridad),
                telefono_final=cliente.telefono_busqueda[-4:],
            )
        seleccionables[cliente.pk] = datos
        if len(seleccionables) == MAX_RESULTADOS:
            break
    return list(seleccionables.values())
