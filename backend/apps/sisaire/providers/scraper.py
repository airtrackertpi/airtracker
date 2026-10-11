from apps.sisaire.providers.base import SisaireProvider, SisaireProviderError, StationRecord


class ScraperSisaireProvider(SisaireProvider):
    """Estaciones obtenidas con la herramienta de scraping del portal SISAIRE.

    Pendiente: integrar el repositorio del scraper. Esta clase debe convertir su
    salida en StationRecord; la validación y el guardado ya están resueltos en
    apps.sisaire.services.
    """

    mode = "scraper"
    simulated = False

    def fetch_stations(self) -> list[StationRecord]:
        raise SisaireProviderError(
            "La integración con la herramienta de scraping de SISAIRE aún no está implementada."
        )
