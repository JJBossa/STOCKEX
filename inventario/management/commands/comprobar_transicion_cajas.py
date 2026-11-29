from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.db.migrations.recorder import MigrationRecorder

from inventario.models import SesionCaja


class Command(BaseCommand):
    help = "Comprueba si la caja compartida está cerrada antes de migrar a STK-09B1C."

    def add_arguments(self, parser):
        parser.add_argument("--database", default="default")

    def handle(self, *args, **options):
        alias = options["database"]
        aplicadas = MigrationRecorder(connections[alias]).applied_migrations()
        if ("inventario", "0027_cajas_independientes") in aplicadas:
            self.stdout.write("Las cajas individuales ya están habilitadas.")
            return
        if ("inventario", "0026_autonomia_vendedor") not in aplicadas:
            raise CommandError("La comprobación requiere haber aplicado 0026.")
        abierta = (
            SesionCaja.objects.using(alias)
            .filter(cerrada_en__isnull=True)
            .values_list("pk", flat=True)
            .first()
        )
        if abierta is not None:
            raise CommandError(
                f"Concilia y cierra la caja compartida #{abierta} antes de migrar."
            )
        self.stdout.write("La caja compartida está cerrada.")
