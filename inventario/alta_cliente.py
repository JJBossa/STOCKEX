import hashlib
import json
from uuid import NAMESPACE_URL, uuid4, uuid5

from django import forms
from django.contrib import messages
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, OperationalError
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .access import permiso_requerido
from .bloqueo_caja import sqlite_ocupado
from .busqueda_clientes import cliente_json
from .caja import ErrorCaja, identificador, transaccion_caja
from .fiados import REGISTRAR_FIADO
from .identidad_clientes import normalizar_nombre
from .models import Cliente
from .peticion_financiera import ErrorJSON, comprobar_cuenta, leer_json
from .registro_ventas import PERMISO_REGISTRAR_VENTA
from .rut_clientes import normalizar_rut
from .views_caja import endpoint_caja

PERMISO_ALTA_POS = "inventario.crear_cliente_pos"
SALT_ALTA_WEB = "inventario.alta_cliente.web.v1"


class AltaCliente(forms.Form):
    nombre = forms.CharField(max_length=200, label="Nombre")
    rut = forms.CharField(max_length=20, required=False, label="RUT")
    telefono = forms.CharField(max_length=50, required=False, label="Teléfono")
    email = forms.EmailField(required=False, label="Correo")
    limite_credito = forms.DecimalField(
        max_digits=12,
        decimal_places=0,
        min_value=0,
        required=False,
        label="Límite de crédito (CLP)",
    )
    notas = forms.CharField(max_length=500, required=False, label="Observaciones")
    tipo_cliente = forms.ChoiceField(
        choices=Cliente.TIPO_CLIENTE_CHOICES, required=False
    )
    direccion = forms.CharField(required=False)
    contacto = forms.CharField(max_length=200, required=False)


class AltaClientePOS(forms.Form):
    nombre = AltaCliente.base_fields["nombre"]
    rut = AltaCliente.base_fields["rut"]
    telefono = AltaCliente.base_fields["telefono"]
    email = AltaCliente.base_fields["email"]
    direccion = forms.CharField(required=False, max_length=500)
    notas = AltaCliente.base_fields["notas"]

    def clean_nombre(self):
        nombre = " ".join(self.cleaned_data["nombre"].split())
        if not any(letra.isalnum() for letra in nombre):
            raise forms.ValidationError("Ingresa un nombre o apodo identificable.")
        return nombre

    def clean_rut(self):
        rut = self.cleaned_data["rut"]
        if not rut:
            return rut
        normalizado = normalizar_rut(rut)
        if not normalizado:
            raise forms.ValidationError("Revisa el dígito verificador del RUT.")
        return normalizado


def datos_cliente(formulario):
    if not formulario.is_valid():
        campo, errores = next(iter(formulario.errors.items()))
        raise ErrorCaja("cliente_invalido", errores[0], campo=campo)
    return {campo: valor or None for campo, valor in formulario.cleaned_data.items()}


def identidad_alta(usuario, clave, datos):
    clave = identificador(clave, "Idempotency-Key")
    try:
        cuerpo = json.dumps(datos, sort_keys=True, ensure_ascii=False).encode()
    except UnicodeEncodeError as error:
        raise ErrorCaja(
            "cliente_invalido", "Revisa los caracteres ingresados."
        ) from error
    identificador_alta = uuid5(
        NAMESPACE_URL, f"stockex:alta-cliente:{usuario.pk}:{clave}"
    )
    return identificador_alta, hashlib.sha256(cuerpo).hexdigest()


def verificar_huella(cliente, huella):
    if cliente.huella_alta != huella:
        raise ErrorCaja(
            "clave_en_conflicto",
            "Esta clave de alta ya se usó con otros datos.",
            estado=409,
        )


def clave_alta_web(usuario, sello):
    try:
        cuenta, clave = signing.loads(sello, salt=SALT_ALTA_WEB)
        if cuenta == usuario.pk:
            return clave
    except signing.BadSignature:
        pass
    raise ErrorCaja(
        "alta_no_vigente",
        "Abre un formulario nuevo con tu cuenta antes de crear el cliente.",
        estado=409,
    )


def guardar_cliente(usuario, parametros, clave):
    datos = datos_cliente(AltaCliente(parametros))
    datos["tipo_cliente"] = datos["tipo_cliente"] or "natural"
    datos["limite_credito"] = int(datos["limite_credito"] or 0)
    cliente = Cliente(**datos)
    identificador_alta, huella = identidad_alta(usuario, clave, datos)
    anterior = Cliente.objects.filter(clave_alta=identificador_alta).first()
    if anterior is not None:
        verificar_huella(anterior, huella)
        return anterior, False
    cliente.clave_alta = identificador_alta
    cliente.huella_alta = huella
    try:
        cliente.validar_rut()
    except ValidationError as error:
        raise ErrorCaja("cliente_invalido", error.messages[0], campo="rut") from error
    cliente.save()
    return cliente, True


def respuesta_alta(cliente, creada):
    seleccion = cliente.principal
    return JsonResponse(
        {
            **cliente_json(cliente),
            "activo": cliente.activo,
            "repetida": not creada,
            **(
                {"cliente_principal": cliente_json(seleccion)}
                if seleccion and seleccion.activo
                else {}
            ),
        },
        status=201 if creada else 200,
    )


