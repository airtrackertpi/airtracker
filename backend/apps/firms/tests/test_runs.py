from datetime import UTC, date, datetime

import pytest
from django.core.cache import cache

from apps.core.models import ApiLog
from apps.firms.client import FirmsError, HotspotRecord, parse_availability_csv
from apps.firms.runs import SourceSegment, plan_sources, run_hotspots
from apps.hysplit.services import request_run
from apps.hysplit.tests.helpers import make_params, run_to_completion

AVAILABILITY_CSV = """data_id,min_date,max_date
MODIS_NRT,2025-02-01,2025-03-01
MODIS_SP,2000-11-01,2025-01-31
VIIRS_SNPP_NRT,2025-02-10,2025-03-01
VIIRS_SNPP_SP,2012-01-20,2025-02-09
VIIRS_NOAA20_NRT,2025-01-01,2025-03-01
LANDSAT_NRT,2022-06-20,2025-03-01
"""


def test_availability_csv_is_parsed_by_source():
    availability = parse_availability_csv(AVAILABILITY_CSV)

    assert availability["VIIRS_SNPP_SP"] == (date(2012, 1, 20), date(2025, 2, 9))
    assert len(availability) == 6


def test_unexpected_availability_answer_is_an_error():
    with pytest.raises(FirmsError):
        parse_availability_csv("Invalid MAP_KEY.")


def test_each_satellite_uses_sp_where_published_and_nrt_afterwards_without_overlap():
    availability = parse_availability_csv(AVAILABILITY_CSV)

    segments = plan_sources(
        ["VIIRS_SNPP", "VIIRS_NOAA20", "MODIS"], date(2025, 2, 8), date(2025, 2, 11), availability
    )

    assert segments == [
        SourceSegment("VIIRS_SNPP_SP", date(2025, 2, 8), date(2025, 2, 9)),
        SourceSegment("VIIRS_SNPP_NRT", date(2025, 2, 10), date(2025, 2, 11)),
        # NOAA-20 sin SP en la respuesta: solo NRT.
        SourceSegment("VIIRS_NOAA20_NRT", date(2025, 2, 8), date(2025, 2, 11)),
        SourceSegment("MODIS_NRT", date(2025, 2, 8), date(2025, 2, 11)),
    ]


def test_days_without_any_source_are_left_out():
    availability = {"MODIS_SP": (date(2000, 11, 1), date(2025, 1, 31))}

    assert plan_sources(["MODIS"], date(2025, 2, 8), date(2025, 2, 9), availability) == []


def record(source, lat, lon, when) -> HotspotRecord:
    return HotspotRecord(
        source=source,
        latitude=lat,
        longitude=lon,
        acquired_at=when,
        satellite="N",
        instrument="VIIRS",
        confidence="n",
        brightness=330.0,
        frp=4.2,
        daynight="D",
        version="2.0",
    )


class StubFirmsClient:
    """Responde la disponibilidad y devuelve las mismas detecciones para cualquier área."""

    def __init__(self, records, availability=AVAILABILITY_CSV):
        self.records = records
        self.availability = availability
        self.area_calls: list[str] = []

    def fetch_availability(self):
        return parse_availability_csv(self.availability)

    def fetch_area(self, source, bbox, start, days):
        self.area_calls.append(source)
        return [r for r in self.records if r.source == source]


@pytest.fixture
def completed_run(mock_mode, enqueued, settings, db):
    settings.FIRMS_MAP_KEY = "KEY"
    settings.FIRMS_DEFAULT_SOURCES = ["VIIRS_SNPP_NRT"]
    settings.FIRMS_RUN_BUFFER_KM = 25
    run = request_run(make_params()).run  # retro 24 h desde Bogotá, inicio 10/02/2025 18 UTC
    run_to_completion(run.pk)
    run.refresh_from_db()
    return run


def test_run_hotspots_keeps_only_nearby_detections_within_the_run_hours(completed_run):
    origin = completed_run.trajectories.first().points.order_by("sequence").first()
    lat, lon = origin.location.y, origin.location.x
    near_in_window = datetime(2025, 2, 10, 6, 30, tzinfo=UTC)
    client = StubFirmsClient(
        [
            # SP hasta el 9 de febrero, NRT desde el 10: una de cada una, cerca del origen.
            record("VIIRS_SNPP_SP", lat + 0.05, lon, datetime(2025, 2, 9, 19, 0, tzinfo=UTC)),
            record("VIIRS_SNPP_NRT", lat, lon + 0.05, near_in_window),
            # Lejos de la trayectoria (unos 330 km).
            record("VIIRS_SNPP_NRT", lat + 3, lon, near_in_window),
            # Cerca, pero antes de las horas de la corrida (empieza el 9 a las 18 UTC).
            record("VIIRS_SNPP_SP", lat, lon, datetime(2025, 2, 9, 6, 0, tzinfo=UTC)),
        ]
    )

    result = run_hotspots(completed_run, client=client)

    assert result.error == ""
    assert sorted(client.area_calls) == ["VIIRS_SNPP_NRT", "VIIRS_SNPP_SP"]
    assert [item.hotspot.source for item in result.hotspots] == ["VIIRS_SNPP_SP", "VIIRS_SNPP_NRT"]
    assert all(item.distance_km < 25 for item in result.hotspots)
    assert result.sources == ["VIIRS_SNPP_SP", "VIIRS_SNPP_NRT"]
    assert ApiLog.objects.filter(operation="data_availability", success=True).count() == 1


