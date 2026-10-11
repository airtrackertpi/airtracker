"""Trayectorias sintéticas para el cliente simulado de HYSPLIT.

No son un cálculo meteorológico: generan una geometría plausible (viento del
este, como los alisios sobre Colombia, con ondulaciones y cambios suaves de
altitud) para probar el flujo completo sin llamar a NOAA. El resultado es
determinista: los mismos parámetros producen siempre la misma trayectoria.
"""

import math
import random
from datetime import timedelta

from apps.hysplit.params import TrajectoryParams
from apps.hysplit.tdump import TdumpPoint, TdumpTrajectory, format_tdump

METERS_PER_DEGREE = 111_320.0
# Nombre de movimiento vertical que escribe HYSPLIT para la opción "actual".
VERTICAL_MOTION_LABELS = {"actual": "OMEGA"}


def _pressure_hpa(height_m: float) -> float:
    """Atmósfera estándar aproximada (solo para llenar el diagnóstico)."""
    return 1013.25 * (1 - 2.25577e-5 * height_m) ** 5.25588


def _trajectory(params: TrajectoryParams, height_m: int, level: int, rng: random.Random):
    step_hours = params.endpoint_interval_minutes / 60
    steps = int(params.duration_hours / step_hours)
    sign = 1 if params.direction == "forward" else -1

    # Viento hacia el oeste (u < 0), más fuerte con la altura.
    base_u = -(5.0 + 2.5 * level + rng.uniform(-1.5, 1.5))
    base_v = rng.uniform(-2.0, 2.0)
    period = rng.uniform(18, 36)
    phase = rng.uniform(0, 2 * math.pi)

    latitude, longitude, height = params.latitude, params.longitude, float(height_m)
    points = []
    for step in range(steps + 1):
        age = sign * step * step_hours
        points.append(
            TdumpPoint(
                timestamp=params.start_time + timedelta(hours=age),
                age_hours=age,
                latitude=latitude,
                longitude=longitude,
                height_m=height,
                diagnostics={"PRESSURE": _pressure_hpa(height)},
            )
        )
        angle = 2 * math.pi * step / period + phase
        u = base_u + 2.0 * math.sin(angle)
        v = base_v + 1.5 * math.cos(angle)
        seconds = 3600 * step_hours * sign
        latitude = max(-89.9, min(89.9, latitude + v * seconds / METERS_PER_DEGREE))
        cos_lat = max(0.05, math.cos(math.radians(latitude)))
        longitude += u * seconds / (METERS_PER_DEGREE * cos_lat)
        longitude = (longitude + 180) % 360 - 180
        height = max(10.0, height + 40 * math.sin(angle / 2) + rng.uniform(-30, 30))

    return TdumpTrajectory(
        start_time=params.start_time,
        start_latitude=params.latitude,
        start_longitude=params.longitude,
        start_height_m=float(height_m),
        points=points,
    )


def synthetic_tdump(params: TrajectoryParams) -> str:
    rng = random.Random(int(params.cache_key()[:16], 16))
    trajectories = [
        _trajectory(params, height, level, rng)
        for level, height in enumerate(params.heights_m, start=1)
    ]
    return format_tdump(
        model=params.dataset,
        met_start=params.period[0],
        direction=params.direction,
        vertical_motion=VERTICAL_MOTION_LABELS.get(params.vertical_motion, "OMEGA"),
        trajectories=trajectories,
    )
