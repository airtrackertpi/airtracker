import pytest


@pytest.mark.django_db
def test_config_exposes_modes_options_and_limits(client, settings):
    settings.HYSPLIT_MODE = "mock"
    settings.SISAIRE_MODE = "fixture"
    settings.FIRMS_MAP_KEY = ""
    settings.HYSPLIT_COORD_DECIMALS = 2

    body = client.get("/api/config/").json()

    assert body["hysplit"]["mode"] == "mock"
    assert [d["code"] for d in body["hysplit"]["datasets"]] == ["GDAS1", "GFS", "GFS0P25"]
    assert body["hysplit"]["coord_decimals"] == 2
    assert body["hysplit"]["max_duration_hours"] == 120
    assert body["firms"]["configured"] is False
    assert "VIIRS_SNPP_NRT" in body["firms"]["sources"]
    assert body["sisaire"]["mode"] == "fixture"
    assert body["boundaries"] == {"loaded": False}
    assert body["exports"] == {"max_runs": 20}
