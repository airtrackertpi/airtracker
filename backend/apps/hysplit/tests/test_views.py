import pytest

from apps.hysplit.tests.helpers import run_to_completion
from apps.hysplit.throttles import RunCreateRateThrottle

URL = "/api/runs/"


def payload(**overrides) -> dict:
    data = {
        "latitude": 4.6097,
        "longitude": -74.0817,
        "start_date": "2025-02-10",
        "start_hour": 18,
        "direction": "backward",
        "duration_hours": 24,
        "heights_m": [500, 1500],
        "dataset": "GDAS1",
    }
    data.update(overrides)
    return data


def post(client, **overrides):
    return client.post(URL, payload(**overrides), content_type="application/json")


@pytest.mark.django_db
def test_post_creates_run_with_normalized_parameters(client, mock_mode, enqueued):
    response = post(client)

    assert response.status_code == 202
    body = response.json()
    assert body["outcome"] == "created"
    run = body["run"]
    assert (run["latitude"], run["longitude"]) == (4.61, -74.08)
    assert run["status"] == "queued"
    assert run["status_display"] == "En cola"
    assert run["period_start"] == "2025-02-09T18:00:00Z"
    assert run["period_end"] == "2025-02-10T18:00:00Z"


@pytest.mark.django_db
def test_repeated_post_is_a_cache_hit(client, mock_mode, enqueued):
    run_id = post(client).json()["run"]["id"]
    run_to_completion(run_id)

    response = post(client)

    assert response.status_code == 200
    assert response.json()["outcome"] == "cache_hit"
    assert response.json()["run"]["id"] == run_id


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"start_date": "2999-01-01"}, "start_date"),  # GDAS1 solo tiene fechas pasadas
        ({"heights_m": [100, 200, 300, 400]}, "heights_m"),
        ({"dataset": "HRRR"}, "dataset"),
        ({"start_hour": 24}, "start_hour"),
        ({"latitude": 95}, "latitude"),
    ],
)
def test_invalid_post_returns_field_errors(client, mock_mode, enqueued, changes, field):
    response = post(client, **changes)

    assert response.status_code == 400
    assert field in response.json()


@pytest.mark.django_db
def test_post_without_quota_returns_429(client, mock_mode, enqueued):
    mock_mode.HYSPLIT_DAILY_LIMIT = 0

    response = post(client)

    assert response.status_code == 429
    assert "límite diario" in response.json()["detail"]


@pytest.mark.django_db
def test_post_is_rate_limited_per_ip(client, mock_mode, enqueued, monkeypatch):
    monkeypatch.setattr(RunCreateRateThrottle, "THROTTLE_RATES", {"runs_create": "2/hour"})

    statuses = [post(client, duration_hours=hours).status_code for hours in (6, 12, 18)]

    assert statuses == [202, 202, 429]
    assert client.get(URL).status_code == 200  # la consulta del histórico no se limita


@pytest.mark.django_db
def test_detail_and_history(client, mock_mode, enqueued):
    run_id = post(client).json()["run"]["id"]

    detail = client.get(f"{URL}{run_id}/")
    history = client.get(URL)

    assert detail.status_code == 200
    assert detail.json()["id"] == run_id
    assert detail.json()["meteorology"] == "archive"  # GDAS1
    assert history.json()["count"] == 1
    assert history.json()["results"][0]["id"] == run_id


@pytest.mark.django_db
def test_trajectories_are_available_only_after_completion(client, mock_mode, enqueued):
    run_id = post(client).json()["run"]["id"]

    pending = client.get(f"{URL}{run_id}/trajectories/")
    run_to_completion(run_id)
    completed = client.get(f"{URL}{run_id}/trajectories/")

    assert pending.status_code == 409
    assert completed.status_code == 200
    assert completed.json()["metadata"]["meteorology"] == "archive"
    body = completed.json()
    lines = [f for f in body["features"] if f["properties"]["kind"] == "trajectory"]
    nodes = [f for f in body["features"] if f["properties"]["kind"] == "node"]
    assert len(lines) == 2
    assert len(nodes) == 2 * 25
    assert {"timestamp", "altitude_m", "pressure_hpa", "height_m"} <= set(nodes[0]["properties"])
    assert body["metadata"]["simulated"] is True
    assert "simulada" in body["metadata"]["attribution"]


@pytest.mark.django_db
def test_quota_endpoint(client, mock_mode):
    body = client.get("/api/hysplit/quota/").json()

    assert body["used"] == 0
    assert body["limit"] == 250
    assert body["simulated"] is True
    assert body["can_submit"] is True
