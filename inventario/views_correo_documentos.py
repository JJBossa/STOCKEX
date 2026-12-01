from uuid import uuid4

from django import forms
from django.conf import settings
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import OperationalError
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from . import correo_cierre as cola
from . import correo_documentos as correo
from .access import permiso_requerido
from .bloqueo_caja import sqlite_ocupado
from .peticion_financiera import uuid_v4

SALT = "stockex.solicitud-correo-documento.v1"


class FormularioEnvio(forms.Form):
    destinatario = forms.EmailField(
        label="Correo electrónico del destinatario",
        max_length=254,
        error_messages={"invalid": "Ingresa una dirección de correo válida."},
        widget=forms.EmailInput(
            attrs={"class": "form-control", "autocomplete": "email"}
        ),
    )
    solicitud = forms.CharField(max_length=512, widget=forms.HiddenInput)
    nuevo = forms.BooleanField(
        label="Confirmo que quiero otro envío si el destinatario ya tiene uno resuelto.",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def clean_destinatario(self):
        return correo.destinatario_normalizado(self.cleaned_data["destinatario"])


def obtener_documento(usuario, tipo, pk):
    permisos = {
        correo.Tipo.COTIZACION: "inventario.view_cotizacion",
        correo.Tipo.VENTA: "inventario.view_venta",
    }
    if tipo not in permisos:
        raise Http404
    if not usuario.has_perm(permisos[tipo]):
        raise PermissionDenied
    return get_object_or_404(correo.documentos_visibles(usuario, tipo), pk=pk)


def ruta_correo(tipo, pk):
    return reverse("correo_documento", args=[tipo, pk])


def solicitud_vigente(sello, alcance):
    try:
        datos = signing.loads(sello, salt=SALT, max_age=86400)
        if datos["alcance"] == alcance:
            return uuid_v4(datos["clave"])
    except (signing.BadSignature, ValueError, KeyError, TypeError):
        pass
    raise ValidationError("Abre de nuevo el documento para solicitar un envío.")


def salida_documento(tipo, documento):
    detalle = "detalle_venta" if tipo == correo.Tipo.VENTA else "detalle_cotizacion"
    return reverse(detalle, args=[documento.pk])


def historial_visible(tipo, documento, usuario, habilitado, pagina):
    ahora = timezone.now()
    puede_recuperar = usuario.has_perm(correo.RECUPERAR)
    consultas = correo.historia(tipo, documento).order_by("-creado_en", "-pk")
    envios = Paginator(consultas, 20).get_page(pagina)
    for envio in envios:
        cola.estado_visible(envio, ahora)
        envio.reintentar = (
            puede_recuperar
            and habilitado
            and envio.estado == correo.Estado.DEFINITIVO
            and not envio.envio_autorizado
            and not envio.recuperacion
            and envio.error in {"cuota", "previo", "sin_envio", "reserva_vencida"}
        )
        envio.conciliar = puede_recuperar and envio.estado == correo.Estado.INCIERTO
    return envios


@never_cache
@permiso_requerido(correo.CONSULTAR)
@require_http_methods(["GET", "HEAD", "POST"])
def documento(request, tipo, documento_id):
    guardado = obtener_documento(request.user, tipo, documento_id)
    activa = settings.CORREO_CIERRE.documentos_habilitados and not getattr(
        guardado, "cancelada", False
    )
    alcance = [
        request.user.pk,
        tipo,
        documento_id,
        correo.numero_documento(tipo, guardado),
    ]
    puede_solicitar = request.user.has_perm(correo.SOLICITAR)
    formulario = None
    estado = 200
    if request.method == "POST":
        if not puede_solicitar:
            raise PermissionDenied
        if (
            request.content_type != "application/x-www-form-urlencoded"
            or request.POST.keys()
            - {"solicitud", "destinatario", "nuevo", "csrfmiddlewaretoken"}
            or any(len(request.POST.getlist(campo)) != 1 for campo in request.POST)
        ):
            return HttpResponse("Formulario de envío inválido.", status=400)
        formulario = FormularioEnvio(request.POST)
        if formulario.is_valid():
            datos = formulario.cleaned_data
            try:
                clave = solicitud_vigente(datos["solicitud"], alcance)
                envio = correo.encolar(
                    request.user,
                    tipo,
                    guardado,
                    clave,
                    datos["destinatario"],
                    datos["nuevo"],
                    timezone.now(),
                )
                return HttpResponse(
                    status=303,
                    headers={
                        "Location": f"{ruta_correo(tipo, documento_id)}#envio-{envio.pk}"
                    },
                )
            except ValidationError as error:
                formulario.add_error(None, error)
                estado = 400
            except correo.ErrorSolicitud as error:
                formulario.add_error(None, str(error))
                estado = error.estado
            except OperationalError as error:
                if not sqlite_ocupado(error):
                    raise
                formulario.add_error(
                    None, "La cola está ocupada. Vuelve a usar el mismo formulario."
                )
                estado = 503
        else:
            estado = 400
    elif activa and puede_solicitar:
        formulario = FormularioEnvio(
            initial={
                "destinatario": correo.correo_inicial(request.user, guardado),
                "solicitud": signing.dumps(
                    {"alcance": alcance, "clave": str(uuid4())}, salt=SALT
                ),
            }
        )
    return render(
        request,
        "inventario/correo/formulario.html",
        {
            "tipo": tipo,
            "etiqueta": correo.Tipo(tipo).label,
            "numero": correo.numero_documento(tipo, guardado),
            "archivo": correo.nombre_pdf(tipo, documento_id),
            "total": guardado.total,
            "activa": activa,
            "anulada": getattr(guardado, "cancelada", False),
            "form": formulario,
            "volver": salida_documento(tipo, guardado),
            "envios": historial_visible(
                tipo, guardado, request.user, activa, request.GET.get("pagina")
            ),
            "documento_id": documento_id,
        },
        status=estado,
    )


@never_cache
@permiso_requerido(correo.CONSULTAR)
@permiso_requerido(correo.RECUPERAR)
@require_POST
def recuperar(request, tipo, documento_id, envio_id):
    guardado = obtener_documento(request.user, tipo, documento_id)
    accion = request.POST.get("accion")
    if not (
        request.content_type == "application/x-www-form-urlencoded"
        and all(len(request.POST.getlist(campo)) == 1 for campo in request.POST)
        and (
            (
                accion == "reintentar"
                and request.POST.keys() <= {"accion", "csrfmiddlewaretoken"}
            )
            or (
                accion == "conciliar"
                and request.POST.keys()
                <= {"accion", "evidencia", "csrfmiddlewaretoken"}
                and request.POST.get("evidencia") == "confirmada"
            )
        )
    ):
        return HttpResponse("Comprueba los datos de recuperación.", status=400)
    envios = correo.historia(tipo, guardado)
    get_object_or_404(envios, pk=envio_id)
    if accion == "reintentar" and (
        not settings.CORREO_CIERRE.documentos_habilitados
        or getattr(guardado, "cancelada", False)
    ):
        return HttpResponse("El documento no admite reintentos.", status=409)
    try:
        cola.recuperar_envios(
            envios.filter(pk=envio_id),
            accion,
            request.user,
            timezone.now(),
            Q(
                recuperacion="",
                error__in=("cuota", "previo", "sin_envio", "reserva_vencida"),
            ),
        )
    except cola.ConflictoCorreo:
        return HttpResponse("El estado actual impide recuperar este envío.", status=409)
    except OperationalError as error:
        if not sqlite_ocupado(error):
            raise
        return HttpResponse("La cola está ocupada. Vuelve a intentar.", status=503)
    return HttpResponse(
        status=303,
        headers={"Location": f"{ruta_correo(tipo, documento_id)}#envio-{envio_id}"},
    )
