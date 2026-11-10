"""Flujo de corridas HYSPLIT: caché, deduplicación, envío, seguimiento y resultados.

Una solicitud se resuelve en este orden:
1. Si hay una corrida completada y vigente con la misma llave, se sirve desde
   la base de datos sin llamar a NOAA.
2. Si hay una corrida idéntica en curso, la solicitud se asocia a ella.
3. Si no, se crea una corrida nueva y se encola su envío.

El seguimiento consulta el estado con esperas crecientes (cada consulta consume
cuota) y reprograma la tarea en lugar de dejar al worker esperando.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial

from django.conf import settings
from django.contrib.gis.geos import LineString, Point
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.audit import api_call
from apps.core.models import ApiLog
from apps.hysplit.clients import get_hysplit_client
from apps.hysplit.clients.base import (
    DailyCounts,
    HysplitClient,
    HysplitClientError,
    NoaaJobStatus,
    extract_tdump,
)
from apps.hysplit.models import Run, Trajectory, TrajectoryPoint
from apps.hysplit.params import TrajectoryParams
from apps.hysplit.quota import get_quota_status
from apps.hysplit.tdump import Tdump, TdumpParseError, parse_tdump

logger = logging.getLogger(__name__)

# Tiempo que una tarea reserva una corrida mientras habla con NOAA. Evita que
# una tarea duplicada (reentrega de Celery o reanudación) consulte a la vez.
LEASE = timedelta(minutes=2)
EARLY_TOLERANCE = timedelta(seconds=5)
# Una corrida en curso sin actividad durante este tiempo se considera detenida.
STALL_GRACE = timedelta(minutes=3)
# Espera máxima entre revisiones mientras la cuota diaria está agotada.
QUOTA_WAIT_MAX_SECONDS = 1800

OUTCOME_MESSAGES = {
    "cache_hit": "Resultado servido desde la caché: no se llamó a NOAA.",
    "in_progress": "Ya había una corrida idéntica en curso; la solicitud se asoció a ella.",
    "created": "Corrida creada y puesta en cola.",
}


class QuotaExceededError(Exception):
    """No queda cuota diaria de NOAA para corridas nuevas."""


@dataclass(frozen=True)
class RunRequestResult:
    run: Run
    outcome: str  # "cache_hit" | "in_progress" | "created"

    @property
    def message(self) -> str:
        return OUTCOME_MESSAGES[self.outcome]


def params_from_run(run: Run) -> TrajectoryParams:
    """Parámetros de una corrida guardada (ya están normalizados)."""
    return TrajectoryParams(
        latitude=run.location.y,
        longitude=run.location.x,
        start_time=run.start_time,
        direction=run.direction,
        duration_hours=run.duration_hours,
        heights_m=tuple(run.heights_m),
        dataset=run.dataset,
        run_type=run.run_type,
        vertical_motion=run.vertical_motion,
        endpoint_interval_minutes=run.endpoint_interval_minutes,
    )


def poll_delay(attempt: int) -> int:
    """Espera antes de la consulta de estado número attempt; la última se repite."""
    schedule = settings.HYSPLIT_POLL_SCHEDULE_SECONDS
    return schedule[min(attempt, len(schedule) - 1)]


def _enqueue_submission(run_id: int) -> None:
    from apps.hysplit.tasks import submit_run_task

    submit_run_task.delay(run_id)


def _enqueue_status_check(run_id: int, countdown: int = 0) -> None:
    from apps.hysplit.tasks import check_run_status_task

    check_run_status_task.apply_async((run_id,), countdown=countdown)


# --- Solicitud de corridas (caché y deduplicación) -------------------------------


def request_run(params: TrajectoryParams, *, now: datetime | None = None) -> RunRequestResult:
    now = now or timezone.now()
    key = params.cache_key()
    # Las corridas simuladas nunca se sirven como reales (ni al revés): la caché y la
    # deduplicación solo reutilizan corridas del mismo origen que el modo actual.
    simulated = settings.HYSPLIT_MODE == "mock"

    # Dos intentos: si otra solicitud idéntica crea la corrida al mismo tiempo,
    # la restricción única de la base de datos lo detecta y se vuelve a buscar.
    for _ in range(2):
        cached = (
            Run.objects.filter(cache_key=key, simulated=simulated, status=Run.Status.COMPLETED)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .order_by("-completed_at")
            .first()
        )
        if cached is not None:
            return RunRequestResult(cached, "cache_hit")

        pending = Run.objects.filter(
            cache_key=key, simulated=simulated, status__in=Run.PENDING_STATUSES
        ).first()
        if pending is not None:
            return RunRequestResult(pending, "in_progress")

        quota = get_quota_status(now)
        if not quota.can_submit:
            raise QuotaExceededError(
                f"Se alcanzó el límite diario de llamadas a NOAA ({quota.used} de "
                f"{quota.limit}, con {quota.reserve} reservadas para corridas en curso). "
                "Las consultas ya resueltas siguen disponibles desde la caché."
            )

        try:
            with transaction.atomic():
                run = Run.objects.create(
                    cache_key=key,
                    run_type=params.run_type,
                    location=Point(params.longitude, params.latitude, srid=4326),
                    start_time=params.start_time,
                    direction=params.direction,
                    duration_hours=params.duration_hours,
                    heights_m=list(params.heights_m),
                    dataset=params.dataset,
                    vertical_motion=params.vertical_motion,
                    endpoint_interval_minutes=params.endpoint_interval_minutes,
                    simulated=simulated,
                    next_check_at=now,
                )
                transaction.on_commit(partial(_enqueue_submission, run.pk))
        except IntegrityError:
            continue
        return RunRequestResult(run, "created")

    raise RuntimeError("No fue posible registrar la corrida; intente de nuevo.")


# --- Procesamiento asíncrono (tareas de Celery) ----------------------------------


def _claim(run_id: int, *, submitted: bool) -> Run | None:
    """Reserva la corrida para una tarea, o None si no le corresponde procesarla."""
    with transaction.atomic():
        run = Run.objects.select_for_update().filter(pk=run_id).first()
        if run is None or not run.is_pending or bool(run.noaa_uuid) != submitted:
            return None
        now = timezone.now()
        if run.next_check_at and now < run.next_check_at - EARLY_TOLERANCE:
            return None  # tarea duplicada o adelantada
        run.next_check_at = now + LEASE
        run.save(update_fields=["next_check_at"])
        return run


def _fail(run: Run, message: str) -> None:
    run.status = Run.Status.FAILED
    run.error_message = message
    run.next_check_at = None
    run.save(
        update_fields=["status", "error_message", "next_check_at", "noaa_status", "poll_count"]
    )
    logger.warning("Corrida %s fallida: %s", run.pk, message)


def _reschedule(run: Run, delay: int) -> int:
    run.next_check_at = timezone.now() + timedelta(seconds=delay)
    run.save(update_fields=["status", "noaa_status", "poll_count", "next_check_at"])
    return delay


def _record_counts(log: ApiLog, counts: DailyCounts | None) -> None:
    if counts is not None:
        log.reported_daily_calls = counts.calls
        log.reported_daily_limit = counts.limit


def _wait_for_quota(run: Run) -> int:
    now = timezone.now()
    wait = get_quota_status(now).seconds_until_reset(now) + 60
    return _reschedule(run, min(wait, QUOTA_WAIT_MAX_SECONDS))


def process_submission(run_id: int) -> int | None:
    """Envía la corrida a NOAA. Devuelve la espera antes de consultar su estado."""
    run = _claim(run_id, submitted=False)
    if run is None:
        return None
    if not get_quota_status().can_submit:
        _fail(run, "Se alcanzó el límite diario de llamadas a NOAA antes de enviar la corrida.")
        return None

    client = get_hysplit_client()
    params = params_from_run(run)
    try:
        with api_call(
            ApiLog.Service.HYSPLIT,
            "submit",
            run=run,
            params=params.canonical(),
            simulated=client.simulated,
        ) as log:
            result = client.submit_trajectory(params)
            _record_counts(log, result.daily_counts)
            log.detail = f"UUID {result.uuid}"
    except HysplitClientError as exc:
        _fail(run, f"No fue posible enviar la corrida a NOAA. {exc}")
        return None
    except Exception:
        # Sin reintento automático: reenviar podría gastar cuota dos veces.
        logger.exception("Error inesperado al enviar la corrida %s", run.pk)
        _fail(run, "Error interno al enviar la corrida.")
        return None

    delay = poll_delay(0)
    run.noaa_uuid = result.uuid
    run.noaa_status = NoaaJobStatus.QUEUED
    run.submitted_at = timezone.now()
    run.next_check_at = run.submitted_at + timedelta(seconds=delay)
    run.save(update_fields=["noaa_uuid", "noaa_status", "submitted_at", "next_check_at"])
    return delay


def process_status_check(run_id: int) -> int | None:
    """Consulta el estado en NOAA. Devuelve la espera hasta la siguiente consulta,
    o None si la corrida terminó (completada o con error)."""
    run = _claim(run_id, submitted=True)
    if run is None:
        return None
    if run.poll_count >= settings.HYSPLIT_POLL_MAX_ATTEMPTS:
        _fail(
            run,
            "NOAA no terminó la corrida dentro del número máximo de consultas de estado "
            f"({settings.HYSPLIT_POLL_MAX_ATTEMPTS}).",
        )
        return None
    if not get_quota_status().can_poll:
        return _wait_for_quota(run)

    client = get_hysplit_client()
    run.poll_count += 1
    try:
        with api_call(
            ApiLog.Service.HYSPLIT,
            "status",
            run=run,
            params={"uuid": run.noaa_uuid},
            simulated=client.simulated,
        ) as log:
            result = client.get_trajectory_status(run.noaa_uuid)
            _record_counts(log, result.daily_counts)
            log.detail = result.job_status
    except HysplitClientError:
        # El servidor de NOAA no es operacional: se reintenta más tarde.
        return _reschedule(run, poll_delay(run.poll_count))

    job_status = result.job_status
    run.noaa_status = job_status
    if job_status in (NoaaJobStatus.COMPLETED, NoaaJobStatus.GRAPHICS_FAILED):
        # GRAPHICS_FAILED solo afecta los gráficos; el tdump sí está disponible.
        return _download_results(run, client)
    if job_status == NoaaJobStatus.CRASHED:
        _fail(run, "HYSPLIT terminó con error (CRASHED) en el servidor de NOAA.")
        return None
    if job_status == NoaaJobStatus.EXPIRED:
        _fail(run, "La corrida expiró en el servidor de NOAA antes de descargar los resultados.")
        return None
    if job_status in (NoaaJobStatus.RUNNING, NoaaJobStatus.GRAPHICS_RUNNING):
        run.status = Run.Status.RUNNING
    elif job_status != NoaaJobStatus.QUEUED:
        logger.warning("Estado desconocido de NOAA para la corrida %s: %s", run.pk, job_status)
    return _reschedule(run, poll_delay(run.poll_count))


def _download_results(run: Run, client: HysplitClient) -> int | None:
    if not get_quota_status().can_poll:
        return _wait_for_quota(run)
    try:
        with api_call(
            ApiLog.Service.HYSPLIT,
            "download",
            run=run,
            params={"uuid": run.noaa_uuid},
            simulated=client.simulated,
        ):
            content = client.download_trajectory(run.noaa_uuid)
    except HysplitClientError:
        return _reschedule(run, poll_delay(run.poll_count))

    try:
        tdump_text = extract_tdump(content)
        parsed = parse_tdump(tdump_text)
    except (HysplitClientError, TdumpParseError) as exc:
        _fail(run, f"No fue posible leer los resultados de NOAA. {exc}")
        return None
    store_results(run, tdump_text, parsed)
    return None


def store_results(run: Run, tdump_text: str, parsed: Tdump) -> None:
    """Guarda trayectorias y nodos, y marca la corrida como completada."""
    completed_at = timezone.now()
    with transaction.atomic():
        run.trajectories.all().delete()
        for trajectory in parsed.trajectories:
            if len(trajectory.points) < 2:
                continue
            saved = Trajectory.objects.create(
                run=run,
                height_m=round(trajectory.start_height_m),
                path=LineString([(p.longitude, p.latitude) for p in trajectory.points], srid=4326),
            )
            TrajectoryPoint.objects.bulk_create(
                TrajectoryPoint(
                    trajectory=saved,
                    sequence=sequence,
                    timestamp=point.timestamp,
                    age_hours=point.age_hours,
                    location=Point(point.longitude, point.latitude, srid=4326),
                    altitude_m=point.height_m,
                    pressure_hpa=point.pressure_hpa,
                )
                for sequence, point in enumerate(trajectory.points)
            )
        run.status = Run.Status.COMPLETED
        run.tdump = tdump_text
        run.error_message = ""
        run.completed_at = completed_at
        run.expires_at = params_from_run(run).expires_at(
            completed_at, settings.HYSPLIT_FORECAST_TTL_HOURS
        )
        run.next_check_at = None
        run.save()


def resume_stalled_runs(now: datetime | None = None) -> int:
    """Reencola corridas en curso sin actividad (por ejemplo, tras reiniciar el worker)."""
    now = now or timezone.now()
    stalled = Run.objects.filter(
        status__in=Run.PENDING_STATUSES, next_check_at__lt=now - STALL_GRACE
    ).only("pk", "noaa_uuid")
    count = 0
    for run in stalled:
        if run.noaa_uuid:
            _enqueue_status_check(run.pk)
        else:
            _enqueue_submission(run.pk)
        count += 1
    return count
