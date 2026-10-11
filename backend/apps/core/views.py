from django.conf import settings
from django.core.cache import cache
from django.db import connection
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


def _check_database() -> str:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception as exc:  # se informa cualquier falla
        return f"error: {exc.__class__.__name__}"
    return "ok"


def _check_cache() -> str:
    try:
        cache.set("health-check", "ok", timeout=5)
        if cache.get("health-check") != "ok":
            return "error: lectura inconsistente"
    except Exception as exc:
        return f"error: {exc.__class__.__name__}"
    return "ok"


class HealthView(APIView):
    """Estado del backend y sus dependencias, para monitoreo y healthchecks."""

    def get(self, request: Request) -> Response:
        checks = {"database": _check_database(), "redis": _check_cache()}
        healthy = all(value == "ok" for value in checks.values())
        return Response(
            {
                "status": "ok" if healthy else "error",
                "checks": checks,
                "modes": {"hysplit": settings.HYSPLIT_MODE, "sisaire": settings.SISAIRE_MODE},
            },
            status=200 if healthy else 503,
        )
