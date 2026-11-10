import json
from pathlib import Path

import pytest
import requests
from django.core.exceptions import ImproperlyConfigured

from apps.sisaire.providers import (
    ArcgisSisaireProvider,
    FixtureSisaireProvider,
    SisaireProviderError,
    get_sisaire_provider,
)
from apps.sisaire.services import validate_records

# Respuesta real de la capa "Estaciones Calidad del Aire" (3 de 320 estaciones,
# consultada el 2026-11-08) para probar el proveedor sin red.
ARCGIS_SAMPLE = json.loads(
    (Path(__file__).parent / "arcgis_sample.json").read_text(encoding="utf-8")
)
LAYER_URL = "https://gis.example/rest/services/x/FeatureServer/0"


class FakeResponse:
    def __init__(self, payload=None, status=200, text=None):
        self.payload = payload
        self.status_code = status
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Error")

    def json(self):
        if self.text is not None:
            return json.loads(self.text)
        return self.payload


class FakeSession:
    """Devuelve las respuestas en orden y guarda los parámetros de cada consulta."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def arcgis(*responses) -> tuple[ArcgisSisaireProvider, FakeSession]:
    session = FakeSession(*responses)
    return ArcgisSisaireProvider(layer_url=LAYER_URL, timeout=5, session=session), session


# --- Capa del IDEAM (ArcGIS) ------------------------------------------------------


def test_arcgis_maps_layer_fields_to_station_records():
    provider, session = arcgis(FakeResponse(ARCGIS_SAMPLE))

    records = {record.code: record for record in provider.fetch_stations()}

    assert set(records) == {"32048", "31877", "32043"}
    cajica = records["31877"]
    assert cajica.name == "CAJICA - UMNG"
    assert cajica.municipality == "CAJICÁ"
    assert cajica.municipality_code == "25126"
    assert cajica.department == "CUNDINAMARCA"
    assert cajica.station_type == "Fija"
    assert cajica.variables == "PM10, SO2, CO, PM2.5, NO2"
    assert cajica.detail_url.endswith("ficha_tecnica_estacion.xhtml?id=31877")
    assert cajica.latitude == pytest.approx(4.9237, abs=1e-3)
    assert cajica.longitude == pytest.approx(-74.0533, abs=1e-3)
    assert cajica.status == "" and cajica.last_updated is None
    assert records["32043"].station_type == "Indicativa"
    # El sistema de vigilancia trae espacios sobrantes en la capa.
    assert not records["32048"].network.endswith(" ")
    assert validate_records(list(records.values()))


def test_arcgis_asks_for_wgs84_and_the_needed_fields():
    provider, session = arcgis(FakeResponse(ARCGIS_SAMPLE))

    provider.fetch_stations()

    call = session.calls[0]
    assert call["url"] == f"{LAYER_URL}/query"
    assert call["params"]["outSR"] == "4326"
    assert call["params"]["f"] == "json"
    assert "id_est" in call["params"]["outFields"]
    assert call["timeout"] == 5


def test_arcgis_follows_pages_when_transfer_limit_is_exceeded():
    first, second = ARCGIS_SAMPLE["features"][:2], ARCGIS_SAMPLE["features"][2:]
    provider, session = arcgis(
        FakeResponse({"features": first, "exceededTransferLimit": True}),
        FakeResponse({"features": second}),
    )

    records = provider.fetch_stations()

    assert len(records) == 3
    assert [call["params"]["resultOffset"] for call in session.calls] == [0, 2]


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (requests.ConnectionError("sin red"), "No se pudo consultar"),
        (FakeResponse(status=503), "No se pudo consultar"),
        (FakeResponse(text="<html>mantenimiento</html>"), "formato JSON"),
        (FakeResponse({"error": {"code": 499, "message": "Token Required"}}), "499"),
        (FakeResponse({"algo": []}), "features"),
    ],
)
def test_arcgis_errors_become_provider_errors(response, message):
    provider, _ = arcgis(response)

    with pytest.raises(SisaireProviderError, match=message):
        provider.fetch_stations()


def test_arcgis_station_without_geometry_is_rejected():
    feature = {"attributes": {"id_est": 99, "nom_est": "Sin punto"}, "geometry": None}
    provider, _ = arcgis(FakeResponse({"features": [feature]}))

    with pytest.raises(SisaireProviderError, match="Estación 99"):
        provider.fetch_stations()


def test_arcgis_ignores_non_https_links():
    feature = json.loads(json.dumps(ARCGIS_SAMPLE["features"][0]))
    feature["attributes"]["url_sisaire"] = "javascript:alert(1)"
    provider, _ = arcgis(FakeResponse({"features": [feature]}))

    assert provider.fetch_stations()[0].detail_url == ""


# --- Datos de ejemplo -------------------------------------------------------------


def test_sample_stations_are_valid_and_marked_as_examples():
    records = FixtureSisaireProvider().fetch_stations()

    assert len(records) >= 10
    assert validate_records(records) == records
    assert all(record.code.startswith("EJEMPLO-") for record in records)
    assert all("ejemplo" in record.name.lower() for record in records)
    assert {record.station_type for record in records} == {"Fija", "Indicativa"}


def test_unreadable_sample_file_raises(tmp_path):
    broken = tmp_path / "stations.json"
    broken.write_text("{no es json", encoding="utf-8")

    with pytest.raises(SisaireProviderError):
        FixtureSisaireProvider(broken).fetch_stations()


def test_record_without_coordinates_raises(tmp_path):
    path = tmp_path / "stations.json"
    path.write_text('{"stations": [{"code": "X", "name": "Sin ubicación"}]}', encoding="utf-8")

    with pytest.raises(SisaireProviderError, match="Registro 1"):
        FixtureSisaireProvider(path).fetch_stations()


# --- Selección del proveedor ------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "expected"),
    [("arcgis", ArcgisSisaireProvider), ("fixture", FixtureSisaireProvider)],
)
def test_provider_is_selected_by_mode(settings, mode, expected):
    settings.SISAIRE_MODE = mode

    assert isinstance(get_sisaire_provider(), expected)


@pytest.mark.parametrize("mode", ["otro", "scraper"])
def test_unknown_mode_is_rejected(settings, mode):
    settings.SISAIRE_MODE = mode

    with pytest.raises(ImproperlyConfigured):
        get_sisaire_provider()
