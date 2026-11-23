from datetime import timedelta
from unittest import mock

import pytest
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.models import ApiLog
from apps.hysplit.clients.base import HysplitClientError, NoaaJobStatus
from apps.hysplit.clients.mock import MockHysplitClient
from apps.hysplit.models import Run
from apps.hysplit.services import (
    QuotaExceededError,
    poll_delay,
    process_status_check,
    process_submission,
    request_run,
    resume_stalled_runs,
)
from apps.hysplit.tests.helpers import make_params, run_to_completion


def hysplit_calls() -> int:
    return ApiLog.objects.filter(service=ApiLog.Service.HYSPLIT).count()


@pytest.mark.django_db
def test_new_request_creates_run_and_enqueues_submission(
    mock_mode, enqueued, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        result = request_run(make_params())

    assert result.outcome == "created"
    assert result.run.status == Run.Status.QUEUED
    assert result.run.simulated
    enqueued.submit.assert_called_once_with(result.run.pk)
    assert hysplit_calls() == 0


@pytest.mark.django_db
def test_full_mock_flow_stores_trajectories_and_audits_calls(mock_mode, enqueued):
    run = request_run(make_params()).run

    run_to_completion(run.pk)

    run.refresh_from_db()
    assert run.status == Run.Status.COMPLETED
    assert run.expires_at is None  # GDAS1 sobre fechas pasadas: no vence
    assert run.tdump
    assert sorted(run.trajectories.values_list("height_m", flat=True)) == [500, 1500]
    trajectory = run.trajectories.get(height_m=500)
    points = list(trajectory.points.all())
    assert len(points) == 25
    assert points[0].timestamp == run.start_time
    assert (points[0].location.y, points[0].location.x) == (4.61, -74.08)
    logs = list(ApiLog.objects.order_by("id").values_list("operation", "simulated", "run"))
    assert logs == [("submit", True, run.pk), ("status", True, run.pk), ("download", True, run.pk)]


@pytest.mark.django_db
def test_repeated_request_is_served_from_cache_without_calling_noaa(mock_mode, enqueued):
    """Criterio de aceptación 3: repetir una consulta resuelta no llama a NOAA."""
    first = request_run(make_params()).run
    run_to_completion(first.pk)
    calls_before = hysplit_calls()
    enqueued.submit.reset_mock()

    # A menos de 1 km: con 2 decimales es la misma llave de caché.
    result = request_run(make_params(latitude=4.6123, longitude=-74.0751))

    assert result.outcome == "cache_hit"
    assert result.run.pk == first.pk
    assert hysplit_calls() == calls_before
    enqueued.submit.assert_not_called()
    assert Run.objects.count() == 1


@pytest.mark.django_db
def test_identical_request_in_progress_is_reused(mock_mode, enqueued):
    first = request_run(make_params())
    second = request_run(make_params())

    assert second.outcome == "in_progress"
    assert second.run.pk == first.run.pk
    assert Run.objects.count() == 1


@pytest.mark.django_db
def test_database_rejects_two_pending_runs_with_the_same_key(mock_mode, enqueued):
    run = request_run(make_params()).run

    with pytest.raises(IntegrityError), transaction.atomic():
        Run.objects.create(
            cache_key=run.cache_key,
            location=run.location,
            start_time=run.start_time,
            direction=run.direction,
            duration_hours=run.duration_hours,
            heights_m=run.heights_m,
            dataset=run.dataset,
            simulated=run.simulated,
        )


@pytest.mark.django_db
def test_simulated_runs_are_never_served_as_real(mock_mode, enqueued):
    simulated = request_run(make_params()).run
    run_to_completion(simulated.pk)
    pending_simulated = request_run(make_params(direction="forward")).run

    mock_mode.HYSPLIT_MODE = "live"
    real = request_run(make_params())
    real_forward = request_run(make_params(direction="forward"))

    assert real.outcome == "created" and not real.run.simulated
    assert real.run.pk != simulated.pk
    # Una corrida simulada en curso tampoco bloquea ni se comparte con una real.
    assert real_forward.outcome == "created"
    assert real_forward.run.pk != pending_simulated.pk


@pytest.mark.django_db
def test_expired_forecast_run_is_recomputed(mock_mode, enqueued):
    params = make_params(dataset="GFS")
    first = request_run(params).run
    run_to_completion(first.pk)
    first.refresh_from_db()
    assert first.expires_at is not None

    Run.objects.filter(pk=first.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
    result = request_run(params)

    assert result.outcome == "created"
    assert result.run.pk != first.pk


@pytest.mark.django_db
def test_failed_run_reports_error_and_does_not_block_new_requests(mock_mode, enqueued):
    mock_mode.HYSPLIT_MOCK_FAILURE_RATE = 1.0
    first = request_run(make_params()).run

    run_to_completion(first.pk)

    first.refresh_from_db()
    assert first.status == Run.Status.FAILED
    assert "CRASHED" in first.error_message
    mock_mode.HYSPLIT_MOCK_FAILURE_RATE = 0.0
    assert request_run(make_params()).outcome == "created"


@pytest.mark.django_db
def test_expired_run_fails_with_a_clear_message(mock_mode, enqueued):
    """EXPIRED en NOAA marca error con mensaje claro y no queda calculando."""
    run = request_run(make_params()).run
    process_submission(run.pk)
    run.refresh_from_db()
    cache.delete(MockHysplitClient._key(run.noaa_uuid))  # La corrida expiró en NOAA.

    assert process_status_check(run.pk) is None  # Terminó: no reprograma más consultas.

    run.refresh_from_db()
    assert run.status == Run.Status.FAILED
    assert run.noaa_status == NoaaJobStatus.EXPIRED
    assert "expiró" in run.error_message


@pytest.mark.django_db
def test_exhausted_quota_rejects_new_runs(mock_mode, enqueued):
    mock_mode.HYSPLIT_DAILY_LIMIT = 3
    mock_mode.HYSPLIT_DAILY_RESERVE = 1
    ApiLog.objects.bulk_create(
        [
            ApiLog(service=ApiLog.Service.HYSPLIT, operation="status", simulated=True)
            for _ in range(2)
        ]
    )

    with pytest.raises(QuotaExceededError):
        request_run(make_params())
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_cache_keeps_serving_when_quota_is_exhausted(mock_mode, enqueued):
    run = request_run(make_params()).run
    run_to_completion(run.pk)
    mock_mode.HYSPLIT_DAILY_LIMIT = 0

    assert request_run(make_params()).outcome == "cache_hit"


def test_status_checks_follow_the_schedule_and_repeat_the_last_wait(settings):
    settings.HYSPLIT_POLL_SCHEDULE_SECONDS = (180, 120, 60)

    assert [poll_delay(n) for n in range(6)] == [180, 120, 60, 60, 60, 60]


@pytest.mark.django_db
def test_run_fails_after_maximum_status_checks(mock_mode, enqueued):
    mock_mode.HYSPLIT_MOCK_QUEUED_SECONDS = 3600  # nunca termina
    mock_mode.HYSPLIT_POLL_MAX_ATTEMPTS = 3
    run = request_run(make_params()).run
    process_submission(run.pk)

    delays = [process_status_check(run.pk) for _ in range(4)]

    assert delays[:3] == [0, 0, 0]
    assert delays[3] is None
    run.refresh_from_db()
    assert run.status == Run.Status.FAILED
    assert ApiLog.objects.filter(operation="status").count() == 3


@pytest.mark.django_db
def test_duplicate_or_early_tasks_are_ignored(mock_mode, enqueued):
    mock_mode.HYSPLIT_POLL_SCHEDULE_SECONDS = (60,)
    run = request_run(make_params()).run
    process_submission(run.pk)

    assert process_status_check(run.pk) is None  # llegó antes de tiempo
    assert process_submission(run.pk) is None  # ya fue enviada
    assert ApiLog.objects.filter(operation="submit").count() == 1
    assert ApiLog.objects.filter(operation="status").count() == 0


@pytest.mark.django_db
def test_noaa_unavailable_during_status_check_is_retried_later(mock_mode, enqueued):
    run = request_run(make_params()).run
    process_submission(run.pk)

    with mock.patch.object(
        MockHysplitClient, "get_trajectory_status", side_effect=HysplitClientError("timeout")
    ):
        delay = process_status_check(run.pk)

    run.refresh_from_db()
    assert delay is not None
    assert run.is_pending
    assert ApiLog.objects.filter(operation="status", success=False).count() == 1


@pytest.mark.django_db
def test_stalled_runs_are_resumed(mock_mode, enqueued):
    queued = request_run(make_params()).run
    submitted = request_run(make_params(direction="forward")).run
    process_submission(submitted.pk)
    Run.objects.update(next_check_at=timezone.now() - timedelta(minutes=10))

    assert resume_stalled_runs() == 2
    enqueued.submit.assert_called_once_with(queued.pk)
    enqueued.check.assert_called_once_with(submitted.pk)
