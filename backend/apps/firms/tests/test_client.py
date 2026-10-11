import re
from datetime import UTC, date, datetime, timedelta

import pytest
import requests
import responses

from apps.core.geo import BBox
from apps.firms.client import (
    FirmsClient,
    FirmsError,
    FirmsNotConfiguredError,
    aligned_blocks,
    parse_area_csv,
)
from apps.firms.tests.samples import MODIS_CSV, VIIRS_CSV, VIIRS_HEADER

BASE_URL = "https://firms.test"


def test_parse_viirs_pads_time_and_reads_brightness():
    records = parse_area_csv(VIIRS_CSV, "VIIRS_SNPP_NRT")

    assert len(records) == 2
    first = records[0]
    assert first.acquired_at == datetime(2025, 2, 10, 5, 42, tzinfo=UTC)
    assert (first.latitude, first.longitude) == (4.12345, -72.5)
    assert first.brightness == 330.5
    assert first.confidence == "n"
    assert first.source == "VIIRS_SNPP_NRT"


def test_parse_modis_uses_brightness_column():
    (record,) = parse_area_csv(MODIS_CSV, "MODIS_NRT")

    assert record.brightness == 320.4
    assert record.confidence == "78"
    assert record.acquired_at == datetime(2025, 2, 11, 3, 15, tzinfo=UTC)


def test_parse_header_only_returns_no_records():
    assert parse_area_csv(VIIRS_HEADER + "\n", "VIIRS_SNPP_NRT") == []


def test_parse_plain_text_error_raises():
    with pytest.raises(FirmsError, match="Invalid MAP_KEY"):
        parse_area_csv("Invalid MAP_KEY.", "MODIS_NRT")


def test_parse_skips_malformed_rows():
    text = VIIRS_CSV + "no-es-numero,-71,300,0,0,2025-02-10,0100,N,VIIRS,n,2.0NRT,290,1,N\n"

    assert len(parse_area_csv(text, "VIIRS_SNPP_NRT")) == 2


def test_aligned_blocks_cover_range_without_passing_today():
    start, end, today = date(2025, 2, 8), date(2025, 2, 21), date(2025, 2, 21)

    blocks = aligned_blocks(start, end, today)

    covered = {block + timedelta(days=i) for block, days in blocks for i in range(days)}
    requested = {start + timedelta(days=i) for i in range((end - start).days + 1)}
    assert requested <= covered
    assert all(1 <= days <= 5 for _, days in blocks)
    assert max(covered) == today


def test_aligned_blocks_are_reused_by_overlapping_ranges():
    today = date(2025, 6, 1)
    month = set(aligned_blocks(date(2025, 2, 1), date(2025, 2, 28), today))

    assert set(aligned_blocks(date(2025, 2, 9), date(2025, 2, 12), today)) <= month
    assert set(aligned_blocks(date(2025, 2, 10), date(2025, 2, 10), today)) <= month


def test_client_requires_map_key():
    with pytest.raises(FirmsNotConfiguredError):
        FirmsClient("", BASE_URL, timeout=5)


@responses.activate
def test_fetch_area_uses_documented_url():
    responses.get(
        f"{BASE_URL}/api/area/csv/SECRET/VIIRS_SNPP_NRT/-80,-5,-66,14/5/2025-02-10",
        body=VIIRS_CSV,
    )
    client = FirmsClient("SECRET", BASE_URL, timeout=5)

    records = client.fetch_area("VIIRS_SNPP_NRT", BBox(-80, -5, -66, 14), date(2025, 2, 10), 5)

    assert len(records) == 2


def test_fetch_area_rejects_more_than_five_days():
    client = FirmsClient("SECRET", BASE_URL, timeout=5)

    with pytest.raises(ValueError):
        client.fetch_area("MODIS_NRT", BBox(-80, -5, -66, 14), date(2025, 2, 10), 6)


@responses.activate
def test_connection_errors_never_expose_map_key():
    responses.get(
        re.compile(rf"{BASE_URL}/.*"),
        body=requests.ConnectionError("Max retries exceeded with url: /api/area/csv/SECRET/"),
    )
    client = FirmsClient("SECRET", BASE_URL, timeout=5)

    with pytest.raises(FirmsError) as info:
        client.fetch_area("MODIS_NRT", BBox(-80, -5, -66, 14), date(2025, 2, 10), 1)

    assert "SECRET" not in str(info.value)
    assert info.value.__cause__ is None


@responses.activate
def test_http_errors_report_status_without_map_key():
    responses.get(re.compile(rf"{BASE_URL}/.*"), status=500, body="Fallo con SECRET")
    client = FirmsClient("SECRET", BASE_URL, timeout=5)

    with pytest.raises(FirmsError) as info:
        client.fetch_area("MODIS_NRT", BBox(-80, -5, -66, 14), date(2025, 2, 10), 1)

    assert info.value.status_code == 500
    assert "SECRET" not in str(info.value)
