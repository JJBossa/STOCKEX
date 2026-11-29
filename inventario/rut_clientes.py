import re

from django.db.models import Value
from django.db.models.functions import Replace, Upper
from django.db.models.lookups import In


def normalizar_rut(rut):
    compacto = re.sub(r"[. -]", "", rut or "").upper()
    if not re.fullmatch(r"[0-9]{1,8}[0-9K]", compacto):
        return None
    numero, verificador = str(int(compacto[:-1])), compacto[-1]
    suma = sum(int(digito) * (i % 6 + 2) for i, digito in enumerate(reversed(numero)))
    if numero != "0" and "0123456789K"[-suma % 11] == verificador:
        return f"{numero}-{verificador}"
    return None


def coincidencia_rut(rut):
    """Compara un RUT canónico con las variantes históricas de almacenamiento."""
    compacto = Upper("rut")
    for caracter in (".", " ", "-"):
        compacto = Replace(compacto, Value(caracter), Value(""))
    numero, verificador = rut.split("-")
    variantes = [numero.zfill(largo) + verificador for largo in range(len(numero), 9)]
    return In(compacto, variantes)
