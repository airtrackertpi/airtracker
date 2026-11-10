import json
import math
from datetime import UTC, datetime, timedelta, timezone

import pytest

from apps.hysplit.params import (
    InvalidParamsError,
    TrajectoryParams,
    meteorology_kind,
    round_coordinate,
)
from apps.hysplit.tests.helpers import REFERENCE_NOW, make_params


@pytest.mark.parametrize(
    ("value", "decimals", "expected"),
    [
        (4.615, 2, 4.62),  # el medio se redondea hacia arriba en magnitud
        (4.6149, 2, 4.61),
        (-74.0817, 2, -74.08),
        (-74.085, 2, -74.09),
        (4.6097, 3, 4.61),
        (4.6097, 0, 5.0),
    ],
)
def test_round_coordinate(value, decimals, expected):
    assert round_coordinate(value, decimals) == expected


def test_round_coordinate_never_returns_negative_zero():
    assert math.copysign(1, round_coordinate(-0.001, 2)) == 1


def test_points_less_than_a_kilometer_apart_share_cache_key():
    a = make_params(latitude=4.6097, longitude=-74.0817)
    b = make_params(latitude=4.6123, longitude=-74.0751)

    assert (a.latitude, a.longitude) == (4.61, -74.08)
    assert a.cache_key() == b.cache_key()


def test_coordinate_precision_is_configurable():
    a = make_params(latitude=4.6097, longitude=-74.0817, coord_decimals=3)
    b = make_params(latitude=4.6123, longitude=-74.0751, coord_decimals=3)

    assert a.cache_key() != b.cache_key()


def test_equivalent_requests_are_normalized_to_the_same_run():
    colombia = timezone(timedelta(hours=-5))
    variant = make_params(
        heights_m=[1500, 500, 500],
        dataset="gdas1",
        direction="BACKWARD",
        # 13:45 en Colombia = 18:45 UTC, que se trunca a las 18:00 UTC.
        start_time=datetime(2025, 2, 10, 13, 45, tzinfo=colombia),
    )

    assert variant == make_params()
    assert variant.cache_key() == make_params().cache_key()


def test_arch_is_an_alias_of_gdas1():
    assert make_params(dataset="ARCH").dataset == "GDAS1"


@pytest.mark.parametrize(
    "change",
    [
        {"direction": "forward"},
        {"duration_hours": 48},
        {"heights_m": [500]},
        {"dataset": "GFS"},
        {"start_time": datetime(2025, 2, 10, 19, tzinfo=UTC)},
        {"latitude": 4.70},
    ],
)
def test_any_relevant_change_produces_a_new_key(change):
    assert make_params(**change).cache_key() != make_params().cache_key()


def test_canonical_form_and_key_are_stable():
    params = make_params()

    assert params.canonical() == {
        "run_type": "trajectory",
        "latitude": 4.61,
        "longitude": -74.08,
        "start_time": "2025-02-10T18:00Z",
        "direction": "backward",
        "duration_hours": 24,
        "heights_m": [500, 1500],
        "dataset": "GDAS1",
        "vertical_motion": "actual",
        "endpoint_interval_minutes": 60,
    }
    payload = json.dumps(params.canonical(), sort_keys=True, separators=(",", ":"))
    assert len(params.cache_key()) == 64
    assert TrajectoryParams.from_canonical(json.loads(payload)) == params


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"latitude": 91}, "latitude"),
        ({"longitude": -181}, "longitude"),
        ({"direction": "arriba"}, "direction"),
        ({"duration_hours": 0}, "duration_hours"),
        ({"duration_hours": 121}, "duration_hours"),
        ({"heights_m": []}, "heights_m"),
        ({"heights_m": [100, 200, 300, 400]}, "heights_m"),
        ({"heights_m": [20000]}, "heights_m"),
        ({"dataset": "HRRR"}, "dataset"),
        ({"start_time": datetime(2025, 2, 10, 18)}, "start_time"),  # sin zona horaria
        ({"start_time": datetime(2004, 11, 30, tzinfo=UTC)}, "start_time"),
        # GDAS1 es archivo: el periodo simulado debe haber terminado.
        (
            {"start_time": datetime(2025, 2, 28, 12, tzinfo=UTC), "direction": "forward"},
            "start_time",
        ),
        ({"dataset": "GFS", "start_time": REFERENCE_NOW + timedelta(days=20)}, "start_time"),
    ],
)
def test_invalid_parameters_are_reported_by_field(change, field):
    with pytest.raises(InvalidParamsError) as info:
        make_params(**change)

    assert field in info.value.errors


def test_period_depends_on_direction():
    start = datetime(2025, 2, 10, 18, tzinfo=UTC)

    assert make_params().period == (start - timedelta(hours=24), start)
    assert make_params(direction="forward").period == (start, start + timedelta(hours=24))


def test_archive_runs_on_past_dates_never_expire():
    assert make_params().expires_at(REFERENCE_NOW, forecast_ttl_hours=6) is None


def test_forecast_runs_expire_after_configured_ttl():
    expires = make_params(dataset="GFS").expires_at(REFERENCE_NOW, forecast_ttl_hours=6)

    assert expires == REFERENCE_NOW + timedelta(hours=6)


@pytest.mark.parametrize(
    ("dataset", "expected"), [("GDAS1", "archive"), ("GFS", "forecast"), ("GFS0P25", "forecast")]
)
def test_meteorology_kind_distinguishes_forecast_from_archive(dataset, expected):
    assert meteorology_kind(dataset) == expected
