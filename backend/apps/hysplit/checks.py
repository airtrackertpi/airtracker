from django.conf import settings
from django.core import checks

from apps.hysplit.clients import HYSPLIT_MODES
from apps.hysplit.params import MAX_COORD_DECIMALS


@checks.register()
def check_hysplit_settings(app_configs, **kwargs) -> list[checks.CheckMessage]:
    errors: list[checks.CheckMessage] = []
    if settings.HYSPLIT_MODE not in HYSPLIT_MODES:
        errors.append(
            checks.Error(
                f"HYSPLIT_MODE inválido: {settings.HYSPLIT_MODE!r}.",
                hint="Use 'mock' (cliente simulado) o 'live' (READY Web API).",
                id="hysplit.E001",
            )
        )
    if settings.HYSPLIT_MODE == "live":
        if not settings.HYSPLIT_API_KEY:
            errors.append(
                checks.Error(
                    "HYSPLIT_MODE=live requiere HYSPLIT_API_KEY.",
                    hint="La key se solicita a arl.webmaster@noaa.gov. Va en .env, nunca en git.",
                    id="hysplit.E002",
                )
            )
    if not settings.HYSPLIT_POLL_SCHEDULE_SECONDS or any(
        seconds < 0 for seconds in settings.HYSPLIT_POLL_SCHEDULE_SECONDS
    ):
        errors.append(
            checks.Error(
                "HYSPLIT_POLL_SCHEDULE_SECONDS debe ser una lista de segundos (por ejemplo "
                "180,120,60).",
                id="hysplit.E003",
            )
        )
    if not 0 <= settings.HYSPLIT_COORD_DECIMALS <= MAX_COORD_DECIMALS:
        errors.append(
            checks.Error(
                f"HYSPLIT_COORD_DECIMALS debe estar entre 0 y {MAX_COORD_DECIMALS}.",
                id="hysplit.E004",
            )
        )
    return errors
