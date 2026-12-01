from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from inventario.models_soporte import IncidenciaSoporte
from inventario.soporte_almacenamiento import AlmacenamientoSoporteError
from inventario.soporte_servicio import PLAZO_LIMPIEZA, limpiar_envio


class Command(BaseCommand):
    help = "Revisa envíos de soporte vencidos y adjuntos descartados durante el envío."

    def add_arguments(self, parser):
        parser.add_argument("--aplicar", action="store_true")
        parser.add_argument("--limite", type=int, default=100)

    def handle(self, *args, **options):
        limite = options["limite"]
        if limite < 1 or limite > 1000:
            raise CommandError("El límite debe estar entre 1 y 1.000.")
        corte = timezone.now() - PLAZO_LIMPIEZA
        candidatos = list(
            IncidenciaSoporte.objects.filter(
                Q(publicada__isnull=True, creada__lt=corte)
                | Q(adjuntos__descartado=True)
            )
            .order_by("creada")
            .values_list("pk", flat=True)
            .distinct()[:limite]
        )
        self.stdout.write(f"Envíos candidatos en este lote: {len(candidatos)}")
        if not options["aplicar"]:
            return
        fallos = 0
        for pk in candidatos:
            try:
                limpiar_envio(pk, corte)
            except IncidenciaSoporte.DoesNotExist:
                continue
            except AlmacenamientoSoporteError:
                fallos += 1
        if fallos:
            raise CommandError(
                f"Storage no confirmó {fallos} limpiezas. Reintenta más tarde."
            )
        self.stdout.write("Limpieza confirmada.")
