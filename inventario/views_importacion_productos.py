from datetime import timedelta
from uuid import UUID

from django.core import signing
from django.core.exceptions import PermissionDenied, RequestDataTooBig
from django.core.files.uploadhandler import FileUploadHandler
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_http_methods

from .access import permiso_requerido
from .importacion_productos import (
    ConflictoImportacion,
    ImportacionOcupada,
    confirmar_importacion,
    planificar,
)
from .lectura_productos_excel import MAX_ARCHIVO, ExcelInvalido, leer_excel
from .models import ImportacionProductos

PLANTILLA = "inventario/importar_productos_excel.html"
SALT = "inventario.importar_productos_excel.v2"
VIGENCIA = timedelta(minutes=15)
COMPROBANTE = "importacion_productos_comprobante"


class LimiteExcel(FileUploadHandler):
    """Acota la carga antes de que los manejadores de Django guarden partes."""

    recibidos = 0

    def handle_raw_input(
        self, input_data, META, content_length, boundary, encoding=None
    ):
        if content_length > MAX_ARCHIVO + 64 * 1024:
            raise RequestDataTooBig("Carga Excel demasiado grande.")

    def receive_data_chunk(self, raw_data, start):
        self.recibidos += len(raw_data)
        if self.recibidos > MAX_ARCHIVO:
            raise RequestDataTooBig("Carga Excel demasiado grande.")
        return raw_data

    def file_complete(self, file_size):
        return None


@csrf_exempt
@permiso_requerido("inventario.add_producto", administrativo=True)
@require_http_methods(["GET", "POST"])
@never_cache
def importar_productos_excel(request):
    if not request.user.has_perms(
        ("inventario.change_producto", "inventario.add_categoria")
    ):
        raise PermissionDenied
    # La protección interior lee el POST tras instalar el límite para esta ruta.
    if request.method == "POST":
        request.upload_handlers.insert(0, LimiteExcel(request))
    try:
        return procesar_formulario(request)
    except RequestDataTooBig:
        mensaje = "El archivo es demasiado grande. Selecciona un Excel de hasta 5 MB."
        if request.headers.get("Accept") == "application/json":
            return JsonResponse({"error": mensaje}, status=400)
        return render(request, PLANTILLA, {"error": mensaje}, status=400)


@csrf_protect
def procesar_formulario(request):
    if request.method == "GET":
        return consultar_comprobante(request)
    archivo = request.FILES.get("archivo")
    token = request.POST.get("vista_previa")
    confirmar_importacion = request.POST.get("accion") == "confirmar"
    try:
        if not archivo or len(request.FILES.getlist("archivo")) != 1:
            raise ExcelInvalido("Selecciona un único archivo Excel.")
        catalogo = leer_excel(archivo, archivo.name)
        if confirmar_importacion:
            return confirmar(request, catalogo, token)
        plan = planificar(catalogo)
        contexto = {
            "resumen": plan.resumen,
            "filas_invalidas": len({error.fila for error in plan.resumen.errores}),
        }
        if not plan.resumen.errores:
            operacion = ImportacionProductos.objects.create(
                responsable=request.user, vence_en=timezone.now() + VIGENCIA
            )
            contexto["vista_previa"] = signing.dumps(
                [request.user.pk, str(operacion.pk), catalogo.huella, plan.version],
                salt=SALT,
            )
            contexto["url_comprobante"] = url_comprobante(operacion.pk)
        return render(request, PLANTILLA, contexto)
    except ExcelInvalido as error:
        if (
            confirmar_importacion
            and request.headers.get("Accept") == "application/json"
        ):
            return JsonResponse({"error": str(error)}, status=400)
        contexto = {"error": str(error)}
        if token and confirmar_importacion:
            try:
                operacion_id, _, _ = leer_token(request, token)
            except ConflictoImportacion:
                pass
            else:
                contexto.update(
                    vista_previa=token, url_comprobante=url_comprobante(operacion_id)
                )
        return render(request, PLANTILLA, contexto, status=400)
    except ImportacionOcupada as error:
        if request.headers.get("Accept") == "application/json":
            return JsonResponse({"error": str(error)}, status=503)
        operacion_id, _, _ = leer_token(request, token)
        return HttpResponseRedirect(url_comprobante(operacion_id), status=303)
    except ConflictoImportacion as error:
        if (
            confirmar_importacion
            and request.headers.get("Accept") == "application/json"
        ):
            return JsonResponse({"error": str(error)}, status=409)
        return render(request, PLANTILLA, {"error": str(error)}, status=409)


def url_comprobante(clave):
    return f"{reverse('importar_productos_excel')}?comprobante={clave}"


def motivo_rechazo(operacion):
    if operacion.rechazo:
        return operacion.rechazo
    if operacion.resumen is None and operacion.vence_en <= timezone.now():
        return "La vista previa venció. Genera una nueva antes de importar."
    return ""


def consultar_comprobante(request):
    clave = request.GET.get("comprobante")
    propias = ImportacionProductos.objects.filter(responsable=request.user)
    if not clave:
        recientes = propias.order_by("-creada_en")[:20]
        return render(
            request,
            PLANTILLA,
            {"recientes": [(op, motivo_rechazo(op)) for op in recientes]},
        )

    # Los comprobantes abiertos antes de la actualización aún se pueden leer.
    ultimo = request.session.get(COMPROBANTE, {})
    if clave == ultimo.get("clave"):
        return render(
            request, PLANTILLA, {"resumen": ultimo["resumen"], "importado": True}
        )
    try:
        operacion = propias.filter(pk=UUID(clave)).first()
    except ValueError:
        operacion = None
    if operacion is None:
        return render(
            request, PLANTILLA, {"comprobante_no_disponible": True}, status=404
        )
    rechazo = motivo_rechazo(operacion)
    return render(
        request,
        PLANTILLA,
        {
            "operacion": operacion,
            "resumen": operacion.resumen,
            "importado": operacion.resumen is not None,
            "rechazo": rechazo,
            "pendiente": operacion.resumen is None and not rechazo,
        },
    )


def leer_token(request, token):
    try:
        usuario, operacion_id, huella, version = signing.loads(token or "", salt=SALT)
    except signing.BadSignature as error:
        raise ConflictoImportacion(
            "La vista previa no es válida. Genera una nueva."
        ) from error
    if usuario != request.user.pk:
        raise PermissionDenied
    return operacion_id, huella, version


def confirmar(request, catalogo, token):
    operacion_id, huella, version = leer_token(request, token)
    if huella != catalogo.huella:
        raise ConflictoImportacion(
            "El archivo difiere de la vista previa. Genera una nueva."
        )
    try:
        operacion = confirmar_importacion(
            catalogo, version=version, usuario=request.user, operacion_id=operacion_id
        )
    except ImportacionProductos.DoesNotExist as error:
        raise ConflictoImportacion(
            "La vista previa ya no está disponible. Genera una nueva."
        ) from error
    url = url_comprobante(operacion.pk)
    rechazo = motivo_rechazo(operacion)
    acepta_json = request.headers.get("Accept") == "application/json"
    if rechazo:
        if acepta_json:
            return JsonResponse({"error": rechazo, "comprobante": url}, status=409)
        return render(
            request,
            PLANTILLA,
            {"operacion": operacion, "rechazo": rechazo, "error": rechazo},
            status=409,
        )
    if acepta_json:
        return JsonResponse({"comprobante": url})
    return HttpResponseRedirect(url, status=303)
