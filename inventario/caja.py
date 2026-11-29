from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, OperationalError, transaction
from django.db.models import BigIntegerField, Count, Q, Sum
from django.db.models.functions import Cast
from django.utils import timezone

from .bloqueo_caja import (
    bloquear_caja,
    id_sesion_activa,
    invalidar_resumen,
    sesion_activa,
    sqlite_ocupado,
)
from .correo_cierre import encolar_cierre
from .historial_ventas import inicio_dia_chileno, resumir_ventas
from .models import MovimientoCaja, PagoCliente, SesionCaja
from .operaciones_retiradas import CODIGO_RETIRADA, MENSAJE_RETIRADA, clave_retirada
from .peticion_financiera import uuid_v4

CONSULTAR_CAJA = "inventario.consultar_caja"
ABRIR_CAJA = "inventario.abrir_caja"
REGISTRAR_MOVIMIENTO = "inventario.registrar_movimiento_caja"
CERRAR_CAJA = "inventario.cerrar_caja"
CONSULTAR_CIERRES = "inventario.consultar_cierres_caja"
SUPERVISAR_CAJAS = "inventario.supervisar_cajas"

MAX_IMPORTE = 999_999_999_999
MAX_CONTADO = 2**53 - 1
MAX_ID = 2**63 - 1
LIMITE_CIERRES = 50
LIMITE_MOVIMIENTOS = 50


class ErrorCaja(Exception):
    def __init__(self, codigo, mensaje, *, estado=400, **detalles):
        super().__init__(mensaje)
        self.estado = estado
        self.datos = {"error": codigo, "mensaje": mensaje, **detalles}


@dataclass(frozen=True)
class ResultadoCaja:
    registro: SesionCaja | MovimientoCaja | PagoCliente
    repetida: bool = False


def comprobar_permiso(usuario, permiso):
    if not usuario.is_authenticated or not usuario.has_perm(permiso):
        raise PermissionDenied


def validar_campos(datos, *admitidos):
    if not isinstance(datos, dict) or datos.keys() - set(admitidos):
        raise ErrorCaja("campos_invalidos", "Envía un objeto con los campos admitidos.")


def entero(valor, campo, minimo, maximo):
    if type(valor) is not int or not minimo <= valor <= maximo:
        raise ErrorCaja(
            "entero_invalido",
            f"{campo} debe ser un entero entre {minimo} y {maximo}.",
            campo=campo,
        )
    return valor


def texto(valor, campo, minimo, maximo):
    if isinstance(valor, str):
        valor = valor.strip()
        if minimo <= len(valor) <= maximo and "\x00" not in valor:
            try:
                valor.encode("utf-8")
            except UnicodeEncodeError:
                pass
            else:
                return valor
    raise ErrorCaja(
        "texto_invalido",
        f"{campo} debe ser un texto válido de entre {minimo} y {maximo} caracteres.",
        campo=campo,
    )


def identificador(valor, campo):
    try:
        return uuid_v4(valor)
    except ValueError as error:
        raise ErrorCaja(
            "uuid_invalido", f"{campo} requiere un UUID v4.", campo=campo
        ) from error


@contextmanager
def transaccion_caja():
    try:
        with transaction.atomic():
            bloquear_caja()
            yield
    except OperationalError as error:
        if sqlite_ocupado(error):
            raise ErrorCaja(
                "base_ocupada", "La base está ocupada. Vuelve a intentar.", estado=503
            ) from error
        raise


def sesion_no_encontrada():
    return ErrorCaja(
        "sesion_no_encontrada", "No se encontró la sesión de caja.", estado=404
    )


def obtener_sesion(sesion_id, *, cerrada=False):
    entero(sesion_id, "sesion_id", 1, MAX_ID)
    sesiones = SesionCaja.objects.all()
    if cerrada:
        sesiones = sesiones.filter(cerrada_en__isnull=False).select_related(
            "abierta_por", "cerrada_por", "propietario"
        )
    try:
        return sesiones.get(pk=sesion_id)
    except SesionCaja.DoesNotExist as error:
        raise sesion_no_encontrada() from error


def comprobar_clave_vigente(tipo, usuario_id, clave, sesion_id=None):
    if clave_retirada(tipo, usuario_id, clave, sesion_id):
        raise ErrorCaja(CODIGO_RETIRADA, MENSAJE_RETIRADA, estado=410)


