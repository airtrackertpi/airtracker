from django.conf import settings
from django.core import checks

from apps.sisaire.providers import SISAIRE_MODES


@checks.register()
def check_sisaire_mode(app_configs, **kwargs) -> list[checks.CheckMessage]:
    if settings.SISAIRE_MODE not in SISAIRE_MODES:
        return [
            checks.Error(
                f"SISAIRE_MODE inválido: {settings.SISAIRE_MODE!r}.",
                hint="Use 'fixture' (datos de ejemplo) o 'scraper'.",
                id="sisaire.E001",
            )
        ]
    if settings.SISAIRE_MODE == "scraper":
        return [
            checks.Warning(
                "SISAIRE_MODE=scraper, pero el scraper aún no está integrado.",
                hint="Las sincronizaciones fallarán y se conservará la última carga válida.",
                id="sisaire.W001",
            )
        ]
    return []
