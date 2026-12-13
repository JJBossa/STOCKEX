from hashlib import sha256

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponseNotModified, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.http import parse_etags, parse_header_parameters, urlencode
from django.utils.text import compress_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_cookie, vary_on_headers

from .access import permiso_requerido
from .codigos_barras import normalizar_codigo, validar_disponible, variantes_comerciales
from .models import Producto
from .navegacion_productos import contexto_listado_productos
from .utils import es_administrador


def _comprobar_codigo(request, producto=None):
    try:
        codigo = normalizar_codigo(request.GET.get("codigo"))
        if not codigo:
            raise ValidationError("Código vacío.")
        variantes_comerciales(codigo, request.GET.get("formato", ""))
    except ValidationError:
        return JsonResponse({"error": "codigo_invalido"}, status=400)
    try:
        validar_disponible(codigo, producto)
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


def _fila_producto(fila):
    pk, sku, nombre, categoria, precio, codigo_barras, _ = fila
    return {
        "id": pk,
        "sku": sku,
        "nombre": nombre,
        "categoria": categoria,
        "precio": int(precio),
        "codigo_barras": codigo_barras,
    }


def _filas_productos(queryset):
    return queryset.values_list(
        "pk", "sku", "nombre", "categoria__nombre", "precio", "codigo_barras", "activo"
    )


@never_cache
@permiso_requerido("inventario.view_producto")
@require_safe
def resolver_codigo_producto(request):
    try:
        codigo = normalizar_codigo(request.GET.get("codigo"))
        if not codigo:
            raise ValidationError("Código vacío.")
        variantes = variantes_comerciales(codigo, request.GET.get("formato", ""))
    except ValidationError:
        return JsonResponse({"estado": "invalido"}, status=400)
    filas = list(
        _filas_productos(
            Producto.objects.filter(activo=True, codigo_barras__in=variantes).order_by()
        )[:2]
    )
    if not filas:
        return JsonResponse({"estado": "ausente"})
    if len(filas) > 1:
        return JsonResponse({"estado": "ambiguo"})
    return JsonResponse({"estado": "encontrado", "producto": _fila_producto(filas[0])})


@never_cache
@vary_on_cookie
@vary_on_headers("Accept-Encoding")
@permiso_requerido("inventario.view_producto")
@require_safe
def catalogo_productos(request):
    gestion = request.GET.get("gestion") == "codigos" and es_administrador(request.user)
    base = Producto.objects.all() if gestion else Producto.objects.filter(activo=True)
    filas = _filas_productos(base.order_by("pk"))
    respuesta = JsonResponse(
        {
            "productos": [
                (
                    {**_fila_producto(fila), "activo": fila[-1]}
                    if gestion
                    else _fila_producto(fila)
                )
                for fila in filas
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
    listado = contexto_listado_productos(request.GET)
    contexto = {}
    if request.GET.get("vista") == "lista":
        contexto["catalogo_nativo"] = True
        filas = (
            Producto.objects.filter(activo=True)
            .select_related("categoria")
            .only("nombre", "sku", "precio", "categoria__nombre", "codigo_barras")
            .order_by("nombre", "sku", "pk")
        )
        contexto["pagina"] = Paginator(filas, 30).get_page(request.GET.get("page"))
        listado = {"vista": "lista", "page": contexto["pagina"].number}
        contexto["consulta_nativa"] = urlencode(listado)
    contexto["url_productos"] = reverse("productos", query=listado)
    contexto["url_agregar"] = reverse("agregar_producto", query=listado)
    return render(request, "inventario/productos.html", contexto)


@never_cache
@permiso_requerido("inventario.view_producto")
@require_safe
def consultar_producto(request, producto_id):
    producto = get_object_or_404(
        Producto.objects.filter(activo=True)
        .select_related("categoria")
        .only(
            "nombre",
            "sku",
            "categoria__nombre",
            "precio",
            "descripcion",
            "codigo_barras",
        ),
        pk=producto_id,
    )
    contexto = contexto_listado_productos(request.GET)
    return render(
        request,
        "inventario/consulta_producto.html",
        {
            "producto": producto,
            "url_productos": reverse("productos", query=contexto),
            "url_editar": reverse(
                "editar_producto",
                args=[producto_id],
                query={**contexto, "origen": "consulta"},
            ),
            "url_ficha": reverse(
                "detalle_producto", args=[producto_id], query=contexto
            ),
        },
    )
