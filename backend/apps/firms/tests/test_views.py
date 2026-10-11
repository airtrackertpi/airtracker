import re

import pytest
import responses

from apps.firms.tests.samples import VIIRS_CSV

URL = "/api/hotspots/"
VALID = {
    "bbox": "-73,3,-70,7",
    "start": "2025-02-10",
    "end": "2025-02-10",
    "sources": "VIIRS_SNPP_NRT",
}


@pytest.fixture
def firms_settings(settings):
    settings.FIRMS_MAP_KEY = "SECRET"
    settings.FIRMS_BASE_URL = "https://firms.test"
    return settings


@pytest.mark.django_db
def test_without_map_key_returns_503(client, settings):
    settings.FIRMS_MAP_KEY = ""

    response = client.get(URL, VALID)

    assert response.status_code == 503
    assert "FIRMS_MAP_KEY" in response.json()["detail"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"bbox": "-73,3,-70"}, "bbox"),
        ({"bbox": "-110,-40,-30,20"}, "bbox"),  # área mayor al máximo
        ({"end": "2999-01-01"}, "end"),
        ({"start": "2025-02-12"}, "end"),  # inicio posterior al fin
        ({"sources": "OTRA_FUENTE"}, "sources"),
    ],
)
def test_invalid_parameters_return_400(client, firms_settings, changes, field):
    response = client.get(URL, {**VALID, **changes})

    assert response.status_code == 400
    assert field in response.json()


@pytest.mark.django_db
@responses.activate
def test_returns_geojson_feature_collection(client, firms_settings):
    responses.get(
        re.compile(r"https://firms\.test/api/area/csv/SECRET/VIIRS_SNPP_NRT/.*"), body=VIIRS_CSV
    )

    response = client.get(URL, VALID)

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) == 2
    assert body["metadata"]["downloaded_blocks"] == 1
    assert body["features"][0]["properties"]["source"] == "VIIRS_SNPP_NRT"
    assert len(responses.calls) == 1
