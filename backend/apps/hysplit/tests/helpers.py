from datetime import UTC, datetime

from apps.hysplit.params import TrajectoryParams, normalize_trajectory_params
from apps.hysplit.services import process_status_check, process_submission

REFERENCE_NOW = datetime(2025, 3, 1, tzinfo=UTC)


def make_params(**overrides) -> TrajectoryParams:
    values = {
        "latitude": 4.6097,
        "longitude": -74.0817,
        "start_time": datetime(2025, 2, 10, 18, tzinfo=UTC),
        "direction": "backward",
        "duration_hours": 24,
        "heights_m": [500, 1500],
        "dataset": "GDAS1",
        "coord_decimals": 2,
        "now": REFERENCE_NOW,
    }
    values.update(overrides)
    return normalize_trajectory_params(**values)


def run_to_completion(run_id: int) -> None:
    """Ejecuta de forma síncrona el envío y las consultas de estado, como lo haría Celery."""
    assert process_submission(run_id) is not None
    for _ in range(10):
        if process_status_check(run_id) is None:
            return
    raise AssertionError("La corrida no terminó")
