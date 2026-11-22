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
from apps.firms.runs import RunHotspots, run_hotspots
from apps.hysplit.meteorology import met_files_label, run_met_files
from apps.hysplit.models import Run
from apps.hysplit.params import METEOROLOGY_FORECAST, meteorology_kind
from apps.hysplit.summary import node_divisions, run_summary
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
ID_TRAY = (
    "Identificador de la trayectoria: corrida-altura (por ejemplo 8-100). Une la capa "
    "trayectorias con la capa puntos."
)
NAME_FIELD = "Nombre legible: origen, dirección, altura inicial, inicio (UTC) y corrida."
LINE_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "id_tray": ID_TRAY,
    "nombre": NAME_FIELD,
    "altura_m": "Altura inicial de la trayectoria (m sobre el terreno).",
    "direccion": "forward (trayectoria) o backward (retrotrayectoria).",
    "dataset": "Datos meteorológicos usados (GDAS1, GFS, GFS0P25).",
    "arch_met": (
        "Archivo(s) meteorológico(s) con que HYSPLIT calculó la trayectoria, según su salida. "
        "En GDAS1, el archivo semanal (por ejemplo gdas1.feb25.w3); 'o current7days' indica "
        "que la semana pudo no estar publicada aún y NOAA usó current7days (mismos datos)."
    ),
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
    "id_tray": ID_TRAY,
    "nombre": NAME_FIELD,
    "altura_m": "Altura inicial de la trayectoria a la que pertenece el nodo (m).",
    "direccion": "forward (trayectoria) o backward (retrotrayectoria).",
    "inicio_utc": "Fecha y hora de inicio de la corrida en UTC (ISO 8601).",
    "duracion_h": "Duración simulada de la corrida (horas).",
    "meteo": "pronostico (GFS) o archivo (GDAS1); ver la capa trayectorias.",
    "secuencia": "Orden del nodo desde el origen (0 = origen).",
    "fecha_utc": "Fecha y hora del nodo en UTC (ISO 8601).",
    "edad_h": "Horas desde el inicio (negativas en retrotrayectorias).",
    "lat": "Latitud del nodo.",
    "lon": "Longitud del nodo.",
    "alt_m": "Altitud del nodo (m sobre el terreno).",
    "presion": "Presión en el nodo (hPa).",
    "municipio": "Municipio (DANE) donde está el nodo; vacío fuera de Colombia.",
    "depto": "Departamento (DANE) donde está el nodo; vacío fuera de Colombia.",
    "simulada": "SI si la corrida es simulada (no proviene de HYSPLIT).",
}
ID_EST = (
    "Identificador de la estación en la corrida: corrida-código. Une la capa estaciones con "
    "la tabla mediciones (en una exportación de varias corridas, una estación cercana a dos "
    "corridas aparece una vez por corrida)."
)
STATION_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "id_est": ID_EST,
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
    "id_est": ID_EST,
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
ID_PCALOR = (
    "Identificador del punto de calor en la corrida: corrida-identificador interno de Air Tracker."
)
HOTSPOT_FIELDS = {
    "corrida": "Identificador de la corrida en Air Tracker.",
    "id_pcalor": ID_PCALOR,
    "fuente": (
        "Fuente de FIRMS: satélite y procesamiento (SP: estándar, histórico; NRT: casi tiempo "
        "real)."
    ),
    "satelite": "Satélite según FIRMS (N: S-NPP, N20: NOAA-20, N21: NOAA-21, T: Terra, A: Aqua).",
    "instrum": "Instrumento (VIIRS o MODIS).",
    "fecha_utc": "Fecha y hora de la detección en UTC (ISO 8601), paso del satélite.",
    "fecha_loc": "Fecha y hora de la detección en hora local de Colombia (UTC-5).",
    "confianza": "Confianza según FIRMS: VIIRS l/n/h (baja, nominal, alta); MODIS de 0 a 100.",
    "brillo_k": "Temperatura de brillo (K): banda I4 en VIIRS, banda 21/22 en MODIS.",
    "frp_mw": "Potencia radiativa del fuego (MW).",
    "dia_noche": "D: detección diurna; N: nocturna.",
    "lat": "Latitud de la detección (centro del píxel).",
    "lon": "Longitud de la detección (centro del píxel).",
    "dist_km": (
        "Distancia mínima a la trayectoria (km). Es un criterio espacial de selección, "
        "no una relación causal."
    ),
}
SOURCE_LABELS = {
    SisaireMeasurement.Source.OPEN_DATA: "datos.gov.co",
    SisaireMeasurement.Source.PORTAL: "portal SISAIRE",
}


