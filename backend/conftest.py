from types import SimpleNamespace
from unittest import mock

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _locmem_cache(settings):
    """Las pruebas usan una caché en memoria vacía en lugar de Redis."""
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    # Sin MAP_KEY real: ninguna prueba debe llamar a FIRMS (las que lo necesitan la definen).
    settings.FIRMS_MAP_KEY = ""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def mock_mode(settings):
    """Cliente simulado que termina de inmediato y sin esperas entre consultas."""
    settings.HYSPLIT_MODE = "mock"
    settings.HYSPLIT_MOCK_QUEUED_SECONDS = 0
    settings.HYSPLIT_MOCK_RUNNING_SECONDS = 0
    settings.HYSPLIT_MOCK_FAILURE_RATE = 0.0
    settings.HYSPLIT_POLL_SCHEDULE_SECONDS = (0,)
    settings.HYSPLIT_POLL_MAX_ATTEMPTS = 5
    settings.HYSPLIT_DAILY_LIMIT = 250
    settings.HYSPLIT_DAILY_RESERVE = 30
    settings.HYSPLIT_COORD_DECIMALS = 2
    return settings


@pytest.fixture
def enqueued():
    """Registra las tareas que se encolarían en Celery, sin enviarlas."""
    with (
        mock.patch("apps.hysplit.services._enqueue_submission") as submit,
        mock.patch("apps.hysplit.services._enqueue_status_check") as check,
    ):
        yield SimpleNamespace(submit=submit, check=check)
