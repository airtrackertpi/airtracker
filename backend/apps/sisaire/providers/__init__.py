from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.sisaire.providers.arcgis import ArcgisSisaireProvider
from apps.sisaire.providers.base import SisaireProvider, SisaireProviderError, StationRecord
from apps.sisaire.providers.fixture import FixtureSisaireProvider

SISAIRE_MODES = ("arcgis", "fixture")

__all__ = [
    "ArcgisSisaireProvider",
    "FixtureSisaireProvider",
    "SisaireProvider",
    "SisaireProviderError",
    "StationRecord",
    "get_sisaire_provider",
]


def get_sisaire_provider() -> SisaireProvider:
    """Proveedor según SISAIRE_MODE (arcgis o fixture)."""
    if settings.SISAIRE_MODE == "arcgis":
        return ArcgisSisaireProvider()
    if settings.SISAIRE_MODE == "fixture":
        return FixtureSisaireProvider()
    raise ImproperlyConfigured(
        f"SISAIRE_MODE debe ser 'arcgis' o 'fixture' (valor actual: {settings.SISAIRE_MODE!r})."
    )
