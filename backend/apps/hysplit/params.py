"""Parámetros normalizados de una corrida de trayectorias y su llave de caché.

Dos solicitudes con los mismos parámetros normalizados producen la misma
llave y comparten resultado, así que la normalización define qué se considera
"la misma corrida". Ver docs/decisiones-tecnicas.md.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

DIRECTIONS = ("forward", "backward")
# Datasets globales útiles para Colombia; los de alta resolución solo cubren EE. UU.
DATASETS = ("GDAS1", "GFS", "GFS0P25")
DATASET_ALIASES = {"ARCH": "GDAS1"}
# Datos de archivo: una corrida sobre fechas pasadas no cambia y no vence.
ARCHIVE_DATASETS = frozenset({"GDAS1"})
GDAS1_START = datetime(2004, 12, 1, tzinfo=UTC)
METEOROLOGY_ARCHIVE = "archive"
METEOROLOGY_FORECAST = "forecast"
# GFS pronostica hasta 384 h (16 días).
FORECAST_HORIZON = timedelta(hours=384)

MAX_DURATION_HOURS = 120
MAX_HEIGHTS = 3
# Límite de validación propio (la API no lo documenta).
MAX_HEIGHT_M = 10_000
MAX_COORD_DECIMALS = 6

RUN_TYPE_TRAJECTORY = "trajectory"
DEFAULT_VERTICAL_MOTION = "actual"
DEFAULT_ENDPOINT_INTERVAL_MINUTES = 60


def meteorology_kind(dataset: str) -> str:
    """Tipo de meteorología del dataset: archivo (análisis GDAS) o pronóstico (GFS).

    Con meteorología de pronóstico la trayectoria es un pronóstico del modelo y no
    una observación; el IDEAM pide que el resultado lo diga (reunión del 22 de
    septiembre de 2026).
    """
    return METEOROLOGY_ARCHIVE if dataset in ARCHIVE_DATASETS else METEOROLOGY_FORECAST


class InvalidParamsError(ValueError):
    """Parámetros inválidos; errors asocia cada campo con su mensaje."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{field}: {message}" for field, message in errors.items()))
        self.errors = errors


def round_coordinate(value: float, decimals: int) -> float:
    """Redondeo decimal "hacia arriba en el medio" (4,615 → 4,62), estable entre plataformas."""
    quantum = Decimal(1).scaleb(-decimals)
    rounded = float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))
    return rounded + 0.0  # convierte -0.0 en 0.0


@dataclass(frozen=True)
class TrajectoryParams:
    latitude: float
    longitude: float
    start_time: datetime  # UTC, en hora exacta
    direction: str
    duration_hours: int
    heights_m: tuple[int, ...]
    dataset: str
    run_type: str = RUN_TYPE_TRAJECTORY
    vertical_motion: str = DEFAULT_VERTICAL_MOTION
    endpoint_interval_minutes: int = DEFAULT_ENDPOINT_INTERVAL_MINUTES

    def canonical(self) -> dict[str, Any]:
        return {
            "run_type": self.run_type,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "start_time": self.start_time.astimezone(UTC).strftime("%Y-%m-%dT%H:00Z"),
            "direction": self.direction,
            "duration_hours": self.duration_hours,
            "heights_m": list(self.heights_m),
            "dataset": self.dataset,
            "vertical_motion": self.vertical_motion,
            "endpoint_interval_minutes": self.endpoint_interval_minutes,
        }

    @classmethod
    def from_canonical(cls, data: dict[str, Any]) -> "TrajectoryParams":
        return cls(
            latitude=data["latitude"],
            longitude=data["longitude"],
            start_time=datetime.strptime(data["start_time"], "%Y-%m-%dT%H:00Z").replace(
                tzinfo=UTC
            ),
            direction=data["direction"],
            duration_hours=data["duration_hours"],
            heights_m=tuple(data["heights_m"]),
            dataset=data["dataset"],
            run_type=data["run_type"],
            vertical_motion=data["vertical_motion"],
            endpoint_interval_minutes=data["endpoint_interval_minutes"],
        )

    def cache_key(self) -> str:
        payload = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @property
    def period(self) -> tuple[datetime, datetime]:
        """Intervalo de tiempo simulado (inicio, fin), sin importar la dirección."""
        span = timedelta(hours=self.duration_hours)
        if self.direction == "forward":
            return self.start_time, self.start_time + span
        return self.start_time - span, self.start_time

    def expires_at(self, completed_at: datetime, forecast_ttl_hours: int) -> datetime | None:
        """Vigencia en caché: indefinida para datos de archivo sobre fechas pasadas."""
        if self.dataset in ARCHIVE_DATASETS and self.period[1] <= completed_at:
            return None
        return completed_at + timedelta(hours=forecast_ttl_hours)


