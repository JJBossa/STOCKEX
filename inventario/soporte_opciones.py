from django.db import models


class Modulo(models.TextChoices):
    POS = "pos", "Punto de venta"
    CAJA = "caja", "Caja"
    FIADOS = "fiados", "Fiados y abonos"
    PRODUCTOS = "productos", "Productos"
    COTIZACIONES = "cotizaciones", "Cotizaciones"
    OTRO = "otro", "Otro módulo"


RUTAS_MODULO = {
    Modulo.POS: "punto_venta",
    Modulo.CAJA: "caja_gestion",
    Modulo.FIADOS: "fiados_panel",
    Modulo.PRODUCTOS: "productos",
    Modulo.COTIZACIONES: "listar_cotizaciones",
}


class CategoriaSoporte(models.TextChoices):
    SISTEMA = "sistema", "Error del sistema"
    VENTA = "venta", "Problema con una venta"
    CAJA = "caja", "Problema con caja"
    FIADOS = "fiados", "Problema con fiados o abonos"
    PRODUCTOS = "productos", "Problema con productos"
    COTIZACIONES = "cotizaciones", "Problema con cotizaciones"
    IMPRESION = "impresion", "Problema con impresión o correos"
    CONSULTA = "consulta", "Consulta sobre funcionamiento"
    SUGERENCIA = "sugerencia", "Sugerencia de mejora"
    OTRO = "otro", "Otro"


class Impacto(models.TextChoices):
    CONTINUA = "continua", "Puedo continuar trabajando"
    DIFICULTAD = "dificultad", "Puedo trabajar, pero con dificultades"
    DETENIDO = "detenido", "No puedo continuar trabajando"


class Estado(models.TextChoices):
    NUEVO = "nuevo", "Nuevo"
    REVISION = "revision", "En revisión"
    ESPERA = "espera", "Esperando respuesta del vendedor"
    RESUELTO = "resuelto", "Resuelto"
    CERRADO = "cerrado", "Cerrado"


class Prioridad(models.TextChoices):
    BAJA = "baja", "Baja"
    MEDIA = "media", "Media"
    ALTA = "alta", "Alta"
    CRITICA = "critica", "Crítica"


class Evento(models.TextChoices):
    CREACION = "creacion", "Reporte enviado"
    RESPUESTA = "respuesta", "Respuesta"
    ESTADO = "estado", "Cambio de estado"
    PRIORIDAD = "prioridad", "Cambio de prioridad"
    NO_REABRIR = "no_reabrir", "Reapertura rechazada"
    REAPERTURA = "reapertura", "Solicitud de reapertura"


TRANSICIONES = {
    Estado.NUEVO: (Estado.REVISION, Estado.ESPERA, Estado.RESUELTO),
    Estado.REVISION: (Estado.ESPERA, Estado.RESUELTO),
    Estado.ESPERA: (Estado.REVISION, Estado.RESUELTO),
    Estado.RESUELTO: (Estado.REVISION, Estado.CERRADO),
    Estado.CERRADO: (),
}

CREAR = "crear_incidencia_soporte"
PROPIAS = "consultar_incidencias_propias"
RESPONDER = "responder_incidencias_propias"
ADMINISTRAR = "administrar_incidencias_soporte"
GESTIONAR = "gestionar_estado_incidencias"
ADJUNTOS = "consultar_adjuntos_soporte"

PERMISOS_SOPORTE = (
    (CREAR, "Puede crear incidencias de soporte"),
    (PROPIAS, "Puede consultar sus propias incidencias"),
    (RESPONDER, "Puede responder sus propias incidencias"),
    (ADMINISTRAR, "Puede administrar incidencias de soporte"),
    (GESTIONAR, "Puede gestionar estados y prioridades de soporte"),
    (ADJUNTOS, "Puede consultar adjuntos de incidencias autorizadas"),
)
