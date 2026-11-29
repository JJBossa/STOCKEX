"""Consolidación de identidad sin reasignación de operaciones existentes."""

import hashlib
import json

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import connections
from django.db.models import (
    BigIntegerField,
    Count,
    Exists,
    Max,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Cast, Coalesce

from . import fiados
from .caja import ErrorCaja, texto, transaccion_caja
from .models import Cliente, ConsolidacionCliente, CuentaPorCobrar, PagoCliente, Venta
from .utils import es_administrador

PERMISO = "inventario.consolidar_clientes"
SELLO_VISTA_PREVIA = "inventario.consolidacion_cliente"
CAMPOS_COMPARACION = (
    ("nombre", "Nombre o apodo"),
    ("rut", "RUT"),
    ("telefono", "Teléfono"),
    ("email", "Correo"),
    ("direccion", "Dirección"),
    ("contacto", "Contacto"),
    ("notas", "Observaciones"),
    ("tipo_cliente", "Tipo de cliente"),
)


def resumir_fichas(fichas):
    """Anota totales separados por titular, evitando la multiplicación de filas."""
    referencia = OuterRef(OuterRef("pk"))
    titulares = Cliente.ids_del_titular(referencia)
    vinculados = Cliente.objects.filter(principal_id=referencia).order_by().values("pk")
    sqlite = connections[fichas.db].vendor == "sqlite"

    def titular(campo):
        if sqlite:
            # SQLite puede resolver la ficha directa mediante el índice de la FK.
            return Q(**{campo: OuterRef("pk")}) | Q(**{f"{campo}__in": vinculados})
        return Q(**{f"{campo}__in": titulares})

    ventas = Venta.objects.filter(titular("cliente_id")).order_by()
    vigentes = ventas.filter(cancelada=False)
    cuentas = CuentaPorCobrar.objects.filter(titular("cliente_id")).order_by()
    pagos = PagoCliente.objects.filter(
        titular("cuenta_por_cobrar__cliente_id"),
    ).order_by()

    # Una agrupación constante para sumar también las fichas vinculadas.
    def total(registros, agregado):
        return Coalesce(
            Subquery(
                registros.annotate(grupo=Value(1))
                .values("grupo")
                .annotate(valor=agregado)
                .values("valor")
            ),
            0,
            output_field=BigIntegerField(),
        )

    auditadas = fiados.cuentas_auditadas(cuentas)
    return fichas.annotate(
        resumen_ventas=total(vigentes, Count("pk")),
        resumen_anuladas=total(ventas.filter(cancelada=True), Count("pk")),
        resumen_compras=total(vigentes, Sum(Cast("total", BigIntegerField()))),
        resumen_cuentas=total(cuentas, Count("pk")),
        resumen_abonos=total(pagos, Count("pk")),
        resumen_saldo=total(
            cuentas.filter(fiados.PENDIENTES),
            Sum(
                Cast("monto_total", BigIntegerField())
                - Cast("monto_pagado", BigIntegerField())
            ),
        ),
        resumen_inconsistente=Exists(auditadas.filter(inconsistente=True)),
    )


def saldo_y_operaciones(cliente):
    titular = cliente.titularidad_financiera()
    ventas = Venta.objects.filter(titular)
    cuentas = CuentaPorCobrar.objects.filter(titular)
    if (
        ventas.filter(Q(es_credito=True) | Q(metodo_pago="credito"))
        .exclude(Exists(cuentas.filter(venta_id=OuterRef("pk"))))
        .exists()
        or CuentaPorCobrar.objects.filter(venta_id__in=ventas.values("pk"))
        .exclude(titular)
        .exists()
    ):
        raise fiados.error_conciliacion()
    situacion = fiados.saldo_cliente(cliente)
    return {
        **situacion,
        **ventas.aggregate(
            ventas=Count("pk"),
            anuladas=Count("pk", filter=Q(cancelada=True)),
            ultima_venta=Max("pk"),
        ),
        **cuentas.aggregate(cuentas=Count("pk")),
        **PagoCliente.objects.filter(
            cliente.titularidad_financiera("cuenta_por_cobrar__cliente")
        ).aggregate(abonos=Count("pk"), ultimo_abono=Max("pk")),
    }


def revisar(principal, duplicado):
    if principal.pk == duplicado.pk:
        raise ErrorCaja("mismo_cliente", "Elige dos fichas distintas.", estado=409)
    if (
        principal.principal_id
        or duplicado.principal_id
        or duplicado.fichas_vinculadas.exists()
    ):
        raise ErrorCaja(
            "cliente_vinculado",
            "Elige una ficha principal y un duplicado que no tenga vínculos previos.",
            estado=409,
        )
    if principal.activo and not duplicado.activo:
        raise ErrorCaja(
            "cliente_inactivo",
            "Una ficha inactiva debe conservarse como principal para mantener su restricción.",
            estado=409,
        )
    if duplicado.rut_busqueda and (
        (principal.rut_busqueda and principal.rut_busqueda != duplicado.rut_busqueda)
        or principal.fichas_vinculadas.exclude(
            rut_busqueda__in=("", duplicado.rut_busqueda)
        ).exists()
    ):
        raise ErrorCaja(
            "rut_distinto",
            "Las fichas tienen RUT válidos distintos. Corrige los datos antes de consolidar.",
            estado=409,
        )
    if min(principal.limite_credito, duplicado.limite_credito) < 0:
        raise fiados.error_conciliacion()
    saldos = [saldo_y_operaciones(cliente) for cliente in (principal, duplicado)]
    saldo = sum(resumen["saldo"] for resumen in saldos)
    limites = [int(cliente.limite_credito) for cliente in (principal, duplicado)]
    limite = min((valor for valor in limites if valor), default=0)
    if limite and saldo > limite:
        raise ErrorCaja(
            "limite_inferior_al_saldo",
            "El saldo conjunto supera el límite de crédito más restrictivo. Revisa las cuentas antes de consolidar.",
            estado=409,
        )
    return {
        "principal": saldos[0],
        "duplicado": saldos[1],
        "saldo": saldo,
        "duplicado_activo": duplicado.activo,
        "limites": limites,
        "limite": limite,
        "limites_distintos": limites[0] != limites[1],
    }


def huella_revision(principal, duplicado, resumen, usuario):
    fichas = [
        [
            cliente.pk,
            cliente.activo,
            *[getattr(cliente, campo) for campo, _ in CAMPOS_COMPARACION],
        ]
        for cliente in (principal, duplicado)
    ]
    contenido = json.dumps(
        [usuario.pk, fichas, resumen], sort_keys=True, ensure_ascii=False
    )
    return hashlib.sha256(contenido.encode()).hexdigest()


def sellar_revision(principal, duplicado, resumen, usuario):
    return signing.dumps(
        huella_revision(principal, duplicado, resumen, usuario), salt=SELLO_VISTA_PREVIA
    )


def consolidar(usuario, principal_id, duplicado_id, *, sello, motivo, limite):
    fiados.comprobar_permiso(usuario, PERMISO)
    if not es_administrador(usuario):
        raise PermissionDenied
    motivo = texto(motivo, "motivo", 1, 500)
    with transaccion_caja():
        fichas = Cliente.objects.in_bulk([principal_id, duplicado_id])
        principal, duplicado = fichas.get(principal_id), fichas.get(duplicado_id)
        if principal is None or duplicado is None:
            raise ErrorCaja(
                "cliente_no_encontrado", "No se encontró una de las fichas.", estado=404
            )
        anterior = ConsolidacionCliente.objects.filter(duplicado=duplicado).first()
        try:
            huella = signing.loads(sello, salt=SELLO_VISTA_PREVIA)
        except signing.BadSignature as error:
            raise ErrorCaja(
                "revision_invalida", "Vuelve a revisar ambas fichas.", estado=409
            ) from error
        if anterior and (
            anterior.principal_id,
            anterior.usuario_id,
            anterior.motivo,
            anterior.resultado.get("huella"),
            str(anterior.resultado["limite"]),
        ) == (principal_id, usuario.pk, motivo, huella, limite):
            return anterior
        try:
            signing.loads(sello, salt=SELLO_VISTA_PREVIA, max_age=900)
        except signing.SignatureExpired as error:
            raise ErrorCaja(
                "revision_invalida",
                "La vista previa venció. Vuelve a revisar ambas fichas.",
                estado=409,
            ) from error
        resumen = revisar(principal, duplicado)
        if huella != huella_revision(principal, duplicado, resumen, usuario):
            raise ErrorCaja(
                "revision_obsoleta",
                "Las fichas o sus operaciones cambiaron. Revisa nuevamente.",
                estado=409,
            )
        if str(resumen["limite"]) != limite:
            raise ErrorCaja(
                "limite_no_confirmado",
                "Confirma el límite de crédito indicado.",
                estado=409,
            )
        duplicado.principal = principal
        duplicado.activo = False
        duplicado.save(update_fields=["principal", "activo"])
        if principal.limite_credito != resumen["limite"]:
            principal.limite_credito = resumen["limite"]
            principal.save(update_fields=["limite_credito"])
        return ConsolidacionCliente.objects.create(
            principal=principal,
            duplicado=duplicado,
            usuario=usuario,
            motivo=motivo,
            resultado={
                **resumen,
                "estado": "consolidada",
                "huella": huella,
                "principal_activo": principal.activo,
            },
        )
