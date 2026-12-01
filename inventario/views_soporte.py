import logging
from datetime import datetime, time, timedelta
from uuid import UUID, uuid4

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.shortcuts import get_object_or_404, redirect, render
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_safe

from .access import permiso_requerido
from .forms_soporte import (
    AccionAdminForm,
    AccionVendedorForm,
    FiltrosSoporteForm,
    ReporteForm,
)
from .models_soporte import AdjuntoSoporte, IncidenciaSoporte
from .soporte_almacenamiento import (
    AlmacenamientoSoporteError,
    AlmacenamientoSoporteOcupado,
    cupo_almacenamiento,
    leer_adjunto,
    proveedor_carga,
)
from .soporte_imagenes import MAX_ENTRADA, MAX_IMAGENES, normalizar_imagen
from .soporte_opciones import (
    ADJUNTOS,
    ADMINISTRAR,
    CREAR,
    GESTIONAR,
    PROPIAS,
    RESPONDER,
    Estado,
    Modulo,
)
from .soporte_servicio import (
    CHILE,
    MSG_ALMACENAMIENTO,
    ErrorSoporte,
    actuar,
    conteos_estados,
    contexto_tecnico,
    emitir_envio,
    identificar_envio,
    preparar_adjuntos,
    publicar_incidencia,
    registrar_intento,
    reservar_incidencia,
)
from .utils import es_administrador

logger = logging.getLogger(__name__)
ERROR_GUARDADO = "No pudimos guardar los cambios. Tu texto sigue en el formulario. Vuelve a intentar."


def _permiso(usuario, codigo):
    return usuario.has_perm(f"inventario.{codigo}")


def _publicadas():
    return IncidenciaSoporte.objects.filter(publicada__isnull=False)


@login_required
@require_safe
def ayuda(request):
    return render(request, "inventario/soporte/ayuda.html")


def _nuevo_resultado(
    request, form, proveedor, *, error=None, incidencia=None, cargar_fotos=False
):
    json = request.headers.get("Accept") == "application/json"
    if incidencia:
        destino = (
            "soporte_detalle" if _permiso(request.user, PROPIAS) else "soporte_ayuda"
        )
        url = reverse(
            destino, args=[incidencia.pk] if destino == "soporte_detalle" else []
        )
        if json:
            return JsonResponse({"id": str(incidencia.pk), "url": url})
        return redirect(url)
    estado = error.status if error else (422 if form.errors else 200)
    if json and request.method == "POST":
        return JsonResponse(
            {
                "errores": {
                    campo: list(errores) for campo, errores in form.errors.items()
                },
                "mensaje": error.mensaje if error else "Revisa los campos marcados.",
                "sin_fotos": bool(error and error.sin_fotos),
            },
            status=estado,
        )
    fragmento = request.method == "GET" and request.GET.get("modal") == "1"
    plantilla = "formulario.html" if fragmento else "nuevo.html"
    return render(
        request,
        f"inventario/soporte/{plantilla}",
        {
            "form": form,
            "adjuntos_activos": bool(proveedor),
            "error": error,
            "permitir_sin_fotos": bool(cargar_fotos or (error and error.sin_fotos)),
        },
        status=estado,
    )


