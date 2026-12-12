import re

from django.core.exceptions import ValidationError


def normalizar_codigo(valor):
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ValidationError("El código de barras debe ser texto.")
    codigo = valor.strip().upper()
    if len(codigo) > 50 or re.search(r"[\x00-\x1f\x7f]", codigo):
        raise ValidationError(
            "El código de barras admite hasta 50 caracteres visibles."
        )
    return codigo or None


def digito_valido(codigo):
    return (
        sum(
            int(digito) * (1 if posicion % 2 == 0 else 3)
            for posicion, digito in enumerate(reversed(codigo))
        )
        % 10
        == 0
    )


def expandir_upce(codigo):
    if not re.fullmatch(r"[01][0-9]{7}", codigo):
        return None
    sistema, a, b, c, d, e, f, control = codigo
    if f in "012":
        base = f"{a}{b}{f}0000{c}{d}{e}"
    elif f == "3":
        base = f"{a}{b}{c}00000{d}{e}"
    elif f == "4":
        base = f"{a}{b}{c}{d}00000{e}"
    else:
        base = f"{a}{b}{c}{d}{e}0000{f}"
    upca = sistema + base + control
    return upca if digito_valido(upca) else None


def variantes_comerciales(codigo, formato=""):
    longitudes = {"EAN13": 13, "EAN8": 8, "UPCA": 12}
    if formato in longitudes or (not formato and re.fullmatch(r"[0-9]{13}", codigo)):
        longitud = longitudes.get(formato, 13)
        if not re.fullmatch(rf"[0-9]{{{longitud}}}", codigo) or not digito_valido(
            codigo
        ):
            raise ValidationError(
                "El código de barras tiene un dígito verificador inválido."
            )
    elif formato == "UPCE":
        if not expandir_upce(codigo):
            raise ValidationError("El código UPC-E es inválido.")
    elif formato not in ("", "Code128", "Code39", "Code39Std", "Code39Ext"):
        raise ValidationError("El formato del código de barras no está admitido.")
    if formato in ("EAN8", "Code128", "Code39", "Code39Std", "Code39Ext"):
        return {codigo}
    return equivalencias(codigo)


def equivalencias(codigo):
    """Devuelve representaciones literales que comparten el mismo UPC/EAN."""
    variantes = {codigo}
    if re.fullmatch(r"0[0-9]{12}", codigo) and digito_valido(codigo):
        upca = codigo[1:]
    elif re.fullmatch(r"[0-9]{12}", codigo) and digito_valido(codigo):
        upca = codigo
    else:
        upca = expandir_upce(codigo)
    if not upca:
        return variantes
    variantes.update((upca, "0" + upca))
    sistema, a, b, c, d, e, p, q, r, s, t, control = upca
    if sistema not in "01":
        return variantes
    if c in "012" and d + e + p + q == "0000":
        variantes.add(sistema + a + b + r + s + t + c + control)
    if d + e + p + q + r == "00000":
        variantes.add(sistema + a + b + c + s + t + "3" + control)
    if e + p + q + r + s == "00000":
        variantes.add(sistema + a + b + c + d + t + "4" + control)
    if p + q + r + s == "0000" and t in "56789":
        variantes.add(sistema + a + b + c + d + e + t + control)
    return variantes


def validar_disponible(codigo, producto=None):
    if not codigo:
        return
    from .models import Producto

    coincidencias = Producto.objects.filter(codigo_barras__in=equivalencias(codigo))
    if producto and producto.pk:
        coincidencias = coincidencias.exclude(pk=producto.pk)
    if coincidencias.exists():
        raise ValidationError(
            "El código de barras o su equivalente pertenece a otro producto."
        )
