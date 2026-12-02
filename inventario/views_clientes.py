"""Gestión administrativa y selección de clientes."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from . import fiados
from .access import permiso_requerido, ventas_visibles
from .busqueda_clientes import clientes_encontrados, clientes_pos, tipo_coincidencia
from .caja import ErrorCaja, transaccion_caja
from .consolidacion_clientes import resumir_fichas
from .models import Cliente, CuentaPorCobrar, PagoCliente
from .views_panel_fiados import pagina_cursor


@never_cache
@permiso_requerido("inventario.view_cliente", administrativo=True)
@require_GET
def listar_clientes(request):
    clientes = Cliente.objects.select_related("principal")
    query = request.GET.get("q", "").strip()[:100]
    tipo_cliente = request.GET.get("tipo", "")
    if tipo_cliente:
        clientes = clientes.filter(tipo_cliente=tipo_cliente)
    activo = request.GET.get("activo", "")
    if activo in {"0", "1"}:
        clientes = clientes.filter(activo=activo == "1")
    orden = request.GET.get("orden", "nombre")
    ordenes = {
        "total_compras": ["-resumen_compras"],
        "saldo_pendiente": ["resumen_inconsistente", "-resumen_saldo"],
    }
    clientes = resumir_fichas(clientes)
    prioridad = []
    if query:
        clientes = clientes_encontrados(clientes, query, email=True)
        prioridad = ["prioridad"]
    clientes = clientes.order_by(*prioridad, *ordenes.get(orden, []), "nombre", "pk")
    pagina = Paginator(clientes, 20).get_page(request.GET.get("page"))
    if query:
        for cliente in pagina:
            cliente.coincidencia = tipo_coincidencia(cliente.prioridad)
    parametros = request.GET.copy()
    parametros.pop("page", None)
    return render(
        request,
        "inventario/listar_clientes.html",
        {
            "clientes": pagina,
            "query": query,
            "tipo_cliente": tipo_cliente,
            "activo": activo,
            "orden": orden,
            "es_admin": True,
            "sin_pagina": parametros.urlencode(),
        },
    )


@never_cache
@permiso_requerido("inventario.view_cliente", administrativo=True)
@require_GET
def detalle_cliente(request, cliente_id):
    clientes = resumir_fichas(
        Cliente.objects.select_related("principal", "consolidacion__usuario")
    )
    cliente = get_object_or_404(clientes, pk=cliente_id)
    mostrar_historial = request.user.has_perm(fiados.CONSULTAR_CUENTAS)
    ventas, mas_ventas = pagina_cursor(
        request,
        ventas_visibles(request.user)
        .filter(cliente.titularidad_financiera())
        .select_related("cliente"),
        "ventas_antes_de",
    )
    cuentas, mas_cuentas = pagina_cursor(
        request,
        fiados.cuentas_auditadas(
            CuentaPorCobrar.objects.filter(cliente.titularidad_financiera())
        ).select_related("cliente"),
        "cuentas_antes_de",
    )
    abonos, mas_abonos = pagina_cursor(
        request,
        PagoCliente.objects.filter(
            cliente.titularidad_financiera("cuenta_por_cobrar__cliente")
        ).select_related("usuario", "cuenta_por_cobrar__cliente"),
        "abonos_antes_de",
    )
    vinculadas, mas_vinculadas = pagina_cursor(
        request,
        cliente.fichas_vinculadas.all(),
        "vinculadas_antes_de",
    )
    return render(
        request,
        "inventario/detalle_cliente.html",
        {
            "cliente": cliente,
            "ventas": ventas,
            "mas_ventas": mas_ventas,
            "cuentas_por_cobrar": cuentas,
            "mas_cuentas": mas_cuentas,
            "abonos": abonos,
            "mas_abonos": mas_abonos,
            "vinculadas": vinculadas,
            "mas_vinculadas": mas_vinculadas,
            "mostrar_historial": mostrar_historial,
        },
    )


@permiso_requerido("inventario.change_cliente", administrativo=True)
@require_http_methods(["GET", "POST"])
def editar_cliente(request, cliente_id):
    errores = {}
    if request.method == "POST":
        try:
            with transaccion_caja():
                cliente = get_object_or_404(Cliente, pk=cliente_id)
                if cliente.principal_id:
                    raise ErrorCaja(
                        "cliente_vinculado",
                        "La ficha vinculada es de solo lectura.",
                        estado=409,
                    )
                try:
                    limite = Cliente._meta.get_field("limite_credito").clean(
                        request.POST.get("limite_credito") or "0", cliente
                    )
                    fiados.validar_limite_credito(cliente, limite)
                except ValidationError as error:
                    raise ValidationError({"limite_credito": error}) from error
                except ErrorCaja as error:
                    if error.datos["error"] != "limite_inferior_al_saldo":
                        raise
                    raise ValidationError(
                        {"limite_credito": error.datos["mensaje"]}
                    ) from error
                cliente.limite_credito = limite
                cliente.nombre = request.POST.get("nombre", "").strip()
                if not cliente.nombre:
                    raise ValidationError({"nombre": "Ingresa el nombre del cliente."})
                cliente.tipo_cliente = request.POST.get("tipo_cliente", "natural")
                for campo in (
                    "rut",
                    "email",
                    "telefono",
                    "direccion",
                    "contacto",
                    "notas",
                ):
                    setattr(cliente, campo, request.POST.get(campo, "").strip() or None)
                cliente.activo = request.POST.get("activo") == "on"
                cliente.full_clean(
                    exclude=(
                        "principal",
                        "nombre_busqueda",
                        "bloque_nombre",
                        "rut_busqueda",
                        "telefono_busqueda",
                    )
                )
                cliente.save()
            messages.success(
                request, f'Cliente "{cliente.nombre}" actualizado exitosamente.'
            )
            return redirect("detalle_cliente", cliente_id=cliente_id)
        except ValidationError as error:
            errores = getattr(error, "message_dict", {})
            pendientes = errores.get("__all__") if errores else error.messages
            if pendientes:
                messages.error(request, " ".join(pendientes))
        except ErrorCaja as error:
            messages.error(request, error.datos["mensaje"])
            if error.estado == 503:
                return HttpResponse(
                    error.datos["mensaje"], status=503, headers={"Retry-After": "1"}
                )
        except IntegrityError:
            errores = {
                "rut": ["Revisa que el RUT no esté registrado para otro cliente."]
            }

    cliente = get_object_or_404(Cliente, pk=cliente_id)
    if cliente.principal_id:
        return HttpResponse("La ficha vinculada es de solo lectura.", status=409)
    limite_original = cliente.limite_credito
    activo_original = cliente.activo
    if request.method == "POST":
        for campo in (
            "nombre",
            "rut",
            "tipo_cliente",
            "limite_credito",
            "email",
            "telefono",
            "direccion",
            "contacto",
            "notas",
        ):
            setattr(cliente, campo, request.POST.get(campo, ""))
        cliente.activo = request.POST.get("activo") == "on"
    return render(
        request,
        "inventario/editar_cliente.html",
        {
            "cliente": cliente,
            "limite_original": limite_original,
            "activo_original": activo_original,
            "errores": errores,
            "es_admin": True,
        },
    )


@permiso_requerido("inventario.delete_cliente", administrativo=True)
@require_http_methods(["GET", "POST"])
def eliminar_cliente(request, cliente_id):
    """Eliminar un cliente (solo si no tiene ventas)"""
    cliente = get_object_or_404(Cliente, id=cliente_id)

    if request.method == "POST":
        try:
            with transaccion_caja():
                cliente = get_object_or_404(Cliente, pk=cliente_id)
                cliente.delete()
        except ProtectedError:
            messages.error(
                request, "No se puede eliminar un cliente con historial financiero."
            )
            return redirect("detalle_cliente", cliente_id=cliente_id)
        except ErrorCaja as error:
            return HttpResponse(
                error.datos["mensaje"],
                status=error.estado,
                headers={"Retry-After": "1"},
            )
        messages.success(request, f'Cliente "{cliente.nombre}" eliminado exitosamente.')
        return redirect("listar_clientes")

    return render(
        request,
        "inventario/eliminar_cliente.html",
        {
            "cliente": cliente,
            "es_admin": True,
        },
    )


@never_cache
@permiso_requerido("inventario.view_cliente")
@require_GET
def buscar_cliente_api(request):
    consulta = request.GET.get("q", "").strip()[:100]
    return JsonResponse({"clientes": clientes_pos(consulta, clasificar=True)[:10]})
