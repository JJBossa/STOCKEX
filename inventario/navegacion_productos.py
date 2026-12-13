import re

from .models import Categoria


def contexto_listado_productos(parametros):
    """Valida el contexto del listado que puede viajar entre páginas de Productos."""
    vista = parametros.get("vista", "")
    if vista:
        pagina = parametros.get("page", "1")
        if vista == "lista" and re.fullmatch(r"[1-9][0-9]{0,9}", pagina):
            return {"vista": vista, "page": pagina}
        return {}

    contexto = {}
    for campo, maximo in (("q", 200), ("categoria", 100)):
        valor = parametros.get(campo, "")
        if len(valor) > maximo or re.search(r"[\x00-\x1f\x7f]", valor):
            return {}
        if valor.strip():
            contexto[campo] = valor
    if (
        "categoria" in contexto
        and not Categoria.objects.filter(nombre=contexto["categoria"]).exists()
    ):
        return {}

    codigo = parametros.get("codigo", "")
    if codigo:
        if codigo not in {"con", "sin"}:
            return {}
        contexto["codigo"] = codigo

    for campo in ("pagina", "fila"):
        valor = parametros.get(campo, "")
        if valor:
            if not re.fullmatch(r"[1-9][0-9]{0,9}", valor):
                return {}
            contexto[campo] = valor
    return contexto
