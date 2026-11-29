import re


def normalizar_rut(rut):
    compacto = re.sub(r"[.\s-]", "", rut or "").upper()
    if not re.fullmatch(r"0*[0-9]{1,8}[0-9K]", compacto):
        return None
    numero, verificador = compacto[:-1].lstrip("0") or "0", compacto[-1]
    suma = sum(int(digito) * (i % 6 + 2) for i, digito in enumerate(reversed(numero)))
    if numero != "0" and "0123456789K"[-suma % 11] == verificador:
        return f"{numero}-{verificador}"
    return None
