import pytest


@pytest.mark.django_db
def test_health_reports_ok_and_modes(client, settings):
    settings.HYSPLIT_MODE = "mock"
    settings.SISAIRE_MODE = "fixture"

    response = client.get("/api/health/")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok", "redis": "ok"}
    assert body["modes"] == {"hysplit": "mock", "sisaire": "fixture"}
