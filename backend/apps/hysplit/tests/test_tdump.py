from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from apps.hysplit.synthetic import synthetic_tdump
from apps.hysplit.tdump import TdumpParseError, parse_tdump
from apps.hysplit.tests.helpers import make_params
from apps.hysplit.tests.samples import TDUMP_SAMPLE


def test_parse_reads_header_and_points():
    tdump = parse_tdump(TDUMP_SAMPLE)

    assert tdump.direction == "BACKWARD"
    assert tdump.met_models == ["GDAS1"]
    assert tdump.diagnostic_names == ["PRESSURE"]
    assert [t.start_height_m for t in tdump.trajectories] == [500.0, 1500.0]

    first = tdump.trajectories[0]
    assert [p.age_hours for p in first.points] == [0.0, -1.0, -2.0]
    assert first.points[0].timestamp == datetime(2025, 2, 10, 18, tzinfo=UTC)
    assert first.points[2].timestamp == datetime(2025, 2, 10, 16, tzinfo=UTC)
    middle = first.points[1]
    assert (middle.latitude, middle.longitude, middle.height_m) == (4.632, -73.951, 487.2)
    assert middle.pressure_hpa == 753.0


def test_synthetic_output_is_valid_tdump_matching_the_request():
    params = make_params(heights_m=[500, 1000, 1500], duration_hours=48)

    tdump = parse_tdump(synthetic_tdump(params))

    assert tdump.direction == "BACKWARD"
    assert [t.start_height_m for t in tdump.trajectories] == [500.0, 1000.0, 1500.0]
    for trajectory in tdump.trajectories:
        assert len(trajectory.points) == 49
        origin, last = trajectory.points[0], trajectory.points[-1]
        assert (origin.latitude, origin.longitude) == (params.latitude, params.longitude)
        assert origin.timestamp == params.start_time
        assert last.timestamp == params.start_time - timedelta(hours=48)
        # Con viento del este, una retrotrayectoria viene del oriente.
        assert last.longitude > origin.longitude


def test_synthetic_output_is_deterministic():
    assert synthetic_tdump(make_params()) == synthetic_tdump(make_params())


def test_invalid_text_raises():
    with pytest.raises(TdumpParseError):
        parse_tdump("esto no es un tdump")


def test_truncated_point_line_raises():
    truncated = TDUMP_SAMPLE + "     1     1    25     2    10    15\n"

    with pytest.raises(TdumpParseError, match="incompleta"):
        parse_tdump(truncated)


def test_parses_a_real_tdump_from_the_ready_web_api():
    # Retrotrayectoria real (GDAS1) desde Bogotá, 20/02/2025 18 UTC, 48 h, 3 alturas.
    text = (Path(__file__).parent / "data" / "ready_tdump_bogota_2025022018.txt").read_text()

    parsed = parse_tdump(text)

    assert [t.start_height_m for t in parsed.trajectories] == [500.0, 1000.0, 1500.0]
    assert all(len(t.points) == 49 for t in parsed.trajectories)
    first, last = parsed.trajectories[0].points[0], parsed.trajectories[0].points[-1]
    assert (first.latitude, first.longitude) == (4.61, -74.08)
    assert first.timestamp == datetime(2025, 2, 20, 18, tzinfo=UTC)
    assert last.timestamp == datetime(2025, 2, 18, 18, tzinfo=UTC)
    assert last.age_hours == -48
