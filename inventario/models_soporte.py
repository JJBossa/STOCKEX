from uuid import uuid4

from django.conf import settings
from django.db import models

from .soporte_opciones import (
    PERMISOS_SOPORTE,
    CategoriaSoporte,
    Estado,
    Evento,
    Impacto,
    Modulo,
    Prioridad,
)


class IncidenciaSoporte(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    clave_envio = models.UUIDField(unique=True, editable=False)
    creador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    creada = models.DateTimeField(auto_now_add=True)
    publicada = models.DateTimeField(null=True)
    modulo = models.CharField(max_length=20, choices=Modulo.choices)
    categoria = models.CharField(max_length=20, choices=CategoriaSoporte.choices)
    asunto = models.CharField(max_length=140)
    descripcion = models.TextField(max_length=4000)
    impacto = models.CharField(max_length=20, choices=Impacto.choices)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.NUEVO
    )
    prioridad = models.CharField(
        max_length=8, choices=Prioridad.choices, default=Prioridad.MEDIA
    )
    reapertura_pendiente = models.BooleanField(default=False)
    intentos_adjuntos = models.PositiveSmallIntegerField(default=0)
    contexto = models.JSONField(default=dict)

    class Meta:
        default_permissions = ()
        permissions = PERMISOS_SOPORTE
        indexes = [
            models.Index(fields=["-publicada", "id"], name="soporte_publicada_id"),
            models.Index(
                fields=["creador", "-publicada"], name="soporte_creador_fecha"
            ),
            models.Index(fields=["estado", "-publicada"], name="soporte_estado_fecha"),
        ]


class AdjuntoSoporte(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    incidencia = models.ForeignKey(
        IncidenciaSoporte, on_delete=models.PROTECT, related_name="adjuntos"
    )
    orden = models.PositiveSmallIntegerField()
    proveedor = models.CharField(max_length=10)
    mime = models.CharField(max_length=20)
    bytes = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    confirmado = models.BooleanField(default=False)
    descartado = models.BooleanField(default=False)

    @property
    def objeto(self):
        extension = "webp" if self.mime == "image/webp" else "jpg"
        return f"{self.id.hex}.{extension}"

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=["incidencia", "orden"], name="soporte_adjunto_orden"
            )
        ]


class EventoSoporte(models.Model):
    incidencia = models.ForeignKey(
        IncidenciaSoporte, on_delete=models.PROTECT, related_name="historial"
    )
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    tipo = models.CharField(max_length=12, choices=Evento.choices)
    texto = models.TextField(max_length=4000, blank=True)
    anterior = models.CharField(max_length=12, blank=True)
    siguiente = models.CharField(max_length=12, blank=True)

    class Meta:
        default_permissions = ()
        ordering = ("fecha", "pk")

    @property
    def cambio(self):
        opciones = {Evento.ESTADO: Estado, Evento.PRIORIDAD: Prioridad}.get(self.tipo)
        if opciones:
            return f"{opciones(self.anterior).label} → {opciones(self.siguiente).label}"
        return ""


class AccionSoporte(models.Model):
    incidencia = models.ForeignKey(IncidenciaSoporte, on_delete=models.CASCADE)
    clave = models.UUIDField()
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=["incidencia", "autor", "clave"], name="soporte_accion_unica"
            )
        ]


class CupoSoporte(models.Model):
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    dia = models.DateField()
    usados = models.PositiveSmallIntegerField(default=0)

    class Meta:
        default_permissions = ()
