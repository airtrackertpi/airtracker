from datetime import UTC, datetime, timedelta

import pytest

from apps.boundaries.tests.helpers import make_division
from apps.hysplit.services import request_run, store_results
from apps.hysplit.summary import node_divisions, run_summary
from apps.hysplit.tdump import Tdump, TdumpPoint, TdumpTrajectory
from apps.hysplit.tests.helpers import make_params, run_to_completion

pytestmark = pytest.mark.django_db

START = datetime(2025, 2, 10, 18, tzinfo=UTC)


def store_line(run, lons, altitudes):
    """Guarda una trayectoria de 500 m sobre el ecuador con los nodos indicados."""
    points = [
        TdumpPoint(
            timestamp=START - timedelta(hours=i),
            age_hours=-float(i),
            latitude=0.0,
            longitude=lon,
            height_m=alt,
            diagnostics={"PRESSURE": 950.0},
        )
        for i, (lon, alt) in enumerate(zip(lons, altitudes, strict=True))
    ]
    trajectory = TdumpTrajectory(START, 0.0, lons[0], 500.0, points)
    store_results(run, "tdump", Tdump("BACKWARD", "OMEGA", ["GDAS1"], ["PRESSURE"], [trajectory]))


@pytest.fixture
def equator_divisions():
    west = make_division("91", "AMAZONAS", (-75.0, -1.0, -73.0, 1.0))
    east = make_division("97", "VAUPÉS", (-73.0, -1.0, -71.0, 1.0))
    make_division("91001", "LETICIA", (-74.5, -0.5, -73.5, 0.5), west)
    make_division("97001", "MITÚ", (-72.5, -0.5, -71.5, 0.5), east)
    make_division("91002", "NO CRUZADO", (-74.5, 0.6, -73.5, 0.9), west)


def make_run(mock_mode, enqueued):
    return request_run(make_params(latitude=0.0, longitude=-74.0, heights_m=[500])).run


def test_summary_reports_distance_altitudes_end_and_crossed_divisions(
    mock_mode, enqueued, equator_divisions
):
    run = make_run(mock_mode, enqueued)
    store_line(run, [-74.0, -73.0, -72.0], [500.0, 820.4, 310.0])

    summary = run_summary(run)

    assert summary["boundaries_loaded"] is True
    assert summary["origin_municipality"]["name"] == "LETICIA"
    (trajectory,) = summary["trajectories"]
    # 2° de longitud sobre el ecuador ≈ 222,6 km (distancia sobre el elipsoide).
    assert trajectory["distance_km"] == pytest.approx(222.6, abs=0.2)
    assert (trajectory["altitude_min_m"], trajectory["altitude_max_m"]) == (310, 820)
    assert trajectory["points"] == 3
    assert trajectory["end"] == {
        "timestamp": "2025-02-10T16:00:00Z",
        "latitude": 0.0,
        "longitude": -72.0,
        "altitude_m": 310,
    }
    # En orden desde el origen; no incluye lo que la línea no toca.
    assert [d["name"] for d in trajectory["departments"]] == ["AMAZONAS", "VAUPÉS"]
    assert [m["name"] for m in trajectory["municipalities"]] == ["LETICIA", "MITÚ"]
    assert trajectory["municipalities"][1]["department"] == "VAUPÉS"
    assert summary["municipalities"] == trajectory["municipalities"]


def test_summary_without_boundaries_still_reports_geometry(mock_mode, enqueued):
    run = make_run(mock_mode, enqueued)
    store_line(run, [-74.0, -73.0], [500.0, 600.0])

    summary = run_summary(run)

    assert summary["boundaries_loaded"] is False
    assert summary["origin_municipality"] is None
    assert summary["municipalities"] == []
    assert summary["trajectories"][0]["distance_km"] == pytest.approx(111.3, abs=0.2)


def test_trajectories_endpoint_includes_summary(client, mock_mode, enqueued):
    run = request_run(make_params()).run
    run_to_completion(run.pk)

    body = client.get(f"/api/runs/{run.pk}/trajectories/").json()

    summary = body["metadata"]["summary"]
    assert len(summary["trajectories"]) == 2
    assert all(t["distance_km"] > 0 for t in summary["trajectories"])


def test_each_node_reports_its_municipality_and_department(
    client, mock_mode, enqueued, equator_divisions
):
    run = make_run(mock_mode, enqueued)
    # -74 en Leticia, -73 entre municipios (sin municipio), -72 en Mitú.
    store_line(run, [-74.0, -73.0, -72.0], [500.0, 600.0, 700.0])
    run.status = run.Status.COMPLETED
    run.save(update_fields=["status"])

    divisions = node_divisions(run)
    body = client.get(f"/api/runs/{run.pk}/trajectories/").json()

    assert sorted(d["municipality"] for d in divisions.values()) == ["LETICIA", "MITÚ"]
    nodes = [f["properties"] for f in body["features"] if f["properties"]["kind"] == "node"]
    by_sequence = {n["sequence"]: n for n in nodes}
    assert (by_sequence[0]["municipality"], by_sequence[0]["department"]) == (
        "LETICIA",
        "AMAZONAS",
    )
    assert by_sequence[0]["department_code"] == "91"
    assert by_sequence[1]["municipality"] is None
    assert by_sequence[2]["department"] == "VAUPÉS"


def test_node_divisions_is_empty_without_boundaries(mock_mode, enqueued):
    run = make_run(mock_mode, enqueued)
    store_line(run, [-74.0, -73.0], [500.0, 600.0])

    assert node_divisions(run) == {}
