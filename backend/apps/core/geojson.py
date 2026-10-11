"""Construcción de GeoJSON (RFC 7946, coordenadas lon/lat en WGS 84)."""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

# Seis decimales ≈ 0,1 m: más que suficiente para visualización.
COORD_DECIMALS = 6


def point(longitude: float, latitude: float) -> dict[str, Any]:
    return {
        "type": "Point",
        "coordinates": [round(longitude, COORD_DECIMALS), round(latitude, COORD_DECIMALS)],
    }


def line_string(coords: Iterable[tuple[float, float]]) -> dict[str, Any]:
    return {
        "type": "LineString",
        "coordinates": [
            [round(lon, COORD_DECIMALS), round(lat, COORD_DECIMALS)] for lon, lat in coords
        ],
    }


def feature(
    geometry: dict[str, Any], properties: dict[str, Any], feature_id: Any = None
) -> dict[str, Any]:
    result: dict[str, Any] = {"type": "Feature", "geometry": geometry, "properties": properties}
    if feature_id is not None:
        result["id"] = feature_id
    return result


def feature_collection(
    features: list[dict[str, Any]], metadata: dict[str, Any] | None = None
) -> dict[str, Any]:
    result: dict[str, Any] = {"type": "FeatureCollection", "features": features}
    if metadata is not None:
        result["metadata"] = metadata
    return result


def utc_iso(value: datetime | None) -> str | None:
    """Fecha y hora en ISO 8601 con sufijo Z, igual que el resto de la API."""
    if value is None:
        return None
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