@dataclass(frozen=True)
class ExportData:
    """Contenido de un archivo exportado: una corrida o varias combinadas."""

    runs: list[Run]
    measurement_infos: list[RunMeasurements]
    generated_at: datetime
    lines: list[dict[str, Any]]  # features GeoJSON
    points: list[dict[str, Any]]
    title: str
    source: str
    stations: list[dict[str, Any]]  # features GeoJSON (puntos)
    measurements: list[dict[str, Any]]  # filas de la tabla mediciones
    hotspot_infos: list[RunHotspots]
    hotspots: list[dict[str, Any]]  # features GeoJSON (puntos)

    @property
    def combined(self) -> bool:
        return len(self.runs) > 1

    @property
    def simulated(self) -> bool:
        return any(run.simulated for run in self.runs)

    @property
    def stations_km(self) -> float:
        """Radio de las estaciones (el mismo para todas las corridas del archivo)."""
        return self.measurement_infos[0].buffer_km

    @property
    def hotspots_km(self) -> float:
        """Radio de los puntos de calor (el mismo para todas las corridas del archivo)."""
        return self.hotspot_infos[0].buffer_km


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
                    "id_est": f"{run.pk}-{station.code}",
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
                "id_est": f"{run.pk}-{station.code}",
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


def _hotspots(run: Run, info: RunHotspots) -> list[dict[str, Any]]:
    features = []
    for item in info.hotspots:
        hotspot = item.hotspot
        features.append(
            geojson.feature(
                geojson.point(hotspot.longitude, hotspot.latitude),
                {
                    "corrida": run.pk,
                    "id_pcalor": f"{run.pk}-{hotspot.pk}",
                    "fuente": hotspot.source,
                    "satelite": hotspot.satellite,
                    "instrum": hotspot.instrument,
                    "fecha_utc": geojson.utc_iso(hotspot.acquired_at),
                    "fecha_loc": _local_iso(hotspot.acquired_at),
                    "confianza": hotspot.confidence,
                    "brillo_k": hotspot.brightness,
                    "frp_mw": hotspot.frp,
                    "dia_noche": hotspot.daynight,
                    "lat": hotspot.latitude,
                    "lon": hotspot.longitude,
                    "dist_km": item.distance_km,
                },
            )
        )
    return features


DIRECTION_SHORT = {"forward": "trayectoria", "backward": "retrotrayectoria"}
SIMULATED_SOURCE = "Simulada por Air Tracker (no es un cálculo de HYSPLIT)"
NOAA_SOURCE = "NOAA Air Resources Laboratory, HYSPLIT (READY Web API)"


def trajectory_name(run: Run, place: str, height_m: int) -> str:
    """Nombre legible de una trayectoria, para leyendas y etiquetas en un SIG."""
    where = place or f"{run.latitude:.2f}, {run.longitude:.2f}"
    direction = DIRECTION_SHORT.get(run.direction, run.direction)
    return (
        f"{where} · {direction} · {height_m} m · {run.start_time:%Y-%m-%d %H} UTC · "
        f"corrida {run.pk}"
    )


@dataclass(frozen=True)
class _RunPart:
    lines: list[dict[str, Any]]
    points: list[dict[str, Any]]
    stations: list[dict[str, Any]]
    measurements: list[dict[str, Any]]
    hotspots: list[dict[str, Any]]


def _run_part(
    run: Run, info: RunMeasurements, hotspot_info: RunHotspots, generated_at: datetime
) -> _RunPart:
    summary = run_summary(run)
    divisions = node_divisions(run)
    simulated = "SI" if run.simulated else "NO"
    source = SIMULATED_SOURCE if run.simulated else NOAA_SOURCE
    place = _place(summary["origin_municipality"])
    by_height = {item["height_m"]: item for item in summary["trajectories"]}
    meteo = METEOROLOGY_LABELS.get(meteorology_kind(run.dataset), "archivo")
    met_files = met_files_label(run_met_files(run))

    lines: list[dict[str, Any]] = []
    points: list[dict[str, Any]] = []
    for trajectory in run.trajectories.prefetch_related("points").all():
        height = trajectory.height_m
        line_info = by_height[height]
        identity = {
            "corrida": run.pk,
            "id_tray": f"{run.pk}-{height}",
            "nombre": trajectory_name(run, place, height),
            "altura_m": height,
            "direccion": run.direction,
        }
        lines.append(
            geojson.feature(
                geojson.line_string(trajectory.path.coords),
                {
                    **identity,
                    "dataset": run.dataset,
                    "arch_met": met_files,
                    "meteo": meteo,
                    "inicio_utc": geojson.utc_iso(run.start_time),
                    "duracion_h": run.duration_hours,
                    "orig_lat": run.latitude,
                    "orig_lon": run.longitude,
                    "lugar": place,
                    "dist_km": line_info["distance_km"],
                    "alt_min_m": line_info["altitude_min_m"],
                    "alt_max_m": line_info["altitude_max_m"],
                    "n_puntos": line_info["points"],
                    "deptos": _names(line_info["departments"]),
                    "municipios": _names(line_info["municipalities"]),
                    "simulada": simulated,
                    "fuente": source,
                    "generado": geojson.utc_iso(generated_at),
                },
            )
        )
        for node in trajectory.points.all():
            division = divisions.get(node.pk, {})
            points.append(
                geojson.feature(
                    geojson.point(node.location.x, node.location.y),
                    {
                        **identity,
                        "inicio_utc": geojson.utc_iso(run.start_time),
                        "duracion_h": run.duration_hours,
                        "meteo": meteo,
                        "secuencia": node.sequence,
                        "fecha_utc": geojson.utc_iso(node.timestamp),
                        "edad_h": node.age_hours,
                        "lat": round(node.location.y, 4),
                        "lon": round(node.location.x, 4),
                        "alt_m": round(node.altitude_m, 1),
                        "presion": (
                            round(node.pressure_hpa, 1) if node.pressure_hpa is not None else None
                        ),
                        "municipio": division.get("municipality") or "",
                        "depto": division.get("department") or "",
                        "simulada": simulated,
                    },
                )
            )
    stations, measurements = _stations_and_measurements(run, info)
    return _RunPart(lines, points, stations, measurements, _hotspots(run, hotspot_info))


