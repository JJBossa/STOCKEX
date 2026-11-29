"""Limpieza explícita de pruebas bajo el mismo bloqueo que las escrituras de caja."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from uuid import UUID, uuid4

from django.conf import settings
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db.models import Q

from . import caja, fiados
from .bloqueo_caja import invalidar_resumen
from .correo_cierre import CONSULTAR_CORREO
from .models import (
    AnulacionVenta,
    Cotizacion,
    CuentaPorCobrar,
    Devolucion,
    EliminacionFinanciera,
    EnvioCierreCaja,
    ItemDevolucion,
    ItemVenta,
    MovimientoCaja,
    MovimientoLote,
    OperacionFinancieraRetirada,
    PagoCliente,
    RegistroVenta,
    SesionCaja,
    Venta,
)
from .operaciones_retiradas import huella_clave
from .registro_ventas import METODOS_PAGO
from .utils import es_administrador

VENTAS, CAJAS = EliminacionFinanciera.Tipo.values
PERMISO_VENTAS = "inventario.eliminar_ventas_definitivamente"
PERMISO_CAJAS = "inventario.limpiar_sesiones_prueba"
PERMISOS = {
    VENTAS: ("inventario.view_venta", PERMISO_VENTAS),
    CAJAS: (
        "inventario.view_venta",
        PERMISO_CAJAS,
        caja.CONSULTAR_CIERRES,
        fiados.CONSULTAR_CUENTAS,
        CONSULTAR_CORREO,
    ),
}
MAX_SELECCION = {VENTAS: 50, CAJAS: 10}
MAX_REGISTROS = 5000
MAX_MOTIVO = 500
VIGENCIA = 600
SELLO_PAGINA = "stockex.limpieza.pagina"
SELLO_PREVIA = "stockex.limpieza.previa"

# El orden conserva PROTECT. Se conoce cada relación que podría borrar o desvincular filas.
MODELOS = {
    "envios": EnvioCierreCaja,
    "movimientos": MovimientoCaja,
    "abonos": PagoCliente,
    "cuentas": CuentaPorCobrar,
    "anulaciones": AnulacionVenta,
    "items": ItemVenta,
    "registros": RegistroVenta,
    "ventas": Venta,
    "cajas": SesionCaja,
}
RELACIONES_REVISADAS = {
    CuentaPorCobrar: {"PagoCliente.cuenta_por_cobrar"},
    ItemVenta: {"ItemDevolucion.item_venta"},
    Venta: {
        "AnulacionVenta.venta",
        "RegistroVenta.venta",
        "CuentaPorCobrar.venta",
        "ItemVenta.venta",
        "Cotizacion.convertida_en_venta",
        "Devolucion.venta",
        "MovimientoLote.venta",
    },
    SesionCaja: {
        "Venta.sesion_caja",
        "PagoCliente.sesion_caja",
        "MovimientoCaja.sesion",
        "EnvioCierreCaja.sesion",
    },
}


def habilitada():
    return settings.LIMPIEZA_DATOS_PRUEBA_HABILITADA


def autorizado(usuario, tipo):
    return es_administrador(usuario) and usuario.has_perms(PERMISOS[tipo])


def exigir_acceso(usuario, tipo, *, escritura=True):
    if not autorizado(usuario, tipo) or (escritura and not habilitada()):
        raise PermissionDenied


def seleccion_invalida():
    return caja.ErrorCaja(
        "seleccion_invalida", "Selecciona registros de la página que estás revisando."
    )


def validar_ids(tipo, ids):
    if not 0 < len(ids) <= MAX_SELECCION[tipo] or len(set(ids)) != len(ids):
        raise caja.ErrorCaja(
            "cantidad_invalida",
            f"Selecciona entre 1 y {MAX_SELECCION[tipo]} registros distintos de esta página.",
        )
    for pk in ids:
        caja.entero(pk, "Identificador", 1, caja.MAX_ID)
    return sorted(ids)


def firmar_pagina(usuario, tipo, ids):
    return signing.dumps([usuario.pk, tipo, ids], salt=SELLO_PAGINA)


def comprobar_pagina(usuario, tipo, ids, sello):
    try:
        actor, clase, visibles = signing.loads(
            sello, salt=SELLO_PAGINA, max_age=VIGENCIA
        )
    except signing.BadSignature as error:
        raise seleccion_invalida() from error
    if actor != usuario.pk or clase != tipo or not set(ids).issubset(visibles):
        raise seleccion_invalida()


def cargar(consulta):
    filas = list(consulta.order_by("pk")[: MAX_REGISTROS + 1])
    if len(filas) > MAX_REGISTROS:
        raise limite_superado()
    return filas


def limite_superado():
    return caja.ErrorCaja(
        "limite_limpieza",
        f"La selección tiene más de {MAX_REGISTROS} registros financieros relacionados. "
        "Reduce el conjunto o solicita revisión.",
        estado=409,
    )


def agrupar(filas, campo):
    resultado = defaultdict(list)
    for fila in filas:
        resultado[getattr(fila, campo)].append(fila)
    return resultado


@dataclass
class Plan:
    tipo: str
    ids: list
    registros: dict = field(default_factory=dict)
    cajas_afectadas: list = field(default_factory=list)
    cajas_requeridas: set = field(default_factory=set)
    problemas_ventas: dict = field(default_factory=lambda: defaultdict(list))
    problemas_cajas: dict = field(default_factory=lambda: defaultdict(list))
    generales: list = field(default_factory=list)

    @property
    def permitido(self):
        return not (
            self.generales
            or self.problemas_ventas
            or self.problemas_cajas
            or self.cajas_requeridas
        )

    @property
    def importe(self):
        return sum(int(venta.total) for venta in self.registros["ventas"])

    @property
    def conteos(self):
        return {nombre: len(filas) for nombre, filas in self.registros.items()}

    @property
    def cantidad_elegibles(self):
        if self.generales or self.cajas_requeridas:
            return 0
        bloqueos = (
            self.problemas_ventas if self.tipo == VENTAS else self.problemas_cajas
        )
        if self.tipo == CAJAS and self.problemas_ventas:
            return 0
        return len(self.ids) - len(bloqueos)

    @property
    def filas_ventas(self):
        return [
            (venta, self.problemas_ventas.get(venta.pk, ()))
            for venta in self.registros["ventas"]
        ]

    @property
    def filas_cajas(self):
        ventas = {v.pk: v.sesion_caja_id for v in self.registros["ventas"]}
        conteos = {
            "ventas": Counter(ventas.values()),
            "movimientos": Counter(m.sesion_id for m in self.registros["movimientos"]),
            "abonos": Counter(a.sesion_caja_id for a in self.registros["abonos"]),
            "cuentas": Counter(ventas[c.venta_id] for c in self.registros["cuentas"]),
            "anulaciones": Counter(
                ventas[a.venta_id] for a in self.registros["anulaciones"]
            ),
            "envios": Counter(e.sesion_id for e in self.registros["envios"]),
        }
        return [
            {
                "sesion": sesion,
                "conteos": {
                    nombre: contador[sesion.pk] for nombre, contador in conteos.items()
                },
                "problemas": self.problemas_cajas.get(sesion.pk, ()),
            }
            for sesion in self.registros["cajas"]
        ]


def comprobar_relaciones(plan):
    for nombre, filas in plan.registros.items():
        if not filas:
            continue
        modelo = MODELOS[nombre]
        relaciones = {
            f"{r.related_model.__name__}.{r.field.name}"
            for r in modelo._meta.related_objects
        }
        if relaciones != RELACIONES_REVISADAS.get(modelo, set()):
            plan.generales.append(
                "Existen relaciones del esquema que requieren revisión técnica."
            )
            break

    ventas = [venta.pk for venta in plan.registros["ventas"]]
    if not ventas:
        return
    consultas = (
        (
            Cotizacion.objects.filter(convertida_en_venta_id__in=ventas),
            "convertida_en_venta_id",
            "La venta está vinculada a una cotización.",
        ),
        (
            Devolucion.objects.filter(venta_id__in=ventas),
            "venta_id",
            "La venta tiene devoluciones relacionadas.",
        ),
        (
            ItemDevolucion.objects.filter(item_venta__venta_id__in=ventas),
            "item_venta__venta_id",
            "Un ítem de la venta está vinculado a una devolución.",
        ),
        (
            MovimientoLote.objects.filter(venta_id__in=ventas),
            "venta_id",
            "La venta tiene movimientos históricos de lote.",
        ),
    )
    for consulta, campo, detalle in consultas:
        for pk in set(consulta.order_by().values_list(campo, flat=True)):
            plan.problemas_ventas[pk].append(detalle)


def venta_inconsistente(venta, items, registros):
    if (
        venta.usuario_id is None
        or venta.total <= 0
        or venta.descuento < 0
        or venta.subtotal - venta.descuento != venta.total
        or (registros and registros[0].usuario_id != venta.usuario_id)
    ):
        return True
    if venta.metodo_pago == "efectivo":
        pago_valido = (
            venta.cambio >= 0 and venta.monto_recibido - venta.cambio == venta.total
        )
    elif venta.metodo_pago in METODOS_PAGO:
        pago_valido = venta.cambio == 0 and venta.monto_recibido == venta.total
    elif venta.metodo_pago == "credito":
        pago_valido = (
            venta.cambio == venta.monto_recibido == 0 and venta.cliente_id is not None
        )
    else:
        return True
    if not pago_valido or venta.es_credito != (venta.metodo_pago == "credito"):
        return True
    if venta.modalidad == Venta.Modalidad.DETALLADA and not items:
        return True
    if venta.modalidad == Venta.Modalidad.RAPIDA and items:
        return True
    return bool(items) and (
        sum(i.subtotal for i in items) != venta.subtotal
        or any(
            i.cantidad <= 0
            or i.precio_unitario <= 0
            or i.subtotal != i.cantidad * i.precio_unitario
            for i in items
        )
    )


def comprobar_ventas(usuario, plan):
    r = plan.registros
    items = agrupar(r["items"], "venta_id")
    registros = agrupar(r["registros"], "venta_id")
    cuentas = agrupar(r["cuentas"], "venta_id")
    pagos = agrupar(r["abonos"], "cuenta_por_cobrar_id")
    anuladas = {a.venta_id for a in r["anulaciones"]}
    individual = plan.tipo == VENTAS
    consulta_deuda = usuario.has_perm(fiados.CONSULTAR_CUENTAS)
    for venta in r["ventas"]:
        problemas = []
        if individual and not venta.cancelada:
            problemas.append("Anula la venta antes de solicitar su eliminación.")
        if individual and venta.sesion_caja_id and venta.sesion_caja.cerrada_en:
            problemas.append(
                f"La caja #{venta.sesion_caja_id} está cerrada. Revisa la limpieza de la sesión completa."
            )
        if venta.cancelada != (venta.pk in anuladas):
            problemas.append(
                "El estado de la venta y su comprobante de anulación requieren revisión."
            )
        if venta_inconsistente(venta, items[venta.pk], registros[venta.pk]):
            problemas.append(
                "La venta tiene importes, autor o datos históricos que requieren conciliación."
            )
        if any(i.stock_anterior != i.stock_despues for i in items[venta.pk]):
            problemas.append(
                "Los ítems registran cambios históricos de stock o datos incompletos."
            )
        relacionadas = cuentas[venta.pk]
        if relacionadas and not consulta_deuda:
            problemas.append(
                "Se requiere autorización de consulta para evaluar sus cuentas por cobrar."
            )
        elif venta.es_credito or relacionadas:
            if (
                not venta.es_credito
                or len(relacionadas) != 1
                or not relacionadas[0].fiado_seguro
                or relacionadas[0].inconsistente
            ):
                problemas.append(
                    "Las cuentas por cobrar de la venta requieren conciliación."
                )
            elif individual and pagos[relacionadas[0].pk]:
                problemas.append(
                    "La venta tiene abonos. Revisa las sesiones completas que los vinculan."
                )
        if problemas:
            plan.problemas_ventas[venta.pk].extend(problemas)


def resumen_coincide(sesion, resumen):
    guardado = sesion.resumen_cierre
    if not isinstance(guardado, dict) or sesion.efectivo_contado is None:
        return False
    campos = (
        "efectivo_inicial",
        "efectivo_esperado",
        "total_vigente",
        "cantidad_vigente",
        "monto_anulado",
        "cantidad_anulada",
        "ingresos",
        "retiros",
        "por_metodo",
    )
    if any(guardado.get(campo) != resumen[campo] for campo in campos) or any(
        guardado[campo] != valor
        for campo, valor in resumen.items()
        if campo in guardado
    ):
        return False
    diferencia = sesion.efectivo_contado - resumen["efectivo_esperado"]
    clasificacion = (
        "sobrante" if diferencia > 0 else "faltante" if diferencia else "cuadrada"
    )
    return (
        guardado.get("diferencia") == diferencia
        and guardado.get("clasificacion") == clasificacion
        and ("abonos" in guardado or resumen["abonos"]["cantidad"] == 0)
    )


def comprobar_cajas(plan):
    r = plan.registros
    ids = set(plan.ids)
    cuentas = {cuenta.pk: cuenta for cuenta in r["cuentas"]}
    ventas = {venta.pk: venta for venta in r["ventas"]}
    for abono in r["abonos"]:
        cuenta = cuentas.get(abono.cuenta_por_cobrar_id) or abono.cuenta_por_cobrar
        origen = (
            ventas[cuenta.venta_id].sesion_caja_id
            if cuenta.venta_id in ventas
            else getattr(cuenta.venta, "sesion_caja_id", None)
        )
        vinculadas = {origen, abono.sesion_caja_id}
        if (
            not origen
            or not abono.sesion_caja_id
            or not abono.clave
            or not abono.usuario_id
        ):
            plan.generales.append(
                "Existe un abono histórico sin caja, origen o clave verificable."
            )
        else:
            plan.cajas_requeridas.update(vinculadas - ids)

    for envio in r["envios"]:
        if (
            envio.estado
            not in {EnvioCierreCaja.Estado.PENDIENTE, EnvioCierreCaja.Estado.DEFINITIVO}
            or envio.intentos
            or envio.reserva
            or envio.envio_autorizado
            or envio.confirmado_en
            or envio.intento_en
            or envio.recuperado_en
        ):
            plan.problemas_cajas[envio.sesion_id].append(
                f"Correo de cierre {envio.get_estado_display().lower()}. Se requiere conservar su trazabilidad."
            )
    for sesion in r["cajas"]:
        if sesion.cerrada_en is None:
            plan.problemas_cajas[sesion.pk].append(
                "Concilia y cierra esta caja antes de seleccionarla."
            )
        elif not resumen_coincide(sesion, caja.resumir_caja(sesion)):
            plan.problemas_cajas[sesion.pk].append(
                "La instantánea del cierre requiere conciliación."
            )


def planificar(usuario, tipo, ids, *, bajo_bloqueo=False):
    plan = Plan(tipo, ids)
    r = plan.registros
    sesiones = SesionCaja.objects.select_related("propietario")
    ventas = Venta.objects.select_related("usuario", "sesion_caja")
    items = ItemVenta.objects.all()
    if bajo_bloqueo:
        sesiones = sesiones.select_for_update(of=("self",))
        ventas = ventas.select_for_update(of=("self",))
        items = items.select_for_update()
    es_cajas = tipo == CAJAS
    r["cajas"] = cargar(sesiones.filter(pk__in=ids)) if es_cajas else []
    r["ventas"] = cargar(
        ventas.filter(sesion_caja_id__in=ids) if es_cajas else ventas.filter(pk__in=ids)
    )
    if len(r[tipo]) != len(ids):
        plan.generales.append("Algún registro seleccionado ya no está disponible.")

    ventas_ids = [venta.pk for venta in r["ventas"]]
    r["items"] = cargar(items.filter(venta_id__in=ventas_ids))
    r["registros"] = cargar(RegistroVenta.objects.filter(venta_id__in=ventas_ids))
    r["anulaciones"] = cargar(AnulacionVenta.objects.filter(venta_id__in=ventas_ids))
    r["cuentas"] = cargar(
        fiados.cuentas_auditadas(
            CuentaPorCobrar.objects.filter(venta_id__in=ventas_ids)
        )
    )
    filtros_abonos = Q(cuenta_por_cobrar_id__in=[c.pk for c in r["cuentas"]])
    if es_cajas:
        filtros_abonos |= Q(sesion_caja_id__in=ids)
    r["abonos"] = cargar(
        PagoCliente.objects.filter(filtros_abonos).select_related(
            "cuenta_por_cobrar__venta"
        )
    )
    r["movimientos"] = (
        cargar(MovimientoCaja.objects.filter(sesion_id__in=ids)) if es_cajas else []
    )
    envios = EnvioCierreCaja.objects.filter(sesion_id__in=ids)
    if bajo_bloqueo:
        # El procesador de correo arbitra con CAS, por fuera del bloqueo de caja.
        envios = envios.select_for_update()
    r["envios"] = cargar(envios) if es_cajas else []
    if sum(plan.conteos.values()) > MAX_REGISTROS:
        raise limite_superado()
    comprobar_relaciones(plan)
    comprobar_ventas(usuario, plan)
    if es_cajas:
        comprobar_cajas(plan)
    else:
        sesiones_por_id = {
            v.sesion_caja_id: v.sesion_caja for v in r["ventas"] if v.sesion_caja_id
        }
        plan.cajas_afectadas = [sesiones_por_id[pk] for pk in sorted(sesiones_por_id)]
        abiertas = [
            sesion.pk for sesion in plan.cajas_afectadas if not sesion.cerrada_en
        ]
        if abiertas:
            abonos = PagoCliente.objects.filter(sesion_caja_id__in=abiertas)
            auditadas = fiados.cuentas_auditadas(
                CuentaPorCobrar.objects.filter(
                    Q(venta__sesion_caja_id__in=abiertas)
                    | Q(pk__in=abonos.values("cuenta_por_cobrar_id"))
                )
            ).filter(inconsistente=True)
            inconsistentes = set(
                auditadas.values_list("venta__sesion_caja_id", flat=True)
            )
            inconsistentes.update(
                abonos.filter(
                    cuenta_por_cobrar_id__in=auditadas.values("pk")
                ).values_list("sesion_caja_id", flat=True)
            )
            for venta in r["ventas"]:
                if venta.sesion_caja_id in inconsistentes:
                    plan.problemas_ventas[venta.pk].append(
                        "La caja asociada tiene cuentas pendientes de conciliación."
                    )
    return plan


def huella_plan(plan):
    def datos(filas):
        return [
            {
                campo.attname: getattr(fila, campo.attname)
                for campo in fila._meta.concrete_fields
            }
            for fila in filas
        ]

    estado = {nombre: datos(filas) for nombre, filas in plan.registros.items()}
    estado["cajas_afectadas"] = datos(plan.cajas_afectadas)
    return sha256(json.dumps(estado, sort_keys=True, default=str).encode()).hexdigest()


def preparar(usuario, tipo, ids, sello_pagina):
    exigir_acceso(usuario, tipo)
    ids = validar_ids(tipo, ids)
    comprobar_pagina(usuario, tipo, ids, sello_pagina)
    with caja.transaccion_caja():
        plan = planificar(usuario, tipo, ids, bajo_bloqueo=True)
        if not plan.permitido:
            return plan, None, None
        solicitud = uuid4()
        sello = signing.dumps(
            [usuario.pk, tipo, ids, huella_plan(plan), str(solicitud)],
            salt=SELLO_PREVIA,
        )
    return plan, sello, solicitud


def retirar_claves(r):
    claves = (
        [huella_clave("venta", f.usuario_id, f.clave) for f in r["registros"]]
        + [huella_clave("abono", f.usuario_id, f.clave) for f in r["abonos"]]
        + [
            huella_clave("movimiento", f.usuario_id, f.clave, f.sesion_id)
            for f in r["movimientos"]
        ]
        + [
            huella_clave("apertura", f.abierta_por_id, f.clave_apertura)
            for f in r["cajas"]
        ]
        + [
            huella_clave("cierre", f.cerrada_por_id, f.clave_cierre, f.pk)
            for f in r["cajas"]
        ]
    )
    OperacionFinancieraRetirada.objects.bulk_create(
        [OperacionFinancieraRetirada(huella=h) for h in claves]
    )


def ejecutar_plan(usuario, plan, solicitud, motivo):
    r = plan.registros
    esperado = {
        c.pk: caja.resumir_caja(c)["efectivo_esperado"] for c in plan.cajas_afectadas
    }
    retirar_claves(r)
    referencias = {}
    for nombre, modelo in MODELOS.items():
        ids = [fila.pk for fila in r[nombre]]
        if ids:
            referencias[nombre] = [str(pk) if nombre == "envios" else pk for pk in ids]
            _, detalle = modelo.objects.filter(pk__in=ids).delete()
            if detalle != {modelo._meta.label: len(ids)}:
                raise caja.ErrorCaja(
                    "relaciones_cambiadas",
                    "Las relaciones cambiaron. Genera una nueva vista previa.",
                    estado=409,
                )

    for sesion in plan.cajas_afectadas:
        if caja.resumir_caja(sesion)["efectivo_esperado"] != esperado[sesion.pk]:
            raise caja.ErrorCaja(
                "efectivo_cambiado",
                "La operación cambiaría el efectivo esperado y se revirtió.",
                estado=409,
            )
        invalidar_resumen(sesion.pk)
    return EliminacionFinanciera.objects.create(
        id=solicitud,
        usuario=usuario,
        tipo=plan.tipo,
        motivo=motivo,
        referencias=referencias,
        cantidad=len(plan.ids),
        importe_original=plan.importe,
    )


def confirmar(usuario, tipo, sello, motivo, datos_prueba, palabra):
    exigir_acceso(usuario, tipo)
    motivo = caja.texto(motivo, "Motivo", 1, MAX_MOTIVO)
    if datos_prueba != "1" or palabra != "ELIMINAR":
        raise caja.ErrorCaja(
            "confirmacion_incompleta",
            "Confirma que son datos de prueba y escribe ELIMINAR.",
        )
    try:
        actor, clase, ids, huella, solicitud = signing.loads(sello, salt=SELLO_PREVIA)
    except signing.BadSignature as error:
        raise caja.ErrorCaja(
            "previa_invalida",
            "La vista previa no es válida. Vuelve a revisar los registros.",
        ) from error
    if actor != usuario.pk or clase != tipo:
        raise PermissionDenied
    solicitud = UUID(solicitud)

    with caja.transaccion_caja():
        anterior = EliminacionFinanciera.objects.filter(
            pk=solicitud, usuario=usuario, tipo=tipo
        ).first()
        if anterior is not None:
            if anterior.motivo != motivo:
                raise caja.conflicto_clave()
            return anterior
        try:
            signing.loads(sello, salt=SELLO_PREVIA, max_age=VIGENCIA)
        except signing.SignatureExpired as error:
            raise caja.ErrorCaja(
                "previa_vencida",
                "La vista previa venció. Genera una nueva.",
                estado=409,
            ) from error
        plan = planificar(usuario, tipo, ids, bajo_bloqueo=True)
        if not plan.permitido or huella_plan(plan) != huella:
            raise caja.ErrorCaja(
                "previa_cambiada",
                "Los datos o sus relaciones cambiaron. Genera una nueva vista previa.",
                estado=409,
            )
        return ejecutar_plan(usuario, plan, solicitud, motivo)
