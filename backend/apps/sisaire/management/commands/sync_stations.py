from django.core.management.base import BaseCommand, CommandError

from apps.sisaire.models import SisaireStation
from apps.sisaire.providers import SisaireProviderError, get_sisaire_provider
from apps.sisaire.services import StationValidationError, sync_stations


class Command(BaseCommand):
    help = "Sincroniza las estaciones SISAIRE desde el proveedor configurado (SISAIRE_MODE)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help=(
                "Solo sincroniza si aún no hay estaciones cargadas desde la fuente configurada "
                "(así, al cambiar SISAIRE_MODE, el siguiente arranque carga la nueva fuente)."
            ),
        )

    def handle(self, *args, **options) -> None:
        provider = get_sisaire_provider()
        loaded = SisaireStation.objects.filter(is_current=True, source=provider.mode)
        if options["if_empty"] and loaded.exists():
            self.stdout.write("Ya hay estaciones cargadas desde esta fuente; no se sincroniza.")
            return
        try:
            result = sync_stations(provider)
        except (SisaireProviderError, StationValidationError) as exc:
            raise CommandError(
                f"No se actualizaron las estaciones; se conserva la última carga válida. {exc}"
            ) from exc
        self.stdout.write(
            self.style.SUCCESS(f"{result.loaded} estaciones cargadas (modo {result.mode}).")
        )
