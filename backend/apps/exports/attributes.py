"""Atributos de las exportaciones de una corrida (comunes a SHP, KMZ y GeoJSON).

Los nombres de campo tienen como máximo 10 caracteres para respetar el
límite del formato Shapefile (dBASE), y son los mismos en todos los formatos.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.utils import timezone

from apps.core import geojson
from apps.hysplit.models import Run
from apps.hysplit.summary import run_summary

DISCLAIMER = (
    "Air Tracker es una herramienta informativa. Este archivo no constituye un "
    "pronunciamiento oficial del IDEAM ni establece relaciones de causa."
)
SIMULATED_WARNING = (
    "CORRIDA SIMULADA: la trayectoria fue generada por el cliente simulado de Air Tracker "
    "y NO proviene de un cálculo de HYSPLIT. Úsela solo para pruebas."
)

# Diccionario de campos (se escribe en LEAME.txt).
LINE_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "altura_m": "Altura inicial de la trayectoria (m sobre el terreno).",
    "direccion": "forward (hacia adelante) o backward (retrotrayectoria).",
    "dataset": "Datos meteorológicos usados (GDAS1, GFS, GFS0P25).",
    "inicio_utc": "Fecha y hora de inicio en UTC (ISO 8601).",
    "duracion_h": "Duración simulada (horas).",
    "orig_lat": "Latitud del origen usada en el cálculo (redondeada para la caché).",
    "orig_lon": "Longitud del origen usada en el cálculo.",
    "lugar": "Municipio del origen (DANE), si aplica.",
    "dist_km": "Distancia recorrida medida sobre el elipsoide (km).",
    "alt_min_m": "Altitud mínima de la trayectoria (m sobre el terreno).",
    "alt_max_m": "Altitud máxima de la trayectoria (m sobre el terreno).",
    "n_puntos": "Número de nodos de la trayectoria.",
    "deptos": "Departamentos atravesados, en orden desde el origen.",
    "municipios": "Municipios atravesados, en orden desde el origen.",
    "simulada": "SI si la corrida es simulada (no proviene de HYSPLIT).",
    "fuente": "Fuente de la trayectoria.",
    "generado": "Fecha y hora de generación del archivo (UTC).",
}
POINT_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "altura_m": "Altura inicial de la trayectoria a la que pertenece el nodo (m).",
    "secuencia": "Orden del nodo desde el origen (0 = origen).",
    "fecha_utc": "Fecha y hora del nodo en UTC (ISO 8601).",
    "edad_h": "Horas desde el inicio (negativas en retrotrayectorias).",
    "lat": "Latitud del nodo.",
    "lon": "Longitud del nodo.",
    "alt_m": "Altitud del nodo (m sobre el terreno).",
    "presion": "Presión en el nodo (hPa).",
    "simulada": "SI si la corrida es simulada (no proviene de HYSPLIT).",
}


@dataclass(frozen=True)
class ExportData:
    run: Run
    generated_at: datetime
    lines: list[dict[str, Any]]  # features GeoJSON
    points: list[dict[str, Any]]
    title: str
    source: str


def _place(division: dict[str, Any] | None) -> str:
    if not division:
        return ""
    department = division.get("department")
    if department and department != division["name"]:
        return f"{division['name']} ({department})"
    return division["name"]


def _names(items: list[dict[str, Any]]) -> str:
    return "; ".join(_place(item) for item in items)


def build_export_data(run: Run) -> ExportData:
    summary = run_summary(run)
    generated_at = timezone.now()
    simulated = "SI" if run.simulated else "NO"
    source = (
        "Simulada por Air Tracker (no es un cálculo de HYSPLIT)"
        if run.simulated
        else "NOAA Air Resources Laboratory, HYSPLIT (READY Web API)"
    )
    by_height = {item["height_m"]: item for item in summary["trajectories"]}
    common = {
        "corrida": run.pk,
        "direccion": run.direction,
        "dataset": run.dataset,
        "inicio_utc": geojson.utc_iso(run.start_time),
        "duracion_h": run.duration_hours,
        "orig_lat": run.latitude,
        "orig_lon": run.longitude,
        "lugar": _place(summary["origin_municipality"]),
    }

    lines: list[dict[str, Any]] = []
    points: list[dict[str, Any]] = []
    for trajectory in run.trajectories.prefetch_related("points").all():
        info = by_height[trajectory.height_m]
        lines.append(
            geojson.feature(
                geojson.line_string(trajectory.path.coords),
                {
                    "corrida": run.pk,
                    "altura_m": trajectory.height_m,
                    **{k: v for k, v in common.items() if k != "corrida"},
                    "dist_km": info["distance_km"],
                    "alt_min_m": info["altitude_min_m"],
                    "alt_max_m": info["altitude_max_m"],
                    "n_puntos": info["points"],
                    "deptos": _names(info["departments"]),
                    "municipios": _names(info["municipalities"]),
                    "simulada": simulated,
                    "fuente": source,
                    "generado": geojson.utc_iso(generated_at),
                },
            )
        )
        for node in trajectory.points.all():
            points.append(
                geojson.feature(
                    geojson.point(node.location.x, node.location.y),
                    {
                        "corrida": run.pk,
                        "altura_m": trajectory.height_m,
                        "secuencia": node.sequence,
                        "fecha_utc": geojson.utc_iso(node.timestamp),
                        "edad_h": node.age_hours,
                        "lat": round(node.location.y, 4),
                        "lon": round(node.location.x, 4),
                        "alt_m": round(node.altitude_m, 1),
                        "presion": (
                            round(node.pressure_hpa, 1) if node.pressure_hpa is not None else None
                        ),
                        "simulada": simulated,
                    },
                )
            )

    title = (
        f"Air Tracker · corrida {run.pk} · {run.get_direction_display()} · {run.dataset} · "
        f"{run.start_time:%Y-%m-%d %H} UTC"
    )
    return ExportData(run, generated_at, lines, points, title, source)


def readme_text(data: ExportData) -> str:
    run = data.run
    lines = [
        data.title,
        "=" * len(data.title),
        "",
    ]
    if run.simulated:
        lines += [SIMULATED_WARNING, ""]
    lines += [
        DISCLAIMER,
        "",
        f"Fuente de la trayectoria: {data.source}.",
        f"Generado: {geojson.utc_iso(data.generated_at)}.",
        "Sistema de referencia: WGS 84 (EPSG:4326).",
        "Límites administrativos: DANE, Marco Geoestadístico Nacional.",
        "",
        "Capa trayectorias (líneas, una por altura)",
        "------------------------------------------",
        *[f"{name}: {description}" for name, description in LINE_FIELDS.items()],
        "",
        "Capa puntos (nodos de cada trayectoria)",
        "---------------------------------------",
        *[f"{name}: {description}" for name, description in POINT_FIELDS.items()],
        "",
        "En el Shapefile, los textos de más de 254 caracteres (por ejemplo, listas largas de",
        "municipios) se recortan y terminan en '...'; los formatos KMZ y GeoJSON los conservan",
        "completos.",
    ]
    return "\n".join(lines) + "\n"
