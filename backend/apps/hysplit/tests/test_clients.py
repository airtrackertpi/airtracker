import io
import json
import zipfile

import pytest
import responses
from django.core.exceptions import ImproperlyConfigured

from apps.hysplit.checks import check_hysplit_settings
from apps.hysplit.clients import get_hysplit_client
from apps.hysplit.clients.base import (
    DailyCounts,
    HysplitClientError,
    NoaaJobStatus,
    build_trajectory_payload,
    extract_tdump,
)
from apps.hysplit.clients.live import RealHysplitClient
from apps.hysplit.clients.mock import MockHysplitClient
from apps.hysplit.tdump import parse_tdump
from apps.hysplit.tests.helpers import make_params

NOAA_URL = "https://noaa.test"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


# --- Cliente simulado ------------------------------------------------------------


def test_mock_goes_through_noaa_states_and_returns_tdump_zip():
    clock = FakeClock()
    client = MockHysplitClient(queued_seconds=5, running_seconds=10, clock=clock)

    job = client.submit_trajectory(make_params()).uuid
    states = [client.get_trajectory_status(job).job_status]
    clock.now += 6
    states.append(client.get_trajectory_status(job).job_status)
    clock.now += 10
    states.append(client.get_trajectory_status(job).job_status)

    assert states == [NoaaJobStatus.QUEUED, NoaaJobStatus.RUNNING, NoaaJobStatus.COMPLETED]
    tdump = parse_tdump(extract_tdump(client.download_trajectory(job)))
    assert len(tdump.trajectories) == 2
    assert all(len(t.points) == 25 for t in tdump.trajectories)


def test_mock_can_simulate_a_crash():
    clock = FakeClock()
    client = MockHysplitClient(0, 0, failure_rate=1.0, clock=clock, rng=lambda: 0.0)

    job = client.submit_trajectory(make_params()).uuid

    assert client.get_trajectory_status(job).job_status == NoaaJobStatus.CRASHED
    with pytest.raises(HysplitClientError):
        client.download_trajectory(job)


def test_mock_unknown_job_is_expired():
    client = MockHysplitClient(0, 0)

    assert client.get_trajectory_status("no-existe").job_status == NoaaJobStatus.EXPIRED


def test_mock_download_before_completion_fails():
    client = MockHysplitClient(queued_seconds=60, running_seconds=60)
    job = client.submit_trajectory(make_params()).uuid

    with pytest.raises(HysplitClientError):
        client.download_trajectory(job)


# --- Cliente real ----------------------------------------------------------------


def test_payload_follows_ready_guide():
    payload = build_trajectory_payload(make_params())

    assert payload == {
        "meteorologicalData": "GDAS1",
        "latitude": 4.61,
        "longitude": -74.08,
        "levels": [500, 1500],
        "startDate": "2025-02-10",
        "startHour": 18,
        "direction": "backward",
        "duration": 24,
        "motion": "actual",
        "endpointInterval": 60,
        "mode": "std",
        "verticalPlot": "agl",
        "graphic": ["none"],
        "includeDiagnostics": False,
    }


def test_payload_uses_documented_name_for_gfs_quarter_degree():
    params = make_params(dataset="GFS0P25")

    assert build_trajectory_payload(params)["meteorologicalData"] == "GFS0p25"


@responses.activate
def test_live_client_submits_checks_status_and_downloads():
    responses.post(
        f"{NOAA_URL}/api/v1/traj",
        json={"uuid": "abc", "message": "ok", "dailyCounts": {"limit": 250, "calls": 15}},
    )
    responses.get(
        f"{NOAA_URL}/api/v1/traj/status/abc",
        json={"uuid": "abc", "jobStatus": "COMPLETED", "dailyCounts": {"limit": 250, "calls": 16}},
    )
    responses.get(
        f"{NOAA_URL}/api/v1/traj/download/abc", body=b"zip", content_type="application/zip"
    )
    client = RealHysplitClient(NOAA_URL, "KEY", 5, auth_headers=lambda key: {"X-Prueba": key})
    params = make_params()

    submitted = client.submit_trajectory(params)
    status = client.get_trajectory_status("abc")
    content = client.download_trajectory("abc")

    assert submitted.uuid == "abc"
    assert submitted.daily_counts == DailyCounts(calls=15, limit=250)
    assert json.loads(responses.calls[0].request.body) == build_trajectory_payload(params)
    assert responses.calls[0].request.headers["X-Prueba"] == "KEY"
    assert status.job_status == NoaaJobStatus.COMPLETED
    assert status.daily_counts == DailyCounts(calls=16, limit=250)
    assert content == b"zip"


