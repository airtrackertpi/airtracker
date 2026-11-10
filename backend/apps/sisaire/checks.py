from django.conf import settings
from django.core import checks

from apps.sisaire.providers import SISAIRE_MODES


@checks.register()
def check_sisaire_mode(app_configs, **kwargs) -> list[checks.CheckMessage]:
    if settings.SISAIRE_MODE not in SISAIRE_MODES:
        return [
            checks.Error(
                f"SISAIRE_MODE inválido: {settings.SISAIRE_MODE!r}.",
                hint="Use 'arcgis' (capa oficial del IDEAM) o 'fixture' (datos de ejemplo).",
                id="sisaire.E001",
            )
        ]
    if settings.SISAIRE_MODE == "arcgis" and not settings.SISAIRE_ARCGIS_LAYER_URL:
        return [
            checks.Error(
                "SISAIRE_MODE=arcgis, pero SISAIRE_ARCGIS_LAYER_URL está vacía.",
                hint="Indique la URL de la capa de estaciones (ver .env.example).",
                id="sisaire.E002",
            )
        ]
    return []
