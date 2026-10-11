import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.boundaries.loader import BoundaryLoadError, load_boundaries


class Command(BaseCommand):
    help = (
        "Carga en la base de datos los límites de departamentos y municipios del Marco "
        "Geoestadístico Nacional (DANE). Ver data/README.md."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--path",
            default=settings.DANE_BOUNDARIES_DIR,
            help="Carpeta con MGN_DPTO_POLITICO.shp y MGN_MPIO_POLITICO.shp.",
        )
        parser.add_argument("--source", default="MGN2021", help="Versión del MGN.")

    def handle(self, *args, **options) -> None:
        self.stdout.write(f"Cargando límites del DANE desde {options['path']}…")
        started = time.monotonic()
        try:
            result = load_boundaries(Path(options["path"]), options["source"])
        except BoundaryLoadError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"{result.departments} departamentos y {result.municipalities} municipios "
                f"cargados ({result.repaired} geometrías corregidas) en "
                f"{time.monotonic() - started:.0f} s."
            )
        )