def conflicto_clave():
    return ErrorCaja(
        "clave_en_conflicto", "La operación ya se registró con otros datos.", estado=409
    )


def exigir_abierta(sesion):
    if sesion.cerrada_en is not None:
        raise ErrorCaja(
            "caja_cerrada", "La sesión de caja ya está cerrada.", estado=409
        )


def exigir_sesion_esperada(usuario, esperada):
    """Verifica la caja bajo el bloqueo financiero, después de recuperar un intento."""
    actual = id_sesion_activa(usuario)
    if esperada is None:
        codigo = "sesion_requerida"
        mensaje = "Actualiza la caja y confirma nuevamente la operación."
    elif actual is None:
        codigo = "caja_no_abierta"
        mensaje = "Abre tu caja y confirma nuevamente la operación."
    elif actual != esperada:
        codigo = "sesion_cambiada"
        mensaje = "Tu caja cambió. Revisa los datos y confirma nuevamente."
    else:
        return actual
    raise ErrorCaja(codigo, mensaje, estado=409, sesion_caja_id=actual)


def abrir_caja(usuario, clave, datos):
    comprobar_permiso(usuario, ABRIR_CAJA)
    clave = identificador(clave, "Idempotency-Key")
    validar_campos(datos, "efectivo_inicial", "observaciones")
    inicial = entero(datos.get("efectivo_inicial"), "efectivo_inicial", 0, MAX_IMPORTE)
    observaciones = texto(datos.get("observaciones", ""), "observaciones", 0, 500)
    with transaccion_caja():
        comprobar_clave_vigente("apertura", usuario.pk, clave)
        anterior = SesionCaja.objects.filter(
            abierta_por=usuario, clave_apertura=clave
        ).first()
        if anterior is not None:
            if (anterior.efectivo_inicial, anterior.observaciones_apertura) != (
                inicial,
                observaciones,
            ):
                raise conflicto_clave()
            return ResultadoCaja(anterior, repetida=True)

        if sesion_activa(usuario).exists():
            raise ErrorCaja("caja_abierta", "Ya tienes una caja abierta.", estado=409)
        return ResultadoCaja(
            SesionCaja.objects.create(
                abierta_por=usuario,
                propietario=usuario,
                efectivo_inicial=inicial,
                observaciones_apertura=observaciones,
                clave_apertura=clave,
            )
        )


def registrar_movimiento(usuario, sesion_id, clave, datos):
    comprobar_permiso(usuario, REGISTRAR_MOVIMIENTO)
    clave = identificador(clave, "Idempotency-Key")
    validar_campos(datos, "tipo", "importe", "motivo")
    tipo = datos.get("tipo")
    if tipo not in MovimientoCaja.Tipo.values:
        raise ErrorCaja("tipo_invalido", "El tipo debe ser ingreso o retiro.")
    importe = entero(datos.get("importe"), "importe", 1, MAX_IMPORTE)
    motivo = texto(datos.get("motivo"), "motivo", 1, 250)
    with transaccion_caja():
        comprobar_clave_vigente("movimiento", usuario.pk, clave, sesion_id)
        sesion = obtener_sesion(sesion_id)
        if sesion.propietario_id not in (None, usuario.pk):
            raise sesion_no_encontrada()
        movimientos = sesion.movimientos
        if sesion.propietario_id is None:
            movimientos = movimientos.filter(usuario=usuario)
        anterior = movimientos.filter(clave=clave).first()
        if anterior is not None:
            if (
                anterior.usuario_id,
                anterior.tipo,
                anterior.importe,
                anterior.motivo,
            ) != (
                usuario.pk,
                tipo,
                importe,
                motivo,
            ):
                raise conflicto_clave()
            return ResultadoCaja(anterior, repetida=True)

        if sesion.propietario_id != usuario.pk:
            raise sesion_no_encontrada()
        exigir_abierta(sesion)
        movimiento = sesion.movimientos.create(
            tipo=tipo, importe=importe, motivo=motivo, usuario=usuario, clave=clave
        )
        invalidar_resumen(sesion.pk)
        return ResultadoCaja(movimiento)


def calcular_efectivo_esperado(inicial, ventas, abonos, ingresos, retiros):
    return inicial + ventas + abonos + ingresos - retiros


