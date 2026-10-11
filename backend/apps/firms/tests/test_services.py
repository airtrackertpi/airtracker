from datetime import UTC, date, datetime

import pytest
from django.contrib.gis.geos import Point
from django.core.cache import cache

from apps.core.geo import BBox
from apps.core.models import ApiLog
from apps.firms.client import FirmsError, HotspotRecord
from apps.firms.models import FireHotspot
from apps.firms.services import HotspotQuery, ensure_hotspots, query_hotspots

TODAY = date(2025, 3, 1)
DAY = date(2025, 2, 10)


def make_record(source="VIIRS_SNPP_NRT", lat=4.5, lon=-73.9, frp=5.0) -> HotspotRecord:
    return HotspotRecord(
        source=source,
        latitude=lat,
        longitude=lon,
        acquired_at=datetime(2025, 2, 10, 5, 42, tzinfo=UTC),
        satellite="N",
        instrument="VIIRS",
        confidence="n",
        brightness=330.0,
        frp=frp,
        daynight="N",
        version="2.0NRT",
    )


class FakeFirmsClient:
    def __init__(self, records=None, failing_sources=()):
        self.records = records if records is not None else [make_record()]
        self.failing_sources = set(failing_sources)
        self.calls = []

    def fetch_area(self, source, bbox, start, days):
        self.calls.append((source, str(bbox), start, days))
        if source in self.failing_sources:
            raise FirmsError("Servicio no disponible", status_code=503)
        return [r for r in self.records if r.source == source]


def make_query(sources=("VIIRS_SNPP_NRT",)) -> HotspotQuery:
    return HotspotQuery(
        bbox=BBox(-75.3, 3.2, -72.6, 6.1), start=DAY, end=DAY, sources=list(sources)
    )


@pytest.mark.django_db
def test_stores_detections_and_audits_each_call():
    client = FakeFirmsClient()

    summary = ensure_hotspots(make_query(), client=client, today=TODAY)

    assert summary.downloaded_blocks == 1
    assert FireHotspot.objects.count() == 1
    log = ApiLog.objects.get()
    assert log.service == ApiLog.Service.FIRMS
    assert log.success
    # El área se amplía a grados enteros para reutilizar la consulta.
    assert log.request_params["bbox"] == "-76,3,-72,7"
    assert client.calls[0][1] == "-76,3,-72,7"


@pytest.mark.django_db
def test_repeated_query_is_served_from_cache():
    client = FakeFirmsClient()

    ensure_hotspots(make_query(), client=client, today=TODAY)
    summary = ensure_hotspots(make_query(), client=client, today=TODAY)

    assert summary.cached_blocks == 1
    assert summary.downloaded_blocks == 0
    assert len(client.calls) == 1
    assert ApiLog.objects.count() == 1


@pytest.mark.django_db
def test_duplicated_detection_is_stored_once_and_updated():
    ensure_hotspots(
        make_query(),
        client=FakeFirmsClient(records=[make_record(), make_record()]),
        today=TODAY,
    )
    cache.clear()
    ensure_hotspots(make_query(), client=FakeFirmsClient([make_record(frp=9.5)]), today=TODAY)

    assert FireHotspot.objects.count() == 1
    assert FireHotspot.objects.get().frp == 9.5


@pytest.mark.django_db
def test_partial_failure_returns_warnings():
    client = FakeFirmsClient(failing_sources={"MODIS_NRT"})

    summary = ensure_hotspots(
        make_query(sources=("VIIRS_SNPP_NRT", "MODIS_NRT")), client=client, today=TODAY
    )

    assert summary.downloaded_blocks == 1
    assert len(summary.failed_blocks) == 1
    assert ApiLog.objects.filter(success=False).count() == 1


@pytest.mark.django_db
def test_total_failure_raises():
    client = FakeFirmsClient(failing_sources={"VIIRS_SNPP_NRT"})

    with pytest.raises(FirmsError):
        ensure_hotspots(make_query(), client=client, today=TODAY)


@pytest.mark.django_db
def test_query_filters_by_area_dates_and_sources():
    def create(source="VIIRS_SNPP_NRT", lat=4.5, lon=-73.9, when=None):
        when = when or datetime(2025, 2, 10, 5, 42, tzinfo=UTC)
        return FireHotspot.objects.create(
            source=source,
            acquired_at=when,
            latitude=lat,
            longitude=lon,
            location=Point(lon, lat, srid=4326),
        )

    inside = create()
    create(lat=10.0, lon=-60.0)  # fuera del área
    create(when=datetime(2025, 2, 11, 0, 0, tzinfo=UTC))  # fuera de las fechas
    create(source="MODIS_NRT")  # otra fuente

    features, truncated = query_hotspots(make_query())

    assert [f["id"] for f in features] == [inside.pk]
    assert features[0]["geometry"] == {"type": "Point", "coordinates": [-73.9, 4.5]}
    assert features[0]["properties"]["acquired_at"] == "2025-02-10T05:42:00Z"
    assert not truncated
