import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _locmem_cache(settings):
    """Las pruebas usan una caché en memoria vacía en lugar de Redis."""
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    cache.clear()
    yield
    cache.clear()