def _source_text(runs: list[Run]) -> str:
    kinds = {run.simulated for run in runs}
    if kinds == {True}:
        return SIMULATED_SOURCE
    if kinds == {False}:
        return NOAA_SOURCE
    return f"{NOAA_SOURCE}, y corridas simuladas por Air Tracker (ver el campo simulada)"


def build_export_data(
    run: Run,
    measurement_info: RunMeasurements | None = None,
    hotspot_info: RunHotspots | None = None,
) -> ExportData:
    """Datos para exportar una corrida."""
    return build_combined_export_data(
        [run],
        [measurement_info or run_measurements(run)],
        [hotspot_info or run_hotspots(run)],
    )


def build_combined_export_data(
    runs: list[Run],
    measurement_infos: list[RunMeasurements] | None = None,
    hotspot_infos: list[RunHotspots] | None = None,
) -> ExportData:
    """Datos para exportar varias corridas en un solo archivo (o una sola)."""
    infos = measurement_infos or [run_measurements(run) for run in runs]
    fires = hotspot_infos or [run_hotspots(run) for run in runs]
    generated_at = timezone.now()
    parts = [
        _run_part(run, info, fire, generated_at)
        for run, info, fire in zip(runs, infos, fires, strict=True)
    ]
    if len(runs) == 1:
        run = runs[0]
        title = (
            f"Air Tracker · corrida {run.pk} · {run.get_direction_display()} · {run.dataset} · "
            f"{run.start_time:%Y-%m-%d %H} UTC"
        )
    else:
        title = f"Air Tracker · {len(runs)} corridas ({', '.join(str(r.pk) for r in runs)})"
    return ExportData(
        runs=runs,
        measurement_infos=infos,
        generated_at=generated_at,
        lines=[f for part in parts for f in part.lines],
        points=[f for part in parts for f in part.points],
        title=title,
        source=_source_text(runs),
        stations=[f for part in parts for f in part.stations],
        measurements=[row for part in parts for row in part.measurements],
        hotspot_infos=fires,
        hotspots=[f for part in parts for f in part.hotspots],
    )


MIXED_METEOROLOGY_NOTE = (
    "Este archivo combina corridas con meteorología de pronóstico (GFS; campo meteo = "
    "pronostico: son pronósticos del modelo, no observaciones) y de archivo (GDAS1)."
)


def meteorology_note(data: ExportData) -> str:
    """Aviso de pronóstico o nota de archivo (LEAME, metadatos y descripción del KMZ)."""
    kinds = {meteorology_kind(run.dataset) for run in data.runs}
    if len(kinds) > 1:
        return MIXED_METEOROLOGY_NOTE
    return FORECAST_WARNING if kinds == {METEOROLOGY_FORECAST} else ARCHIVE_NOTE


def measurements_note(data: ExportData) -> str:
    """Estado de las mediciones al generar el archivo (va en LEAME y en los metadatos)."""
    pairs = list(zip(data.runs, data.measurement_infos, strict=True))
    if not any(info.stations for _, info in pairs):
        return (
            f"No hay estaciones SISAIRE a menos de {data.stations_km:g} km "
            "de la trayectoria."
        )
    incomplete = [
        (run, info) for run, info in pairs if info.stations and info.status.state != "complete"
    ]
    if not incomplete:
        return "Mediciones completas para el periodo de la corrida al generar el archivo."
    missing = sum(info.status.missing_days for _, info in incomplete)
    which = (
        f" (corridas {', '.join(str(run.pk) for run, _ in incomplete)})" if data.combined else ""
    )
    return (
        f"MEDICIONES INCOMPLETAS: al generar el archivo aún faltaban {missing} días-estación "
        f"por descargar{which}. Vuelva a descargar el archivo más tarde para obtenerlas."
    )