@permiso_requerido(f"inventario.{CREAR}")
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("asunto", "descripcion", "envio")
def nuevo(request):
    proveedor = proveedor_carga()
    if request.method == "GET":
        origen = request.GET.get("modulo", "")
        if origen not in Modulo.values:
            origen = ""
        form = ReporteForm(
            auto_id="soporte_%s",
            initial={"modulo": origen, "envio": emitir_envio(request.user, origen)},
        )
        return _nuevo_resultado(request, form, proveedor)
    form = ReporteForm(request.POST, auto_id="soporte_%s")
    archivos = request.FILES.getlist("fotos")
    sin_fotos = request.POST.get("accion") == "sin_fotos"
    try:
        clave, origen = identificar_envio(request.user, request.POST.get("envio", ""))
    except ValidationError as error:
        form.add_error("envio", error)
        return _nuevo_resultado(request, form, proveedor)
    try:
        enviada = _publicadas().filter(clave_envio=clave, creador=request.user).first()
        if enviada:
            return _nuevo_resultado(request, form, proveedor, incidencia=enviada)
        if not form.is_valid():
            return _nuevo_resultado(
                request, form, proveedor, cargar_fotos=bool(archivos)
            )
        if not sin_fotos and archivos:
            if not proveedor:
                raise ErrorSoporte(
                    "La carga de fotos está desactivada. Puedes enviar el reporte sin fotografías.",
                    status=503,
                    sin_fotos=True,
                )
            if len(archivos) > MAX_IMAGENES or any(
                a.size > MAX_ENTRADA for a in archivos
            ):
                raise ErrorSoporte(
                    "Selecciona hasta 3 imágenes de 5 MiB cada una.", sin_fotos=True
                )
        datos = {
            campo: valor
            for campo, valor in form.cleaned_data.items()
            if campo != "envio"
        }
        nombre_proveedor = (
            proveedor.nombre if proveedor and archivos and not sin_fotos else ""
        )
        with cupo_almacenamiento(nombre_proveedor):
            reservada = reservar_incidencia(
                request.user, clave, datos, contexto_tecnico(request, origen)
            )
            imagenes = []
            if archivos and not sin_fotos and not reservada.publicada:
                registrar_intento(reservada.pk)
                imagenes = [normalizar_imagen(a) for a in archivos]
                preparar_adjuntos(reservada.pk, imagenes, proveedor)
            incidencia = publicar_incidencia(
                reservada.pk, datos, imagenes, proveedor, sin_fotos=sin_fotos
            )
        if not incidencia:
            logger.warning("Soporte no obtuvo confirmación de Storage.")
            raise ErrorSoporte(MSG_ALMACENAMIENTO, status=503, sin_fotos=True)
        return _nuevo_resultado(request, form, proveedor, incidencia=incidencia)
    except ValidationError as error:
        resultado = ErrorSoporte(error.messages[0], sin_fotos=True)
    except ErrorSoporte as error:
        resultado = error
    except AlmacenamientoSoporteOcupado:
        resultado = ErrorSoporte(
            "La carga de fotografías está ocupada. Reintenta o envía el reporte sin fotografías.",
            status=503,
            sin_fotos=True,
        )
    except DatabaseError:
        logger.warning("Soporte no pudo guardar un envío en la base de datos.")
        resultado = ErrorSoporte(ERROR_GUARDADO, status=503, sin_fotos=bool(archivos))
    return _nuevo_resultado(request, form, proveedor, error=resultado)


@permiso_requerido(f"inventario.{PROPIAS}")
@require_safe
def propios(request):
    registros = _publicadas().filter(creador=request.user).order_by("-publicada", "id")
    return render(
        request,
        "inventario/soporte/lista.html",
        {
            "pagina": Paginator(registros, 20).get_page(request.GET.get("page")),
        },
    )


def _filtrar(registros, datos):
    for campo in ("estado", "categoria", "prioridad", "modulo"):
        if datos[campo]:
            registros = registros.filter(**{campo: datos[campo]})
    if datos["vendedor"]:
        registros = registros.filter(creador__username__icontains=datos["vendedor"])
    if datos["desde"]:
        registros = registros.filter(
            publicada__gte=datetime.combine(datos["desde"], time.min, CHILE)
        )
    if datos["hasta"] and datos["hasta"].year < 9999:
        dia_siguiente = datos["hasta"] + timedelta(days=1)
        registros = registros.filter(
            publicada__lt=datetime.combine(dia_siguiente, time.min, CHILE)
        )
    if datos["q"]:
        try:
            pk = UUID(datos["q"])
        except ValueError:
            registros = registros.filter(asunto__icontains=datos["q"])
        else:
            registros = registros.filter(pk=pk)
    return registros


@permiso_requerido(f"inventario.{ADMINISTRAR}", administrativo=True)
@require_safe
def administracion(request):
    registros = _publicadas().select_related("creador").order_by("-publicada", "id")
    conteos = conteos_estados(registros)
    form = FiltrosSoporteForm(request.GET)
    if form.is_valid():
        registros = _filtrar(registros, form.cleaned_data)
    return render(
        request,
        "inventario/soporte/lista.html",
        {
            "administracion": True,
            "conteos": conteos,
            "filtros": form,
            "pagina": Paginator(registros, 20).get_page(request.GET.get("page")),
        },
    )


