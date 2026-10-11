from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.hysplit.clients.base import HysplitClient
from apps.hysplit.clients.live import RealHysplitClient
from apps.hysplit.clients.mock import MockHysplitClient

HYSPLIT_MODES = ("mock", "live")


def get_hysplit_client() -> HysplitClient:
    """Cliente según HYSPLIT_MODE. Cambiar de mock a live es solo configuración."""
    if settings.HYSPLIT_MODE == "mock":
        return MockHysplitClient(
            queued_seconds=settings.HYSPLIT_MOCK_QUEUED_SECONDS,
            running_seconds=settings.HYSPLIT_MOCK_RUNNING_SECONDS,
            failure_rate=settings.HYSPLIT_MOCK_FAILURE_RATE,
        )
    if settings.HYSPLIT_MODE == "live":
        return RealHysplitClient(
            base_url=settings.HYSPLIT_API_BASE_URL,
            api_key=settings.HYSPLIT_API_KEY,
            timeout=settings.HYSPLIT_API_TIMEOUT_SECONDS,
        )
    raise ImproperlyConfigured(
        f"HYSPLIT_MODE debe ser 'mock' o 'live' (valor actual: {settings.HYSPLIT_MODE!r})."
    )
