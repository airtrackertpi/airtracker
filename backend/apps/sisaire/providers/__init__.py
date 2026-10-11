from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.sisaire.providers.base import SisaireProvider, SisaireProviderError, StationRecord
from apps.sisaire.providers.fixture import FixtureSisaireProvider
from apps.sisaire.providers.scraper import ScraperSisaireProvider

SISAIRE_MODES = ("fixture", "scraper")

__all__ = [
    "FixtureSisaireProvider",
    "ScraperSisaireProvider",
    "SisaireProvider",
    "SisaireProviderError",
    "StationRecord",
    "get_sisaire_provider",
]


def get_sisaire_provider() -> SisaireProvider:
    """Proveedor según SISAIRE_MODE (fixture o scraper)."""
    if settings.SISAIRE_MODE == "fixture":
        return FixtureSisaireProvider()
    if settings.SISAIRE_MODE == "scraper":
        return ScraperSisaireProvider()
    raise ImproperlyConfigured(
        f"SISAIRE_MODE debe ser 'fixture' o 'scraper' (valor actual: {settings.SISAIRE_MODE!r})."
    )