def verificar_coincidencias_pos(datos, coincidencias_revisadas):
    rut = datos["rut"]
    if rut:
        ficha = (
            Cliente.objects.filter(rut_busqueda=rut).select_related("principal").first()
        )
        if ficha:
            titular = ficha.principal or ficha
            raise ErrorCaja(
                "rut_en_conflicto",
                "El RUT ya está registrado. Selecciona la ficha existente si está activa.",
                estado=409,
                clientes=[cliente_json(titular)] if titular.activo else [],
            )

    coincidencias = list(
        Cliente.objects.filter(nombre_busqueda=normalizar_nombre(datos["nombre"]))
        .select_related("principal")
        .order_by("pk")[:21]
    )
    titulares = {}
    for ficha in coincidencias:
        titular = ficha.principal or ficha
        titulares[titular.pk] = titular
    # Ante una ficha restringida, una persona distinta requiere un RUT en ambas fichas.
    if len(coincidencias) > 20 or any(
        (not cliente.activo or cliente.limite_credito != 0)
        and not (rut and normalizar_rut(cliente.rut))
        for cliente in titulares.values()
    ):
        raise ErrorCaja(
            "identidad_no_confirmada",
            "Hay una ficha con ese nombre que requiere revisión. Usa la ficha existente "
            "si corresponde o solicita verificar la identidad.",
            estado=409,
            clientes=[
                cliente_json(cliente)
                for cliente in list(titulares.values())[:20]
                if cliente.activo
            ],
        )
    ids = [cliente.pk for cliente in coincidencias]
    if ids != coincidencias_revisadas:
        raise ErrorCaja(
            "clientes_coincidentes",
            "Revisa las coincidencias antes de registrar a otra persona.",
            estado=409,
            coincidencias=ids,
            clientes=[
                cliente_json(cliente)
                for cliente in titulares.values()
                if cliente.activo
            ],
        )


@endpoint_caja(PERMISO_ALTA_POS, escritura=True)
def crear_cliente_pos(request, clave, datos):
    if request.headers.get("X-Stockex-Account") is None or not request.user.has_perms(
        (PERMISO_REGISTRAR_VENTA, REGISTRAR_FIADO)
    ):
        raise PermissionDenied
    if not isinstance(datos, dict):
        raise ErrorCaja("campos_invalidos", "Revisa los campos del cliente.")
    campos = {
        campo: valor for campo, valor in datos.items() if campo != "coincidencias"
    }
    coincidencias = datos.get("coincidencias", [])
    if (
        not isinstance(coincidencias, list)
        or len(coincidencias) > 20
        or any(type(pk) is not int or pk <= 0 for pk in coincidencias)
        or any(
            campo not in AltaClientePOS.base_fields or not isinstance(valor, str)
            for campo, valor in campos.items()
        )
    ):
        raise ErrorCaja("campos_invalidos", "Revisa los campos del cliente.")
    identificador_alta, huella = identidad_alta(request.user, clave, datos)
    try:
        with transaccion_caja():
            cliente = (
                Cliente.objects.filter(clave_alta=identificador_alta)
                .select_related("principal")
                .first()
            )
            if cliente:
                verificar_huella(cliente, huella)
                return respuesta_alta(cliente, False)
            limpio = datos_cliente(AltaClientePOS(campos))
            verificar_coincidencias_pos(limpio, coincidencias)
            cliente = Cliente.objects.create(
                **limpio, clave_alta=identificador_alta, huella_alta=huella
            )
    except IntegrityError as error:
        raise ErrorCaja(
            "rut_en_conflicto", "Revisa que el RUT no esté registrado.", estado=409
        ) from error
    return respuesta_alta(cliente, True)


@never_cache
@permiso_requerido("inventario.add_cliente", administrativo=True)
@require_http_methods(["GET", "POST"])
def crear_cliente(request):
    clave = (
        request.POST.get("clave_alta")
        if request.content_type != "application/json"
        else None
    )
    error_campo = {}
    if request.method == "POST":
        api = request.content_type == "application/json"
        try:
            if api:
                comprobar_cuenta(request)
                datos = leer_json(request)
                clave = request.headers.get("Idempotency-Key")
                if not clave:
                    raise ErrorCaja("clave_invalida", "Envía la clave de alta.")
                if not isinstance(datos, dict) or any(
                    campo not in AltaCliente.base_fields or not isinstance(valor, str)
                    for campo, valor in datos.items()
                ):
                    raise ErrorCaja(
                        "campos_invalidos", "Revisa los campos del cliente."
                    )
            else:
                datos = request.POST
                if not clave:
                    # Conserva la retroalimentación del formulario para envíos incompletos.
                    datos_cliente(AltaCliente(datos))
                clave_validada = clave_alta_web(request.user, clave or "")
            with transaccion_caja():
                cliente, creada = guardar_cliente(
                    request.user, datos, clave if api else clave_validada
                )
            if api:
                return respuesta_alta(cliente, creada)
            messages.success(
                request,
                "Cliente registrado." if creada else "El cliente ya estaba registrado.",
            )
            return redirect("detalle_cliente", cliente_id=cliente.pk)
        except ErrorJSON as error:
            return JsonResponse({"error": error.codigo}, status=error.estado)
        except IntegrityError:
            error = ErrorCaja(
                "rut_en_conflicto",
                "Revisa que el RUT no esté registrado.",
                estado=409,
                campo="rut",
            )
        except OperationalError as error_db:
            if not sqlite_ocupado(error_db):
                raise
            error = ErrorCaja(
                "base_ocupada",
                "La base está ocupada. Reintenta la misma solicitud.",
                estado=503,
            )
        except ErrorCaja as error_caja:
            error = error_caja
        if api:
            return JsonResponse(error.datos, status=error.estado)
        if campo := error.datos.get("campo"):
            error_campo[campo] = error.datos["mensaje"]
        else:
            messages.error(request, error.datos["mensaje"])
        if error.datos["error"] == "alta_no_vigente":
            return redirect("crear_cliente")
    return render(
        request,
        "inventario/crear_cliente.html",
        {
            "datos": request.POST,
            "clave_alta": clave
            or signing.dumps([request.user.pk, str(uuid4())], salt=SALT_ALTA_WEB),
            "error_campo": error_campo,
        },
    )
