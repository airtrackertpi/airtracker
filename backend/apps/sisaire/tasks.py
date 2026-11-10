import logging

from celery import shared_task

from apps.sisaire.measurements import services as measurements
from apps.sisaire.services import sync_stations

logger = logging.getLogger(__name__)

PORTAL_BUSY_RETRY_SECONDS = 30
PORTAL_BUSY_MAX_RETRIES = 40


@shared_task
def sync_stations_task() -> int | None:
    """Tarea programada (Celery Beat): actualiza las estaciones SISAIRE."""
    try:
        result = sync_stations()
    except Exception:
        # El error ya quedó en ApiLog; la última carga válida sigue disponible.
        logger.exception("Falló la sincronización de estaciones SISAIRE")
        return None
    logger.info("Estaciones SISAIRE sincronizadas: %d (%s)", result.loaded, result.mode)
    return result.loaded


@shared_task(bind=True, max_retries=PORTAL_BUSY_MAX_RETRIES)
def fetch_run_measurements_task(self, run_id: int) -> str:
    """Descarga las mediciones de las estaciones cercanas a una corrida."""
    outcome = measurements.run_fetch_task(run_id)
    if outcome == "busy":
        # Otra descarga del portal está en curso: se espera en lugar de saturarlo.
        raise self.retry(countdown=PORTAL_BUSY_RETRY_SECONDS)
    logger.info("Mediciones SISAIRE de la corrida %d: %s", run_id, outcome)
    return outcome