def _detalle(request, pk, *, admin):
    queryset = _publicadas().select_related("creador")
    if not admin:
        queryset = queryset.filter(creador=request.user)
    incidencia = get_object_or_404(queryset, pk=pk)
    error = None
    form = None
    aplica = request.method == "POST"
    gestionar = admin and _permiso(request.user, GESTIONAR)
    autorizada = admin or _permiso(request.user, RESPONDER)
    puede_reabrir = (
        incidencia.estado == Estado.RESUELTO and not incidencia.reapertura_pendiente
    )
    if aplica and not autorizada:
        raise PermissionDenied
    if (
        aplica
        and admin
        and not gestionar
        and any(
            request.POST.get(campo)
            for campo in ("estado", "prioridad", "rechazar_reapertura")
        )
    ):
        raise PermissionDenied
    if aplica or (
        autorizada
        and incidencia.estado != Estado.CERRADO
        and (admin or incidencia.estado != Estado.RESUELTO or puede_reabrir)
    ):
        kwargs = {
            "data": request.POST if aplica else None,
            "initial": {"operacion": uuid4()},
        }
        if admin:
            form = AccionAdminForm(**kwargs, incidencia=incidencia, gestionar=gestionar)
        else:
            form = AccionVendedorForm(**kwargs, reabrir=puede_reabrir)
        if aplica:
            try:
                # A completed operation must remain replayable after its own state change.
                operacion = request.POST.get("operacion", "")
                try:
                    clave = UUID(operacion)
                except ValueError:
                    clave = None
                if (
                    clave
                    and incidencia.accionsoporte_set.filter(
                        autor=request.user, clave=clave
                    ).exists()
                ):
                    return redirect(request.path)
                if form.is_valid():
                    datos = form.cleaned_data
                    if not admin:
                        datos["reabrir"] = request.POST.get("accion") == "reabrir"
                    actuar(pk, request.user, datos, administracion=admin)
                    return redirect(request.path)
            except ErrorSoporte as exc:
                error = exc
            except DatabaseError:
                logger.warning(
                    "Soporte no pudo guardar una acción en la base de datos."
                )
                error = ErrorSoporte(ERROR_GUARDADO, status=503)
    adjuntos = ()
    if _permiso(request.user, ADJUNTOS):
        adjuntos = incidencia.adjuntos.filter(
            confirmado=True, descartado=False
        ).order_by("orden")
    return render(
        request,
        "inventario/soporte/detalle.html",
        {
            "administracion": admin,
            "incidencia": incidencia,
            "form": form,
            "historial": incidencia.historial.select_related("autor"),
            "adjuntos": adjuntos,
            "puede_reabrir": puede_reabrir,
            "error": error,
        },
        status=error.status if error else (422 if aplica else 200),
    )


@permiso_requerido(f"inventario.{PROPIAS}")
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("texto")
def detalle(request, pk):
    return _detalle(request, pk, admin=False)


@permiso_requerido(f"inventario.{ADMINISTRAR}", administrativo=True)
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("texto")
def detalle_admin(request, pk):
    return _detalle(request, pk, admin=True)


@permiso_requerido(f"inventario.{ADJUNTOS}")
@require_safe
def fotografia(request, pk, foto):
    queryset = AdjuntoSoporte.objects.filter(
        incidencia_id=pk,
        incidencia__publicada__isnull=False,
        confirmado=True,
        descartado=False,
    )
    if not (_permiso(request.user, ADMINISTRAR) and es_administrador(request.user)):
        if not _permiso(request.user, PROPIAS):
            raise PermissionDenied
        queryset = queryset.filter(incidencia__creador=request.user)
    adjunto = get_object_or_404(queryset, pk=foto)
    try:
        contenido = b""
        if request.method == "GET":
            with cupo_almacenamiento(adjunto.proveedor):
                contenido = leer_adjunto(adjunto)
    except AlmacenamientoSoporteError:
        return HttpResponse(
            "La fotografía no está disponible en este momento.", status=503
        )
    return HttpResponse(
        contenido,
        content_type=adjunto.mime,
        headers={
            "Content-Length": str(adjunto.bytes),
            "Content-Disposition": f'inline; filename="{adjunto.objeto}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
