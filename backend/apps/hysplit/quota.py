"""Control de la cuota diaria de la READY Web API.

NOAA permite 250 llamadas por día y por usuario, contadas en hora del Este de
EE. UU.; las consultas de estado y las descargas también cuentan. Se reserva
una parte de la cuota para terminar las corridas que ya están en curso.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Max
from django.utils import timezone

from apps.core.models import ApiLog

NOAA_TIMEZONE = ZoneInfo("America/New_York")


def quota_day_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Inicio y fin (en UTC) del día de cuota de NOAA que contiene a now."""
    local_day = now.astimezone(NOAA_TIMEZONE).date()
    start = datetime.combine(local_day, time.min, tzinfo=NOAA_TIMEZONE)
    end = datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=NOAA_TIMEZONE)
    return start.astimezone(UTC), end.astimezone(UTC)


@dataclass(frozen=True)
class QuotaStatus:
    limit: int
    reserve: int
    used: int
    reported_by_noaa: int | None
    day_start: datetime
    resets_at: datetime
    simulated: bool

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)

    @property
    def can_submit(self) -> bool:
        """Una corrida nueva solo se envía si queda cuota fuera de la reserva."""
        return self.used < self.limit - self.reserve

    @property
    def can_poll(self) -> bool:
        return self.used < self.limit

    def seconds_until_reset(self, now: datetime) -> int:
        return max(0, int((self.resets_at - now).total_seconds()))


def get_quota_status(now: datetime | None = None) -> QuotaStatus:
    """Consumo del día. En modo mock se cuentan solo las llamadas simuladas."""
    now = now or timezone.now()
    day_start, day_end = quota_day_bounds(now)
    simulated = settings.HYSPLIT_MODE == "mock"
    logs = ApiLog.objects.filter(
        service=ApiLog.Service.HYSPLIT,
        simulated=simulated,
        created_at__gte=day_start,
        created_at__lt=day_end,
    )
    counted = logs.count()
    reported = logs.aggregate(calls=Max("reported_daily_calls"), limit=Max("reported_daily_limit"))
    # NOAA cuenta todas las llamadas hechas con la misma key, incluso desde
    # otros sistemas; se usa el mayor de los dos conteos y el menor límite.
    used = max(counted, reported["calls"] or 0)
    limit = settings.HYSPLIT_DAILY_LIMIT
    if reported["limit"]:
        limit = min(limit, reported["limit"])
    return QuotaStatus(
        limit=limit,
        reserve=settings.HYSPLIT_DAILY_RESERVE,
        used=used,
        reported_by_noaa=reported["calls"],
        day_start=day_start,
        resets_at=day_end,
        simulated=simulated,
    )