def test_run_hotspots_reports_firms_failures_instead_of_raising(completed_run):
    class FailingClient(StubFirmsClient):
        def fetch_availability(self):
            raise FirmsError("FIRMS respondió con código 503", status_code=503)

    result = run_hotspots(completed_run, client=FailingClient([]))

    assert result.hotspots == []
    assert "503" in result.error


def test_run_hotspots_without_map_key_says_so(completed_run, settings):
    settings.FIRMS_MAP_KEY = ""

    assert "FIRMS_MAP_KEY" in run_hotspots(completed_run).error


def test_signature_changes_when_detections_change(completed_run):
    empty = run_hotspots(completed_run, client=StubFirmsClient([]))
    origin = completed_run.trajectories.first().points.order_by("sequence").first()
    one = record(
        "VIIRS_SNPP_NRT",
        origin.location.y,
        origin.location.x,
        datetime(2025, 2, 10, 6, 0, tzinfo=UTC),
    )
    cache.clear()  # caché de bloques de FIRMS
    filled = run_hotspots(completed_run, client=StubFirmsClient([one]))

    assert empty.signature != filled.signature


def test_run_hotspots_endpoint_returns_the_same_detections_as_the_export(
    client, completed_run, monkeypatch
):
    from apps.firms import runs as firms_runs

    origin = completed_run.trajectories.first().points.order_by("sequence").first()
    near = record(
        "VIIRS_SNPP_NRT",
        origin.location.y,
        origin.location.x + 0.05,
        datetime(2025, 2, 10, 6, 30, tzinfo=UTC),
    )
    monkeypatch.setattr(firms_runs, "get_firms_client", lambda: StubFirmsClient([near]))

    response = client.get(f"/api/runs/{completed_run.pk}/hotspots/")

    assert response.status_code == 200
    body = response.json()
    assert body["metadata"]["count"] == 1
    assert body["metadata"]["sources"] == ["VIIRS_SNPP_SP", "VIIRS_SNPP_NRT"]
    assert body["metadata"]["window_start"] == "2025-02-09T18:00:00Z"
    feature = body["features"][0]
    assert feature["properties"]["source"] == "VIIRS_SNPP_NRT"
    assert 0 < feature["properties"]["distance_km"] < 25


def test_run_hotspots_endpoint_uses_the_requested_radius(client, completed_run, monkeypatch):
    from apps.firms import runs as firms_runs

    origin = completed_run.trajectories.first().points.order_by("sequence").first()
    # Unos 5,5 km al occidente del origen (la retrotrayectoria viene del oriente).
    near = record(
        "VIIRS_SNPP_NRT",
        origin.location.y,
        origin.location.x - 0.05,
        datetime(2025, 2, 10, 6, 30, tzinfo=UTC),
    )
    monkeypatch.setattr(firms_runs, "get_firms_client", lambda: StubFirmsClient([near]))
    url = f"/api/runs/{completed_run.pk}/hotspots/"

    small = client.get(url, {"buffer_km": 2}).json()
    large = client.get(url, {"buffer_km": 10}).json()

    assert (small["metadata"]["buffer_km"], small["metadata"]["count"]) == (2, 0)
    assert (large["metadata"]["buffer_km"], large["metadata"]["count"]) == (10, 1)


@pytest.mark.parametrize("value", ["abc", "0", "-5", "1000", "nan"])
def test_run_hotspots_endpoint_rejects_invalid_radius(client, completed_run, value):
    response = client.get(f"/api/runs/{completed_run.pk}/hotspots/", {"buffer_km": value})

    assert response.status_code == 400
    assert "buffer_km" in response.json()


def test_run_hotspots_endpoint_requires_a_completed_run(client, mock_mode, enqueued, db):
    pending = request_run(make_params(heights_m=[700])).run

    assert client.get(f"/api/runs/{pending.pk}/hotspots/").status_code == 409
    assert client.get("/api/runs/999999/hotspots/").status_code == 404