def resumir_caja(sesion):
    """Compone el resumen bajo el bloqueo común de caja."""
    ventas = resumir_ventas(sesion.ventas.all())
    pagos = {
        pago.metodo: {"cantidad": pago.cantidad, "importe": pago.total}
        for pago in ventas.pagos
    }
    metodos = PagoCliente.METODOS_ABONO
    abonos = {metodo: {"cantidad": 0, "importe": 0} for metodo in metodos}
    for total in (
        sesion.abonos.order_by()
        .values("metodo_pago")
        .annotate(cantidad=Count("pk"), importe=Sum(Cast("monto", BigIntegerField())))
    ):
        abonos[total["metodo_pago"]] = {
            "cantidad": total["cantidad"],
            "importe": total["importe"],
        }
    recibido = {
        metodo: {
            "ventas_directas": pagos[metodo]["importe"],
            "abonos": abonos[metodo]["importe"],
            "total": pagos[metodo]["importe"] + abonos[metodo]["importe"],
        }
        for metodo in metodos
    }
    ingresos = Q(tipo=MovimientoCaja.Tipo.INGRESO)
    retiros = Q(tipo=MovimientoCaja.Tipo.RETIRO)
    movimientos = sesion.movimientos.aggregate(
        ingresos=Sum("importe", filter=ingresos, default=0),
        retiros=Sum("importe", filter=retiros, default=0),
        cantidad_ingresos=Count("pk", filter=ingresos),
        cantidad_retiros=Count("pk", filter=retiros),
    )
    esperado = calcular_efectivo_esperado(
        sesion.efectivo_inicial,
        recibido["efectivo"]["ventas_directas"],
        recibido["efectivo"]["abonos"],
        movimientos["ingresos"],
        movimientos["retiros"],
    )
    return {
        "efectivo_inicial": sesion.efectivo_inicial,
        "cantidad_vigente": ventas.cantidad_vigente,
        "total_vigente": ventas.total_vigente,
        "por_metodo": pagos,
        "fiados": pagos["credito"],
        "ventas_directas": {
            campo: sum(pagos[m][campo] for m in metodos)
            for campo in ("cantidad", "importe")
        },
        "abonos": {
            campo: sum(x[campo] for x in abonos.values())
            for campo in ("cantidad", "importe")
        }
        | {"por_metodo": abonos},
        "recibido_por_metodo": recibido,
        "cantidad_anulada": ventas.cantidad_anulada,
        "monto_anulado": ventas.monto_anulado,
        **movimientos,
        "efectivo_esperado": esperado,
    }


def consultar_caja(usuario):
    comprobar_permiso(usuario, CONSULTAR_CAJA)
    with transaccion_caja():
        sesion = sesion_activa(usuario).select_related("abierta_por").first()
        return (sesion, resumir_caja(sesion)) if sesion is not None else (None, None)


def supervisar_abiertas(usuario, antes_de=None):
    comprobar_permiso(usuario, SUPERVISAR_CAJAS)
    sesiones = SesionCaja.objects.filter(cerrada_en__isnull=True).select_related(
        "propietario"
    )
    return pagina_por_id(sesiones, antes_de, LIMITE_CIERRES)


def supervisar_sesion(usuario, sesion_id):
    comprobar_permiso(usuario, SUPERVISAR_CAJAS)
    with transaccion_caja():
        sesion = obtener_sesion(sesion_id)
        if sesion.cerrada_en is not None:
            comprobar_permiso(usuario, CONSULTAR_CIERRES)
        resumen = (
            resumir_caja(sesion) if sesion.cerrada_en is None else sesion.resumen_cierre
        )
    return sesion, resumen


