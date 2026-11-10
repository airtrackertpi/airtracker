"""Estaciones SISAIRE desde la capa pública del ArcGIS Enterprise del IDEAM.

Capa "Estaciones Calidad del Aire" del servicio Capas_Ideam_Consulta: es la que
alimenta el mapa del portal SISAIRE. Se consulta con la operación `query` de la
API REST de ArcGIS, sin credenciales (la capa es pública).
Verificado el 2026-11-08: 320 estaciones, campos descritos en FIELDS.
"""

from typing import Any

import requests
from django.conf import settings

from apps.sisaire.providers.base import SisaireProvider, SisaireProviderError, StationRecord

FIELDS = (
    "id_est",
    "nom_est",
    "cod_dpto",
    "nom_dpto",
    "cod_mpio",
    "nom_mpio",
    "tipo_est",
    "var_mide",
    "sis_vig",
    "url_sisaire",
)
USER_AGENT = "AirTracker/1.0 (geovisor IDEAM)"
# La capa tiene ~320 estaciones y el servicio entrega hasta 2.000 por página;
# el tope solo protege de un bucle infinito si el servicio responde mal.
MAX_PAGES = 20


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _variables(value: Any) -> str:
    """'PM10,O3,PM2.5' → 'PM10, O3, PM2.5'."""
    return ", ".join(part.strip() for part in _text(value).split(",") if part.strip())


def _detail_url(value: Any) -> str:
    # Dato externo: solo se acepta un enlace HTTPS (se muestra como enlace en el mapa).
    url = _text(value)
    return url if url.startswith("https://") else ""


class ArcgisSisaireProvider(SisaireProvider):
    """Estaciones de la capa oficial de estaciones de calidad del aire del IDEAM."""

    mode = "arcgis"
    simulated = False

    def __init__(
        self,
        layer_url: str | None = None,
        timeout: int | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.layer_url = (layer_url or settings.SISAIRE_ARCGIS_LAYER_URL).rstrip("/")
        self.timeout = timeout or settings.SISAIRE_TIMEOUT_SECONDS
        self.session = session or requests.Session()

    def fetch_stations(self) -> list[StationRecord]:
        return [
            self._to_record(index, feature)
            for index, feature in enumerate(self._fetch_features(), start=1)
        ]

    def _fetch_features(self) -> list[dict[str, Any]]:
        features: list[dict[str, Any]] = []
        for _ in range(MAX_PAGES):
            data = self._query(offset=len(features))
            page = data.get("features")
            if not isinstance(page, list):
                raise SisaireProviderError(
                    "La respuesta de la capa de estaciones no trae 'features'."
                )
            features.extend(page)
            if not page or not data.get("exceededTransferLimit"):
                return features
        raise SisaireProviderError(
            f"La capa de estaciones devolvió más de {MAX_PAGES} páginas; se suspende la carga."
        )

    def _query(self, offset: int) -> dict[str, Any]:
        params: dict[str, str | int] = {
            "where": "1=1",
            "outFields": ",".join(FIELDS),
            "returnGeometry": "true",
            "outSR": "4326",  # La capa está en MAGNA-SIRGAS (EPSG:4686); ArcGIS la transforma.
            "orderByFields": "objectid",
            "resultOffset": offset,
            "f": "json",
        }
        try:
            response = self.session.get(
                f"{self.layer_url}/query",
                params=params,
                timeout=self.timeout,
                headers={"User-Agent": USER_AGENT},
            )
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as exc:
            raise SisaireProviderError(
                f"No se pudo consultar la capa de estaciones del IDEAM: {exc}"
            ) from exc
        except ValueError as exc:
            raise SisaireProviderError(
                "La capa de estaciones del IDEAM no respondió en formato JSON."
            ) from exc
        if not isinstance(data, dict):
            raise SisaireProviderError("Respuesta inesperada de la capa de estaciones del IDEAM.")
        # ArcGIS informa los errores con HTTP 200 y un objeto "error".
        if "error" in data:
            error = data["error"] or {}
            raise SisaireProviderError(
                f"La capa de estaciones del IDEAM respondió con error "
                f"{error.get('code', '')}: {error.get('message', 'sin detalle')}"
            )
        return data

    @staticmethod
    def _to_record(index: int, feature: dict[str, Any]) -> StationRecord:
        attributes = feature.get("attributes") or {}
        geometry = feature.get("geometry") or {}
        label = f"Estación {attributes.get('id_est') or f'en la posición {index}'}"
        try:
            longitude = float(geometry["x"])
            latitude = float(geometry["y"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SisaireProviderError(f"{label}: sin coordenadas válidas.") from exc
        return StationRecord(
            code=_text(attributes.get("id_est")),
            name=_text(attributes.get("nom_est")),
            municipality=_text(attributes.get("nom_mpio")),
            department=_text(attributes.get("nom_dpto")),
            status="",  # La capa no informa el estado de operación.
            latitude=latitude,
            longitude=longitude,
            last_updated=None,  # La capa no tiene fecha de edición por estación.
            municipality_code=_text(attributes.get("cod_mpio")),
            station_type=_text(attributes.get("tipo_est")),
            variables=_variables(attributes.get("var_mide")),
            network=_text(attributes.get("sis_vig")),
            detail_url=_detail_url(attributes.get("url_sisaire")),
        )
