"""Atributos de las exportaciones de una corrida (comunes a SHP, KMZ y GeoJSON).

Los nombres de campo tienen como máximo 10 caracteres para respetar el
límite del formato Shapefile (dBASE), y son los mismos en todos los formatos.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.core import geojson
from apps.hysplit.models import Run
from apps.hysplit.params import METEOROLOGY_FORECAST, meteorology_kind
from apps.hysplit.summary import run_summary
from apps.sisaire.measurements.base import COLOMBIA_TZ
from apps.sisaire.measurements.services import (
    RunMeasurements,
    run_measurements,
    station_pollutants,
)
from apps.sisaire.models import SisaireMeasurement

DISCLAIMER = (
    "Air Tracker es una herramienta informativa. Este archivo no constituye un "
    "pronunciamiento oficial del IDEAM ni establece relaciones de causa."
)
SIMULATED_WARNING = (
    "CORRIDA SIMULADA: la trayectoria fue generada por el cliente simulado de Air Tracker "
    "y NO proviene de un cálculo de HYSPLIT. Úsela solo para pruebas."
)

FORECAST_WARNING = (
    "PRONÓSTICO: la trayectoria se calculó con meteorología de pronóstico (GFS). Es un "
    "pronóstico del modelo, no una observación."
)
ARCHIVE_NOTE = (
    "Meteorología de archivo (análisis GDAS1). La trayectoria es un resultado del modelo "
    "HYSPLIT, no una medición."
)
METEOROLOGY_LABELS = {METEOROLOGY_FORECAST: "pronostico"}

# Diccionario de campos (se escribe en LEAME.txt).
LINE_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "altura_m": "Altura inicial de la trayectoria (m sobre el terreno).",
    "direccion": "forward (hacia adelante) o backward (retrotrayectoria).",
    "dataset": "Datos meteorológicos usados (GDAS1, GFS, GFS0P25).",
    "meteo": (
        "pronostico: meteorología de pronóstico (GFS), el resultado es un pronóstico y no una "
        "observación; archivo: análisis meteorológico de archivo (GDAS1)."
    ),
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
STATION_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "codigo": "Código de la estación en SISAIRE (une esta capa con la tabla mediciones).",
    "nombre": "Nombre de la estación.",
    "municipio": "Municipio (DANE).",
    "cod_mpio": "Código DANE del municipio.",
    "depto": "Departamento (DANE).",
    "tipo": "Tipo de estación según el IDEAM (Fija o Indicativa).",
    "variables": "Variables que mide la estación según el IDEAM.",
    "contamin": "Contaminantes consultados para esta exportación.",
    "sis_vig": "Sistema de vigilancia u operador.",
    "dist_km": (
        "Distancia mínima a la trayectoria (km). Es un criterio espacial de selección, "
        "no una relación causal."
    ),
    "n_medic": "Número de mediciones horarias incluidas en el periodo de la corrida.",
    "ficha": "Ficha técnica de la estación en el portal SISAIRE.",
}
MEASUREMENT_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "codigo": "Código de la estación (une esta tabla con la capa estaciones).",
    "contamin": "Contaminante (PM10, PM2.5, O3, NO2, SO2, CO).",
    "ini_utc": "Inicio de la hora de medición en UTC (ISO 8601).",
    "fin_utc": "Fin de la hora de medición en UTC (ISO 8601).",
    "ini_local": "Inicio de la hora en hora local de Colombia (UTC-5), como la publica SISAIRE.",
    "valor": "Concentración medida, tal como la publica SISAIRE (sin procesar ni promediar).",
    "unidad": "Unidad de la concentración.",
    "fuente": (
        "datos.gov.co (histórico anual del IDEAM) o portal SISAIRE (año en curso; "
        "puede ser preliminar)."
    ),
}
SOURCE_LABELS = {
    SisaireMeasurement.Source.OPEN_DATA: "datos.gov.co",
    SisaireMeasurement.Source.PORTAL: "portal SISAIRE",
}


@dataclass(frozen=True)
class ExportData:
    run: Run
    generated_at: datetime
    lines: list[dict[str, Any]]  # features GeoJSON
    points: list[dict[str, Any]]
    title: str
    source: str
    stations: list[dict[str, Any]]  # features GeoJSON (puntos)
    measurements: list[dict[str, Any]]  # filas de la tabla mediciones
    measurement_info: RunMeasurements


def _place(division: dict[str, Any] | None) -> str:
    if not division:
        return ""
    department = division.get("department")
    if department and department != division["name"]:
        return f"{division['name']} ({department})"
    return division["name"]


def _names(items: list[dict[str, Any]]) -> str:
    return "; ".join(_place(item) for item in items)


def _local_iso(value: datetime) -> str:
    return value.astimezone(COLOMBIA_TZ).strftime("%Y-%m-%dT%H:%M:%S-05:00")


def _stations_and_measurements(
    run: Run, info: RunMeasurements
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    stations: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for item in info.stations:
        station = item.station
        measurements = info.measurements.get(station.pk, [])
        stations.append(
            geojson.feature(
                geojson.point(station.location.x, station.location.y),
                {
                    "corrida": run.pk,
                    "codigo": station.code,
                    "nombre": station.name,
                    "municipio": station.municipality,
                    "cod_mpio": station.municipality_code,
                    "depto": station.department,
                    "tipo": station.station_type,
                    "variables": station.variables,
                    "contamin": ", ".join(station_pollutants(station)),
                    "sis_vig": station.network,
                    "dist_km": item.distance_km,
                    "n_medic": len(measurements),
                    "ficha": station.detail_url,
                },
            )
        )
        rows.extend(
            {
                "corrida": run.pk,
                "codigo": station.code,
                "contamin": measurement.pollutant,
                "ini_utc": geojson.utc_iso(measurement.start_time),
                "fin_utc": geojson.utc_iso(measurement.end_time),
                "ini_local": _local_iso(measurement.start_time),
                "valor": measurement.value,
                "unidad": measurement.unit,
                "fuente": SOURCE_LABELS.get(measurement.source, measurement.source),
            }
            for measurement in measurements
        )
    return stations, rows


def build_export_data(run: Run, measurement_info: RunMeasurements | None = None) -> ExportData:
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
        "meteo": METEOROLOGY_LABELS.get(meteorology_kind(run.dataset), "archivo"),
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
    measurement_info = measurement_info or run_measurements(run)
    stations, measurements = _stations_and_measurements(run, measurement_info)
    return ExportData(
        run, generated_at, lines, points, title, source, stations, measurements, measurement_info
    )


def meteorology_note(run: Run) -> str:
    """Aviso de pronóstico o nota de archivo (LEAME, metadatos y descripción del KMZ)."""
    if meteorology_kind(run.dataset) == METEOROLOGY_FORECAST:
        return FORECAST_WARNING
    return ARCHIVE_NOTE


def measurements_note(data: ExportData) -> str:
    """Estado de las mediciones al generar el archivo (va en LEAME y en los metadatos)."""
    info = data.measurement_info
    if not info.stations:
        return (
            f"No hay estaciones SISAIRE a menos de {settings.SISAIRE_STATION_BUFFER_KM:g} km "
            "de la trayectoria."
        )
    if info.status.state == "complete":
        return "Mediciones completas para el periodo de la corrida al generar el archivo."
    return (
        "MEDICIONES INCOMPLETAS: al generar el archivo aún faltaban "
        f"{info.status.missing_days} días-estación por descargar. Vuelva a descargar el "
        "archivo más tarde para obtenerlas."
    )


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
        meteorology_note(run),
        "",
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
        "Capa estaciones (estaciones SISAIRE cercanas a la trayectoria)",
        "--------------------------------------------------------------",
        f"Estaciones vigentes a menos de {settings.SISAIRE_STATION_BUFFER_KM:g} km de alguna "
        "trayectoria.",
        "La cercanía es un criterio espacial de selección; no implica relación causal entre",
        "la masa de aire y las mediciones.",
        *[f"{name}: {description}" for name, description in STATION_FIELDS.items()],
        "",
        "Tabla mediciones (una fila por hora, estación y contaminante)",
        "-------------------------------------------------------------",
        f"Periodo: {geojson.utc_iso(data.measurement_info.window_start)} a "
        f"{geojson.utc_iso(data.measurement_info.window_end)} (UTC), las horas de la corrida.",
        measurements_note(data),
        "Valores tal como los publica SISAIRE, sin procesar ni promediar. Fuentes: conjunto",
        '"Calidad del Aire en Colombia" del IDEAM en datos.gov.co (años cerrados) y portal',
        "SISAIRE (año en curso; pueden ser datos preliminares sujetos a validación).",
        "SISAIRE publica las horas en hora local de Colombia (UTC-5); se incluyen en UTC para",
        "compararlas con la trayectoria y en hora local como referencia.",
        *[f"{name}: {description}" for name, description in MEASUREMENT_FIELDS.items()],
        "",
        "En el Shapefile, los textos de más de 254 caracteres (por ejemplo, listas largas de",
        "municipios) se recortan y terminan en '...'; los formatos KMZ y GeoJSON los conservan",
        "completos. La tabla mediciones va como mediciones.dbf y también como mediciones.csv.",
    ]
    return "\n".join(lines) + "\n"