FIRMS_CITATION = (
    "Datos de puntos de calor: NASA Fire Information for Resource Management System (FIRMS), "
    "https://firms.modaps.eosdis.nasa.gov/, parte del ESDIS de la NASA."
)


def hotspots_note(data: ExportData) -> str:
    """Estado de los puntos de calor FIRMS al generar el archivo (LEAME y metadatos)."""
    pairs = list(zip(data.runs, data.hotspot_infos, strict=True))
    problems = []
    for run, info in pairs:
        prefix = f"corrida {run.pk}: " if data.combined else ""
        if info.error:
            problems.append(f"{prefix}{info.error}")
        elif info.truncated:
            problems.append(
                f"{prefix}se incluyen solo los primeros {settings.FIRMS_MAX_FEATURES} puntos "
                "(FIRMS_MAX_FEATURES)."
            )
    count = sum(len(info.hotspots) for _, info in pairs)
    text = (
        f"{count} puntos de calor a menos de {data.hotspots_km:g} km de la "
        "trayectoria en las horas de la corrida."
    )
    if problems:
        text = f"PUNTOS DE CALOR INCOMPLETOS ({'; '.join(problems)}) {text}"
    return text


def readme_text(data: ExportData) -> str:
    lines = [
        data.title,
        "=" * len(data.title),
        "",
    ]
    if data.simulated:
        lines += [SIMULATED_WARNING, ""]
    if data.combined:
        lines += [
            f"Exportación combinada de {len(data.runs)} corridas. Cada trayectoria se identifica "
            "con id_tray (corrida-altura) y nombre; cada estación, con id_est (corrida-código).",
            "",
        ]
    lines += [
        meteorology_note(data),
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
        f"Estaciones vigentes a menos de {data.stations_km:g} km (radio elegido) de alguna "
        "trayectoria.",
        "La cercanía es un criterio espacial de selección; no implica relación causal entre",
        "la masa de aire y las mediciones.",
        *[f"{name}: {description}" for name, description in STATION_FIELDS.items()],
        "",
        "Tabla mediciones (una fila por hora, estación y contaminante)",
        "-------------------------------------------------------------",
        *[
            f"Periodo{f' de la corrida {run.pk}' if data.combined else ''}: "
            f"{geojson.utc_iso(info.window_start)} a {geojson.utc_iso(info.window_end)} (UTC), "
            "las horas de la corrida."
            for run, info in zip(data.runs, data.measurement_infos, strict=True)
        ],
        measurements_note(data),
        "Valores tal como los publica SISAIRE, sin procesar ni promediar. Fuentes: conjunto",
        '"Calidad del Aire en Colombia" del IDEAM en datos.gov.co (años cerrados) y portal',
        "SISAIRE (año en curso; pueden ser datos preliminares sujetos a validación).",
        "SISAIRE publica las horas en hora local de Colombia (UTC-5); se incluyen en UTC para",
        "compararlas con la trayectoria y en hora local como referencia.",
        *[f"{name}: {description}" for name, description in MEASUREMENT_FIELDS.items()],
        "",
        "Capa puntos_calor (puntos de calor FIRMS cercanos a la trayectoria)",
        "--------------------------------------------------------------------",
        f"Detecciones a menos de {data.hotspots_km:g} km (radio elegido) de alguna trayectoria,",
        "en las horas de la corrida (las mismas de la tabla mediciones).",
        "La cercanía es un criterio espacial de selección; no implica que el fuego haya",
        "influido en la masa de aire ni en las mediciones.",
        *[
            f"Fuentes{f' de la corrida {run.pk}' if data.combined else ''}: "
            f"{', '.join(info.sources) or 'ninguna'}."
            for run, info in zip(data.runs, data.hotspot_infos, strict=True)
        ],
        "Para cada satélite se usa el procesamiento estándar (SP) en los días que FIRMS ya",
        "publicó y el casi tiempo real (NRT) después; nunca los dos el mismo día.",
        "Cada punto corresponde al paso de un satélite (VIIRS y MODIS pasan unas pocas veces",
        "al día): un periodo sin detecciones no significa que no haya habido fuego.",
        hotspots_note(data),
        FIRMS_CITATION,
        *[f"{name}: {description}" for name, description in HOTSPOT_FIELDS.items()],
        "",
        "En el Shapefile, los textos de más de 254 caracteres (por ejemplo, listas largas de",
        "municipios) se recortan y terminan en '...'; los formatos KMZ y GeoJSON los conservan",
        "completos. La tabla mediciones va como mediciones.dbf y también como mediciones.csv.",
    ]
    return "\n".join(lines) + "\n"
