from datetime import UTC, datetime
from pathlib import Path

import pytest

from apps.hysplit.meteorology import gdas1_file_name, met_files, run_met_files
from apps.hysplit.services import request_run
from apps.hysplit.synthetic import synthetic_tdump
from apps.hysplit.tdump import MetGrid, parse_tdump
from apps.hysplit.tests.helpers import make_params, run_to_completion

READY_TDUMP = Path(__file__).parent / "data" / "ready_tdump_bogota_2025022018.txt"


def utc(*args):
    return datetime(*args, tzinfo=UTC)


@pytest.mark.parametrize(
    ("model", "start", "expected"),
    [
        ("GDAS", utc(2025, 2, 15), "gdas1.feb25.w3"),
        ("GDAS1", utc(2026, 11, 1), "gdas1.nov26.w1"),
        ("GDAS", utc(2026, 10, 29), "gdas1.oct26.w5"),
        ("GDAS", utc(2026, 11, 16), None),  # no empieza una semana (p. ej. current7days)
        ("GDAS", utc(2026, 11, 15, 6), None),
        ("GFS", utc(2026, 11, 15), None),
    ],
)
def test_gdas1_weekly_file_name(model, start, expected):
    assert gdas1_file_name(MetGrid(model, start)) == expected


def test_real_ready_output_reports_the_weekly_file():
    tdump = parse_tdump(READY_TDUMP.read_text(encoding="utf-8"))

    (file,) = met_files(tdump, computed_at=utc(2026, 11, 12))

    assert file.label == "gdas1.feb25.w3"
    assert file.nodes == sum(len(t.points) for t in tdump.trajectories)


def test_recent_week_may_have_used_current7days():
    tdump = parse_tdump(READY_TDUMP.read_text(encoding="utf-8"))

    # La semana del 15 al 21 de febrero termina el 22; el archivo semanal pudo no existir aún.
    (file,) = met_files(tdump, computed_at=utc(2025, 2, 22, 12))

    assert file.maybe_current7days
    assert file.label == "gdas1.feb25.w3 (o current7days)"


def test_run_crossing_two_weeks_lists_both_files_with_their_nodes():
    # Retrotrayectoria de 48 h desde el 9 de febrero a las 12 UTC: del 7 al 9 (w1 y w2).
    params = make_params(start_time=utc(2025, 2, 9, 12), duration_hours=48, heights_m=[500])

    files = met_files(parse_tdump(synthetic_tdump(params)), computed_at=utc(2025, 3, 1))

    assert [f.name for f in files] == ["gdas1.feb25.w1", "gdas1.feb25.w2"]
    assert sum(f.nodes for f in files) == 49


def test_forecast_run_reports_model_and_start(mock_mode, enqueued, db):
    params = make_params(dataset="GFS", start_time=utc(2025, 3, 1, 12), direction="forward")
    run = request_run(params).run
    run_to_completion(run.pk)
    run.refresh_from_db()

    (file,) = run_met_files(run)

    assert file.name is None
    assert file.label == "GFS desde 2025-03-01 12 UTC"


def test_trajectories_endpoint_includes_the_files(client, mock_mode, enqueued, db):
    run = request_run(make_params()).run
    run_to_completion(run.pk)

    summary = client.get(f"/api/runs/{run.pk}/trajectories/").json()["metadata"]["summary"]

    assert [f["name"] for f in summary["meteorology_files"]] == ["gdas1.feb25.w2"]
