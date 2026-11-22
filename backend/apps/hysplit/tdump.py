"""Lectura y escritura del archivo tdump de HYSPLIT (puntos de la trayectoria).

Estructura según la guía de usuario de HYSPLIT ("Trajectory Endpoints File"):

1. Número de mallas meteorológicas (y versión del formato).
2. Una línea por malla: modelo, año, mes, día, hora, hora de pronóstico.
3. Número de trayectorias, dirección (FORWARD/BACKWARD) y movimiento vertical.
4. Una línea por trayectoria con su inicio: año, mes, día, hora, lat, lon, altura.
5. Número de variables de diagnóstico y sus nombres (la primera suele ser PRESSURE).
6. Una línea por punto: trayectoria, malla, año, mes, día, hora, minuto, hora de
   pronóstico, edad (h), lat, lon, altura (m sobre el terreno) y diagnósticos.

Los años vienen con dos dígitos. Los campos están separados por espacios, así
que se leen por tokens y no por columnas fijas.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime


class TdumpParseError(ValueError):
    """El texto no tiene el formato tdump esperado."""


@dataclass(frozen=True)
class MetGrid:
    """Archivo meteorológico que HYSPLIT declara en el encabezado: modelo e inicio."""

    model: str
    start: datetime
    forecast_hour: int = 0


@dataclass(frozen=True)
class TdumpPoint:
    timestamp: datetime
    age_hours: float
    latitude: float
    longitude: float
    height_m: float
    diagnostics: dict[str, float] = field(default_factory=dict)
    grid: int = 1  # número (desde 1) del archivo meteorológico con que se calculó

    @property
    def pressure_hpa(self) -> float | None:
        return self.diagnostics.get("PRESSURE")


@dataclass(frozen=True)
class TdumpTrajectory:
    start_time: datetime
    start_latitude: float
    start_longitude: float
    start_height_m: float
    points: list[TdumpPoint]


@dataclass(frozen=True)
class Tdump:
    direction: str
    vertical_motion: str
    met_grids: list[MetGrid]
    diagnostic_names: list[str]
    trajectories: list[TdumpTrajectory]

    @property
    def met_models(self) -> list[str]:
        return [grid.model for grid in self.met_grids]


def _year(token: str) -> int:
    value = int(token)
    if value >= 1000:
        return value
    return 2000 + value if value < 70 else 1900 + value


def _met_grid(tokens: list[str]) -> MetGrid:
    """Línea de malla: modelo, año, mes, día, hora y hora de pronóstico."""
    year, month, day, hour = _year(tokens[1]), *(int(t) for t in tokens[2:5])
    forecast_hour = int(tokens[5]) if len(tokens) > 5 else 0
    return MetGrid(tokens[0], datetime(year, month, day, hour, tzinfo=UTC), forecast_hour)


def parse_tdump(text: str) -> Tdump:
    lines = [line for line in text.splitlines() if line.strip()]
    try:
        pos = 0
        grid_count = int(lines[pos].split()[0])
        pos += 1
        grids = [_met_grid(lines[pos + i].split()) for i in range(grid_count)]
        pos += grid_count

        tokens = lines[pos].split()
        trajectory_count = int(tokens[0])
        direction = tokens[1].upper()
        vertical_motion = tokens[2] if len(tokens) > 2 else ""
        pos += 1

        starts = []
        for i in range(trajectory_count):
            tokens = lines[pos + i].split()
            year, month, day, hour = _year(tokens[0]), *(int(t) for t in tokens[1:4])
            latitude, longitude, height = (float(t) for t in tokens[-3:])
            starts.append(
                (datetime(year, month, day, hour, tzinfo=UTC), latitude, longitude, height)
            )
        pos += trajectory_count

        tokens = lines[pos].split()
        diagnostic_count = int(tokens[0])
        diagnostic_names = tokens[1 : 1 + diagnostic_count]
        pos += 1

        points: dict[int, list[TdumpPoint]] = {i: [] for i in range(1, trajectory_count + 1)}
        for line in lines[pos:]:
            tokens = line.split()
            if len(tokens) < 12:
                raise TdumpParseError(f"Línea de punto incompleta: {line.strip()!r}")
            index = int(tokens[0])
            year = _year(tokens[2])
            month, day, hour, minute = (int(t) for t in tokens[3:7])
            diagnostics = {
                name: float(value)
                for name, value in zip(diagnostic_names, tokens[12:], strict=False)
            }
            points[index].append(
                TdumpPoint(
                    timestamp=datetime(year, month, day, hour, minute, tzinfo=UTC),
                    age_hours=float(tokens[8]),
                    latitude=float(tokens[9]),
                    longitude=float(tokens[10]),
                    height_m=float(tokens[11]),
                    diagnostics=diagnostics,
                    grid=int(tokens[1]),
                )
            )
    except TdumpParseError:
        raise
    except (IndexError, KeyError, ValueError) as exc:
        raise TdumpParseError(f"Formato tdump inválido: {exc}") from exc

    trajectories = [
        TdumpTrajectory(
            start_time=start_time,
            start_latitude=latitude,
            start_longitude=longitude,
            start_height_m=height,
            points=points[index],
        )
        for index, (start_time, latitude, longitude, height) in enumerate(starts, start=1)
    ]
    return Tdump(direction, vertical_motion, grids, diagnostic_names, trajectories)


def format_tdump(
    *,
    grids: list[MetGrid],
    direction: str,
    vertical_motion: str,
    trajectories: list[TdumpTrajectory],
) -> str:
    """Escribe un tdump con un diagnóstico (PRESSURE), como lo hace HYSPLIT."""

    def date_fields(moment: datetime) -> str:
        return f"{moment.year % 100:6d}{moment.month:6d}{moment.day:6d}{moment.hour:6d}"

    lines = [f"{len(grids):6d}{1:6d}"]
    lines += [
        f"{grid.model:>8s}{date_fields(grid.start)}{grid.forecast_hour:6d}" for grid in grids
    ]
    lines.append(f"{len(trajectories):6d} {direction.upper():<8s} {vertical_motion:<8s}")
    for trajectory in trajectories:
        lines.append(
            f"{date_fields(trajectory.start_time)}"
            f"{trajectory.start_latitude:9.3f}{trajectory.start_longitude:9.3f}"
            f"{trajectory.start_height_m:8.1f}"
        )
    lines.append(f"{1:6d} {'PRESSURE':<8s}")

    # HYSPLIT intercala los puntos: para cada instante, todas las trayectorias.
    steps = max((len(t.points) for t in trajectories), default=0)
    for step in range(steps):
        for index, trajectory in enumerate(trajectories, start=1):
            if step >= len(trajectory.points):
                continue
            point = trajectory.points[step]
            pressure = point.pressure_hpa if point.pressure_hpa is not None else 0.0
            lines.append(
                f"{index:6d}{point.grid:6d}{date_fields(point.timestamp)}"
                f"{point.timestamp.minute:6d}"
                f"{0:6d}{point.age_hours:8.1f}{point.latitude:9.3f}{point.longitude:9.3f}"
                f"{point.height_m:9.1f}{pressure:9.1f}"
            )
    return "\n".join(lines) + "\n"
