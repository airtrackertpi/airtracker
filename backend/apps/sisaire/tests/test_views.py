import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db

URL = "/api/stations/"


@pytest.fixture
def sample_stations(settings):
    settings.SISAIRE_MODE = "fixture"
    call_command("sync_stations")


def test_lists_current_stations_flagged_as_examples(client, sample_stations):
    response = client.get(URL)

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert body["metadata"]["is_example_data"] is True
    assert body["metadata"]["last_sync"] is not None
    assert body["metadata"]["count"] == len(body["features"]) >= 10
    first = body["features"][0]
    assert first["geometry"]["type"] == "Point"
    expected = {"code", "name", "municipality", "status", "last_updated", "station_type"}
    assert expected | {"variables", "network", "detail_url"} <= set(first["properties"])


def test_filters_by_bbox(client, sample_stations):
    # Rectángulo alrededor de Bogotá: solo las dos estaciones de ejemplo de la ciudad.
    response = client.get(URL, {"bbox": "-74.3,4.4,-73.9,4.9"})

    codes = {f["properties"]["code"] for f in response.json()["features"]}
    assert codes == {"EJEMPLO-001", "EJEMPLO-002"}


def test_invalid_bbox_returns_400(client, sample_stations):
    response = client.get(URL, {"bbox": "a,b,c,d"})

    assert response.status_code == 400
