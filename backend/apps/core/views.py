from django.conf import settings
from django.core.cache import cache
from django.db import connection
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.boundaries.services import boundaries_loaded
from apps.core.buffers import MIN_BUFFER_KM
from apps.firms.client import FIRMS_SOURCES
from apps.hysplit import params as hysplit_params
from apps.hysplit.models import Run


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


class ConfigView(APIView):
    """Modos activos, opciones y límites que necesita la interfaz."""

    def get(self, request: Request) -> Response:
        return Response(
            {
                "hysplit": {
                    "mode": settings.HYSPLIT_MODE,
                    "datasets": [
                        {"code": code, "label": Run.Dataset(code).label}
                        for code in hysplit_params.DATASETS
                    ],
                    "max_duration_hours": hysplit_params.MAX_DURATION_HOURS,
                    "max_heights": hysplit_params.MAX_HEIGHTS,
                    "max_height_m": hysplit_params.MAX_HEIGHT_M,
                    "coord_decimals": settings.HYSPLIT_COORD_DECIMALS,
                },
                "firms": {
                    "configured": bool(settings.FIRMS_MAP_KEY),
                    "sources": list(FIRMS_SOURCES),
                    "default_sources": settings.FIRMS_DEFAULT_SOURCES,
                    "max_days": settings.FIRMS_MAX_DAYS,
                    "max_area_deg2": settings.FIRMS_MAX_AREA_DEG2,
                },
                "sisaire": {"mode": settings.SISAIRE_MODE},
                # Radios (km) de los puntos de calor y las estaciones cercanas a una corrida.
                "run_buffers": {
                    "hotspots_km": settings.FIRMS_RUN_BUFFER_KM,
                    "stations_km": settings.SISAIRE_STATION_BUFFER_KM,
                    "min_km": MIN_BUFFER_KM,
                    "max_km": settings.RUN_BUFFER_MAX_KM,
                },
                "boundaries": {"loaded": boundaries_loaded()},
                "exports": {"max_runs": settings.EXPORT_MAX_RUNS},
            }
        )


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