@responses.activate
def test_live_client_sends_the_key_in_the_ready_api_key_header():
    responses.get(
        f"{NOAA_URL}/api/v1/traj/status/abc",
        json={"uuid": "abc", "jobStatus": "RUNNING"},
    )
    client = RealHysplitClient(NOAA_URL, "KEY", 5)

    client.get_trajectory_status("abc")

    headers = responses.calls[0].request.headers
    assert headers["Ready-API-Key"] == "KEY"
    assert headers["Accept"] == "application/json"


def test_live_client_without_key_fails_clearly():
    client = RealHysplitClient(NOAA_URL, "", 5)

    with pytest.raises(HysplitClientError, match="HYSPLIT_API_KEY"):
        client.submit_trajectory(make_params())


@responses.activate
def test_live_client_http_errors_hide_the_key():
    responses.post(f"{NOAA_URL}/api/v1/traj", status=401, body="clave KEY inválida")
    client = RealHysplitClient(NOAA_URL, "KEY", 5, auth_headers=lambda key: {})

    with pytest.raises(HysplitClientError) as info:
        client.submit_trajectory(make_params())

    assert info.value.status_code == 401
    assert "KEY" not in str(info.value)


def test_extract_tdump_rejects_invalid_archives():
    without_tdump = io.BytesIO()
    with zipfile.ZipFile(without_tdump, "w") as archive:
        archive.writestr("MESSAGE", "sin resultados")

    with pytest.raises(HysplitClientError):
        extract_tdump(b"no es un zip")
    with pytest.raises(HysplitClientError, match="contiene: MESSAGE"):
        extract_tdump(without_tdump.getvalue())


def test_extract_tdump_accepts_the_txt_name_used_by_the_real_api():
    # Contenido del zip real de la READY Web API (corrida del 10 de noviembre de 2026).
    real = io.BytesIO()
    with zipfile.ZipFile(real, "w") as archive:
        for name in ("CONTROL.txt", "SETUP.txt", "MESSAGE.txt", "README.txt"):
            archive.writestr(name, "")
        archive.writestr("tdump.txt", "     1     1\n")

    assert extract_tdump(real.getvalue()) == "     1     1\n"


# --- Selección por configuración ------------------------------------------------


def test_client_is_selected_by_mode(settings):
    settings.HYSPLIT_MODE = "mock"
    assert isinstance(get_hysplit_client(), MockHysplitClient)

    settings.HYSPLIT_MODE = "live"
    assert isinstance(get_hysplit_client(), RealHysplitClient)

    settings.HYSPLIT_MODE = "otro"
    with pytest.raises(ImproperlyConfigured):
        get_hysplit_client()


def test_system_checks_require_the_key_in_live_mode(settings):
    settings.HYSPLIT_MODE = "live"
    settings.HYSPLIT_COORD_DECIMALS = 2
    settings.HYSPLIT_API_KEY = ""
    assert {error.id for error in check_hysplit_settings(None)} == {"hysplit.E002"}

    settings.HYSPLIT_API_KEY = "KEY"
    assert check_hysplit_settings(None) == []


def test_system_checks_reject_an_empty_poll_schedule(settings):
    settings.HYSPLIT_MODE = "mock"
    settings.HYSPLIT_COORD_DECIMALS = 2
    settings.HYSPLIT_POLL_SCHEDULE_SECONDS = ()

    assert {error.id for error in check_hysplit_settings(None)} == {"hysplit.E003"}


def test_system_checks_accept_mock_mode(settings):
    settings.HYSPLIT_MODE = "mock"
    settings.HYSPLIT_COORD_DECIMALS = 2

    assert check_hysplit_settings(None) == []
