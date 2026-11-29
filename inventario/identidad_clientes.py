"""Claves de búsqueda de clientes, independientes del formato de la ficha."""

import re
from unicodedata import combining, normalize

from .rut_clientes import normalizar_rut

CAMPOS_IDENTIDAD = {
    "nombre": ("nombre_busqueda", "bloque_nombre"),
    "rut": ("rut_busqueda",),
    "telefono": ("telefono_busqueda",),
}


def normalizar_nombre(nombre):
    simple = "".join(
        c for c in normalize("NFKD", nombre.casefold()) if not combining(c)
    )
    return " ".join(simple.split())[:600]


def bloque_nombre(nombre):
    primer_termino = re.search(r"[^\W_]+", nombre)
    return primer_termino[0][:2] if primer_termino else ""


def normalizar_telefono(telefono):
    if not telefono or not re.fullmatch(r"[+0-9() .\-\s]+", telefono):
        return ""
    digitos = re.sub(r"\D", "", telefono)
    if len(digitos) == 13 and digitos.startswith("0056"):
        return digitos[4:]
    if len(digitos) == 11 and digitos.startswith("56"):
        return digitos[2:]
    return digitos


def claves_identidad(cliente):
    nombre = normalizar_nombre(cliente.nombre)
    return {
        "nombre_busqueda": nombre,
        "bloque_nombre": bloque_nombre(nombre),
        "rut_busqueda": normalizar_rut(cliente.rut) or "",
        "telefono_busqueda": normalizar_telefono(cliente.telefono),
    }
