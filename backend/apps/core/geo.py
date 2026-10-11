"""Utilidades geográficas sin dependencias de base de datos (WGS 84)."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class BBox:
    """Rectángulo geográfico en grados: oeste, sur, este y norte."""

    west: float
    south: float
    east: float
    north: float

    def __post_init__(self) -> None:
        if not (-180 <= self.west < self.east <= 180):
            raise ValueError("La longitud debe cumplir -180 ≤ oeste < este ≤ 180.")
        if not (-90 <= self.south < self.north <= 90):
            raise ValueError("La latitud debe cumplir -90 ≤ sur < norte ≤ 90.")

    @classmethod
    def parse(cls, value: str) -> "BBox":
        """Lee el formato "oeste,sur,este,norte"."""
        parts = [part.strip() for part in value.split(",")]
        if len(parts) != 4:
            raise ValueError("El área debe tener el formato oeste,sur,este,norte.")
        try:
            west, south, east, north = (float(part) for part in parts)
        except ValueError as exc:
            raise ValueError("Las coordenadas del área deben ser números.") from exc
        return cls(west, south, east, north)

    @property
    def area_deg2(self) -> float:
        return (self.east - self.west) * (self.north - self.south)

    def snapped(self) -> "BBox":
        """Amplía el rectángulo a grados enteros, para reutilizar consultas cercanas."""
        return BBox(
            max(-180.0, float(math.floor(self.west))),
            max(-90.0, float(math.floor(self.south))),
            min(180.0, float(math.ceil(self.east))),
            min(90.0, float(math.ceil(self.north))),
        )

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.west, self.south, self.east, self.north)

    def __str__(self) -> str:
        return ",".join(f"{value:g}" for value in self.as_tuple())