def normalize_trajectory_params(
    *,
    latitude: float,
    longitude: float,
    start_time: datetime,
    direction: str,
    duration_hours: int,
    heights_m: list[int] | tuple[int, ...],
    dataset: str,
    coord_decimals: int,
    now: datetime | None = None,
) -> TrajectoryParams:
    """Valida y normaliza los parámetros de una corrida de trayectorias.

    - Latitud y longitud se redondean a coord_decimals decimales.
    - La hora se lleva a UTC y se trunca a la hora exacta (la API solo acepta
      horas enteras).
    - Las alturas se ordenan y se eliminan repetidas.
    - El dataset se lleva a mayúsculas y se resuelven sus alias.
    """
    now = now or datetime.now(UTC)
    errors: dict[str, str] = {}

    if not 0 <= coord_decimals <= MAX_COORD_DECIMALS:
        raise ValueError(f"coord_decimals debe estar entre 0 y {MAX_COORD_DECIMALS}.")
    if not -90 <= latitude <= 90:
        errors["latitude"] = "La latitud debe estar entre -90 y 90."
    if not -180 <= longitude <= 180:
        errors["longitude"] = "La longitud debe estar entre -180 y 180."

    direction = direction.strip().lower()
    if direction not in DIRECTIONS:
        errors["direction"] = "La dirección debe ser forward o backward."

    if not 1 <= duration_hours <= MAX_DURATION_HOURS:
        errors["duration_hours"] = f"La duración debe estar entre 1 y {MAX_DURATION_HOURS} horas."

    heights = tuple(sorted(set(heights_m)))
    if not 1 <= len(heights) <= MAX_HEIGHTS:
        errors["heights_m"] = f"Indique entre 1 y {MAX_HEIGHTS} alturas."
    elif not all(0 < height <= MAX_HEIGHT_M for height in heights):
        errors["heights_m"] = f"Cada altura debe estar entre 1 y {MAX_HEIGHT_M} m."

    dataset = dataset.strip().upper()
    dataset = DATASET_ALIASES.get(dataset, dataset)
    if dataset not in DATASETS:
        errors["dataset"] = f"Dataset no soportado. Opciones: {', '.join(DATASETS)}."

    if start_time.tzinfo is None:
        errors["start_time"] = "La fecha y hora deben incluir zona horaria."
    if errors:
        raise InvalidParamsError(errors)

    start = start_time.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    params = TrajectoryParams(
        latitude=round_coordinate(latitude, coord_decimals),
        longitude=round_coordinate(longitude, coord_decimals),
        start_time=start,
        direction=direction,
        duration_hours=duration_hours,
        heights_m=heights,
        dataset=dataset,
    )

    period_start, period_end = params.period
    if dataset in ARCHIVE_DATASETS:
        if period_start < GDAS1_START:
            errors["start_time"] = "GDAS1 tiene datos desde diciembre de 2004."
        elif period_end > now:
            errors["start_time"] = (
                "GDAS1 es un archivo histórico: el periodo simulado debe haber terminado. "
                "Para fechas recientes o futuras use GFS."
            )
    elif period_end > now + FORECAST_HORIZON:
        errors["start_time"] = (
            "El periodo simulado supera el horizonte de pronóstico de GFS (16 días)."
        )
    if errors:
        raise InvalidParamsError(errors)
    return params
