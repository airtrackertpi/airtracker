from datetime import UTC, datetime

import pytest

from apps.core.models import ApiLog
from apps.hysplit.quota import get_quota_status, quota_day_bounds


@pytest.mark.parametrize(
    ("now", "expected_start"),
    [
        # Verano (EDT, UTC-4): 23:30 del 14 de julio en Nueva York.
        (datetime(2025, 7, 15, 3, 30, tzinfo=UTC), datetime(2025, 7, 14, 4, tzinfo=UTC)),
        # Invierno (EST, UTC-5).
        (datetime(2025, 1, 15, 12, 0, tzinfo=UTC), datetime(2025, 1, 15, 5, tzinfo=UTC)),
    ],
)
def test_quota_day_follows_us_eastern_time(now, expected_start):
    start, end = quota_day_bounds(now)

    assert start == expected_start
    assert (end - start).total_seconds() == 24 * 3600


def hysplit_log(**fields) -> ApiLog:
    return ApiLog(service=ApiLog.Service.HYSPLIT, operation="status", **fields)


@pytest.mark.django_db
def test_counts_only_hysplit_calls_of_the_active_mode(settings):
    settings.HYSPLIT_MODE = "mock"
    ApiLog.objects.bulk_create(
        [
            hysplit_log(simulated=True),
            hysplit_log(simulated=False),
            ApiLog(service=ApiLog.Service.FIRMS, operation="area"),
        ]
    )

    assert get_quota_status().used == 1


@pytest.mark.django_db
def test_uses_noaa_reported_count_and_limit(settings):
    settings.HYSPLIT_MODE = "live"
    settings.HYSPLIT_DAILY_LIMIT = 250
    ApiLog.objects.create(
        service=ApiLog.Service.HYSPLIT,
        operation="status",
        reported_daily_calls=120,
        reported_daily_limit=200,
    )

    quota = get_quota_status()

    assert quota.used == 120
    assert quota.limit == 200
    assert quota.reported_by_noaa == 120


@pytest.mark.django_db
def test_reserve_blocks_new_runs_but_not_follow_up_calls(settings):
    settings.HYSPLIT_MODE = "mock"
    settings.HYSPLIT_DAILY_LIMIT = 5
    settings.HYSPLIT_DAILY_RESERVE = 2
    ApiLog.objects.bulk_create([hysplit_log(simulated=True) for _ in range(3)])

    quota = get_quota_status()

    assert not quota.can_submit
    assert quota.can_poll
    assert quota.remaining == 2
