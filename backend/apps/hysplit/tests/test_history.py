from datetime import UTC, datetime

import pytest

from apps.boundaries.tests.helpers import make_division
from apps.hysplit.services import request_run
from apps.hysplit.tests.helpers import make_params

pytestmark = pytest.mark.django_db


@pytest.fixture
def runs(mock_mode, enqueued):
    boyaca = make_division("15", "BOYACÁ", (-74.5, 5.0, -72.0, 7.0))
    bogota_dep = make_division("11", "BOGOTÁ, D.C.", (-74.3, 4.4, -73.9, 4.9))
    make_division("15407", "VILLA DE LEYVA", (-73.6, 5.6, -73.5, 5.7), boyaca)
    make_division("11001", "BOGOTÁ, D.C.", (-74.3, 4.4, -73.9, 4.9), bogota_dep)
    # Bogotá: retro desde el 10/02/2025; Villa de Leyva: adelante desde el 20/02/2025.
    bogota = request_run(make_params()).run
    leyva = request_run(
        make_params(
            latitude=5.63,
            longitude=-73.52,
            direction="forward",
            start_time=datetime(2025, 2, 20, 12, tzinfo=UTC),
        )
    ).run
    sea = request_run(make_params(latitude=12.5, longitude=-80.0)).run  # fuera de Colombia
    return {"bogota": bogota, "leyva": leyva, "sea": sea}


def ids(client, **params):
    response = client.get("/api/runs/", params)
    assert response.status_code == 200, response.content
    return [run["id"] for run in response.json()["results"]]


def test_history_shows_the_origin_municipality(client, runs):
    results = {run["id"]: run for run in client.get("/api/runs/").json()["results"]}

    assert results[runs["bogota"].pk]["origin_place"] == "BOGOTÁ, D.C."
    assert results[runs["leyva"].pk]["origin_place"] == "VILLA DE LEYVA (BOYACÁ)"
    assert results[runs["sea"].pk]["origin_place"] is None


def test_history_filters_by_place_without_accents_and_by_department(client, runs):
    assert ids(client, place="bogota") == [runs["bogota"].pk]
    assert ids(client, place="Boyaca") == [runs["leyva"].pk]
    assert ids(client, place="leyva boyacá") == [runs["leyva"].pk]
    assert ids(client, place="cali") == []


def test_history_filters_by_direction_and_start_date(client, runs):
    assert ids(client, direction="forward") == [runs["leyva"].pk]
    assert ids(client, start_from="2025-02-20") == [runs["leyva"].pk]
    assert sorted(ids(client, start_to="2025-02-10")) == sorted(
        [runs["bogota"].pk, runs["sea"].pk]
    )


def test_history_rejects_invalid_filters(client, runs):
    assert client.get("/api/runs/", {"start_from": "10/02/2025"}).status_code == 400
    assert client.get("/api/runs/", {"direction": "up"}).status_code == 400


def test_history_page_size_allows_loading_more(client, runs):
    first = client.get("/api/runs/", {"page_size": 2}).json()
    assert first["count"] == 3
    assert len(first["results"]) == 2
    assert first["next"] is not None

    assert len(client.get("/api/runs/", {"page_size": 4}).json()["results"]) == 3
