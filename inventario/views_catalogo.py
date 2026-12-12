from hashlib import sha256

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponseNotModified, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.http import parse_etags, parse_header_parameters
from django.utils.text import compress_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_cookie, vary_on_headers

from .access import permiso_requerido
from .models import Producto
from .validators import validate_sku_unico


def _comprobar_codigo(request, producto=None):
    codigo = request.GET.get("codigo", "").strip().upper()
    if (
        not codigo
        or "\x00" in codigo
        or len(codigo) > Producto._meta.get_field("sku").max_length
    ):
        return JsonResponse({"error": "codigo_invalido"}, status=400)
    try:
        validate_sku_unico(codigo, producto)
    except ValidationError:
        return JsonResponse({"disponible": False})
    return JsonResponse({"disponible": True})


@never_cache
@permiso_requerido("inventario.add_producto", administrativo=True)
@require_safe
def comprobar_codigo_nuevo(request):
    return _comprobar_codigo(request)


@never_cache
@permiso_requerido("inventario.change_producto", administrativo=True)
@require_safe
def comprobar_codigo_edicion(request, producto_id):
    producto = get_object_or_404(Producto.objects.only("pk"), pk=producto_id)
    return _comprobar_codigo(request, producto)


def acepta_gzip(cabecera):
    comodin = False
    for opcion in cabecera.split(","):
        algoritmo, parametros = parse_header_parameters(opcion)
        if algoritmo not in {"gzip", "*"}:
            continue
        try:
            aceptado = 0 < float(parametros.get("q", "1")) <= 1
        except ValueError:
            aceptado = False
        if algoritmo == "gzip":
            return aceptado
        comodin = aceptado
    return comodin


@never_cache
@vary_on_cookie
@vary_on_headers("Accept-Encoding")
@permiso_requerido("inventario.view_producto")
@require_safe
def catalogo_productos(request):
    filas = (
        Producto.objects.filter(activo=True)
        .order_by("pk")
        .values_list("pk", "sku", "nombre", "categoria__nombre", "precio")
    )
    respuesta = JsonResponse(
        {
            "productos": [
                {
                    "id": pk,
                    "sku": sku,
                    "nombre": nombre,
                    "categoria": categoria,
                    "precio": int(precio),
                }
                for pk, sku, nombre, categoria, precio in filas
            ]
        },
        json_dumps_params={"ensure_ascii": False, "separators": (",", ":")},
    )
    etag = f'"{sha256(respuesta.content).hexdigest()}"'
    etiquetas = parse_etags(request.headers.get("If-None-Match", ""))
    if any(etiqueta.removeprefix("W/") in (etag, "*") for etiqueta in etiquetas):
        respuesta = HttpResponseNotModified()
    elif len(respuesta.content) >= 200 and acepta_gzip(
        request.headers.get("Accept-Encoding", "")
    ):
        comprimido = compress_string(respuesta.content, max_random_bytes=100)
        if len(comprimido) < len(respuesta.content):
            respuesta.content = comprimido
            respuesta["Content-Encoding"] = "gzip"
            etag = f"W/{etag}"
    respuesta["ETag"] = etag
    return respuesta


@never_cache
@permiso_requerido("inventario.view_producto")
@require_safe
def productos(request):
    contexto = {}
    if request.GET.get("vista") == "lista":
        contexto["catalogo_nativo"] = True
        filas = (
            Producto.objects.filter(activo=True)
            .select_related("categoria")
            .only("nombre", "sku", "precio", "categoria__nombre")
            .order_by("nombre", "sku", "pk")
        )
        contexto["pagina"] = Paginator(filas, 30).get_page(request.GET.get("page"))
    return render(request, "inventario/productos.html", contexto)


@never_cache
@permiso_requerido("inventario.view_producto")
@require_safe
def consultar_producto(request, producto_id):
    producto = get_object_or_404(
        Producto.objects.filter(activo=True)
        .select_related("categoria")
        .only("nombre", "sku", "categoria__nombre", "precio", "descripcion"),
        pk=producto_id,
    )
    return render(request, "inventario/consulta_producto.html", {"producto": producto})
