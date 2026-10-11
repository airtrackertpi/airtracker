import logging

from celery import shared_task

from apps.sisaire.services import sync_stations

logger = logging.getLogger(__name__)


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
