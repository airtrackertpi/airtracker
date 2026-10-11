from celery import shared_task

from apps.hysplit import services


@shared_task
def submit_run_task(run_id: int) -> None:
    delay = services.process_submission(run_id)
    if delay is not None:
        check_run_status_task.apply_async((run_id,), countdown=delay)


@shared_task
def check_run_status_task(run_id: int) -> None:
    # La tarea se reprograma con esperas crecientes en lugar de dormir.
    delay = services.process_status_check(run_id)
    if delay is not None:
        check_run_status_task.apply_async((run_id,), countdown=delay)


@shared_task
def resume_stalled_runs_task() -> int:
    """Tarea programada (Celery Beat): reanuda corridas en curso sin actividad."""
    return services.resume_stalled_runs()