def cerrar_caja(usuario, sesion_id, clave, datos):
    comprobar_permiso(usuario, CERRAR_CAJA)
    clave = identificador(clave, "Idempotency-Key")
    validar_campos(datos, "efectivo_contado", "observaciones", "huella")
    contado = entero(datos.get("efectivo_contado"), "efectivo_contado", 0, MAX_CONTADO)
    observaciones = texto(datos.get("observaciones", ""), "observaciones", 0, 500)
    huella = identificador(datos.get("huella"), "huella")
    habilitado = settings.CORREO_CIERRE.habilitado
    with transaccion_caja():
        comprobar_clave_vigente("cierre", usuario.pk, clave, sesion_id)
        sesion = obtener_sesion(sesion_id)
        propia = sesion.propietario_id == usuario.pk
        historica = (
            sesion.propietario_id is None and sesion.cerrada_por_id == usuario.pk
        )
        if not propia and not (historica and sesion.clave_cierre == clave):
            raise sesion_no_encontrada()
        if sesion.cerrada_en is not None and sesion.clave_cierre == clave:
            if (
                sesion.cerrada_por_id,
                sesion.efectivo_contado,
                sesion.observaciones_cierre,
                sesion.version_resumen,
            ) != (usuario.pk, contado, observaciones, huella):
                raise conflicto_clave()
            return ResultadoCaja(sesion, repetida=True)

        exigir_abierta(sesion)
        if huella != sesion.version_resumen:
            raise ErrorCaja(
                "resumen_cambiado",
                "Consulta el resumen actualizado y confirma nuevamente el cierre.",
                estado=409,
            )

        resumen = resumir_caja(sesion)
        diferencia = contado - resumen["efectivo_esperado"]
        if diferencia and not observaciones:
            raise ErrorCaja(
                "observaciones_requeridas",
                "Describe la diferencia de caja en las observaciones.",
                campo="observaciones",
            )
        clasificacion = "cuadrada"
        if diferencia:
            clasificacion = "sobrante" if diferencia > 0 else "faltante"

        sesion.cerrada_en = timezone.now()
        sesion.cerrada_por = usuario
        sesion.efectivo_contado = contado
        sesion.observaciones_cierre = observaciones
        sesion.clave_cierre = clave
        sesion.resumen_cierre = {
            **resumen,
            "diferencia": diferencia,
            "clasificacion": clasificacion,
        }
        sesion.save(
            update_fields=[
                "cerrada_en",
                "cerrada_por",
                "efectivo_contado",
                "observaciones_cierre",
                "clave_cierre",
                "resumen_cierre",
            ]
        )
        if habilitado:
            try:
                encolar_cierre(sesion)
            except DatabaseError as error:
                raise ErrorCaja(
                    "correo_no_registrado",
                    "No se pudo registrar el correo. La caja sigue abierta. Vuelve a intentar.",
                    estado=503,
                ) from error
        return ResultadoCaja(sesion)


def pagina_por_id(registros, antes_de, limite):
    if antes_de is not None:
        entero(antes_de, "antes_de", 1, MAX_ID)
        registros = registros.filter(pk__lt=antes_de)
    pagina = list(registros.order_by("-pk")[: limite + 1])
    siguiente = pagina[limite - 1].pk if len(pagina) > limite else None
    return pagina[:limite], siguiente


def listar_cierres(usuario, antes_de=None, *, desde=None, hasta=None, clasificacion=""):
    comprobar_permiso(usuario, CONSULTAR_CIERRES)
    sesiones = SesionCaja.objects.filter(cerrada_en__isnull=False).select_related(
        "abierta_por", "cerrada_por", "propietario"
    )
    if not usuario.has_perm(SUPERVISAR_CAJAS):
        sesiones = sesiones.filter(propietario=usuario)
    if desde:
        sesiones = sesiones.filter(cerrada_en__gte=inicio_dia_chileno(desde))
    if hasta and hasta < date.max:
        sesiones = sesiones.filter(
            cerrada_en__lt=inicio_dia_chileno(hasta + timedelta(days=1))
        )
    if clasificacion:
        sesiones = sesiones.filter(resumen_cierre__clasificacion=clasificacion)
    return pagina_por_id(sesiones, antes_de, LIMITE_CIERRES)


def consultar_cierre(usuario, sesion_id):
    comprobar_permiso(usuario, CONSULTAR_CIERRES)
    sesion = obtener_sesion(sesion_id, cerrada=True)
    comprobar_visibilidad(usuario, sesion)
    return sesion


def comprobar_visibilidad(usuario, sesion):
    if sesion.propietario_id != usuario.pk and not usuario.has_perm(SUPERVISAR_CAJAS):
        raise sesion_no_encontrada()


def listar_movimientos(usuario, sesion_id, antes_de=None):
    sesion = obtener_sesion(sesion_id)
    comprobar_visibilidad(usuario, sesion)
    permiso = CONSULTAR_CAJA if sesion.cerrada_en is None else CONSULTAR_CIERRES
    if not (sesion.cerrada_en is None and usuario.has_perm(SUPERVISAR_CAJAS)):
        comprobar_permiso(usuario, permiso)
    movimientos, siguiente = pagina_por_id(
        sesion.movimientos.select_related("usuario"), antes_de, LIMITE_MOVIMIENTOS
    )
    return sesion, movimientos, siguiente
