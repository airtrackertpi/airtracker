"""Generación de archivos SIG de una corrida: Shapefile (zip), KMZ y GeoJSON."""

import csv
import io
import json
import subprocess
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from django.conf import settings

from apps.boundaries.services import municipality_at
from apps.boundaries.text import normalize_name
from apps.exports.attributes import (
    DIRECTION_SHORT,
    DISCLAIMER,
    SIMULATED_WARNING,
    ExportData,
    build_combined_export_data,
    build_export_data,
    hotspots_note,
    measurements_note,
    meteorology_note,
    readme_text,
)
from apps.exports.models import Export
from apps.firms.runs import run_hotspots
from apps.hysplit.models import Run
from apps.sisaire.measurements.services import run_measurements

EXPORT_FORMATS = ("shp", "kmz", "geojson")
EXTENSIONS = {"shp": "zip", "kmz": "kmz", "geojson": "geojson"}
CONTENT_TYPES = {
    "shp": "application/zip",
    "kmz": "application/vnd.google-earth.kmz",
    "geojson": "application/geo+json",
}
# Mismos colores por altura que el mapa (rojo, azul y verde, como HYSPLIT).
# KML usa el orden aabbggrr.
KML_COLORS = ["ff2a2ac9", "ffc27119", "ff3e8a2b"]
DBF_MAX_TEXT = 254
# Rombos como en el mapa: azul para estaciones fijas, morado para indicativas.
KML_STATION_COLORS = {"fija": "ffc27119", "indicativa": "ffb5369c"}
# Puntos de calor en naranja, como en el mapa.
KML_HOTSPOT_COLOR = "ff1a7cf5"


class ExportError(Exception):
    """No fue posible generar el archivo."""


def export_filename(run: Run, fmt: str) -> str:
    municipality = municipality_at(run.latitude, run.longitude)
    where = normalize_name(municipality.name).replace(" ", "_") if municipality else ""
    # Hemisferio según el signo (el sur de Colombia queda bajo el ecuador); el punto
    # se redondea a 2 decimales, como en la interfaz.
    coordinates = (
        f"{abs(run.latitude):.2f}{'N' if run.latitude >= 0 else 'S'}_"
        f"{abs(run.longitude):.2f}{'E' if run.longitude >= 0 else 'W'}"
    )
    direction = DIRECTION_SHORT.get(run.direction, run.direction)
    simulated = "_SIMULADA" if run.simulated else ""
    parts = [
        "air_tracker",
        *(part for part in (where, coordinates, direction, run.dataset) if part),
        f"{run.start_time:%Y-%m-%d}",
        f"{run.start_time:%H}h",
        f"n{run.pk}",
    ]
    return "_".join(parts) + simulated + f".{EXTENSIONS[fmt]}"


def combined_export_filename(runs: list[Run], fmt: str, generated: datetime) -> str:
    """Nombre del archivo de varias corridas: sus números si son pocas, o cuántas son."""
    ids = [run.pk for run in runs]
    label = "-".join(str(i) for i in ids) if len(ids) <= 6 else f"{len(ids)}"
    suffix = "_SIMULADA" if any(run.simulated for run in runs) else ""
    return f"air_tracker_corridas_{label}_{generated:%Y%m%d%H%M}{suffix}.{EXTENSIONS[fmt]}"


def _collection(features: list[dict], name: str) -> dict[str, Any]:
    return {"type": "FeatureCollection", "name": name, "features": features}


# --- GeoJSON --------------------------------------------------------------------


def _with_layer(features: list[dict], layer: str) -> list[dict]:
    return [
        {**feature, "properties": {"capa": layer, **feature["properties"]}} for feature in features
    ]


def write_geojson(data: ExportData, target: Path) -> None:
    collection = _collection(
        _with_layer(data.lines, "trayectoria")
        + _with_layer(data.points, "nodo")
        + _with_layer(data.stations, "estacion")
        + _with_layer(data.hotspots, "punto_calor"),
        "air_tracker",
    )
    collection["metadata"] = {
        "titulo": data.title,
        "aviso": DISCLAIMER,
        "meteorologia": meteorology_note(data),
        "fuente": data.source,
        "corridas": [run.pk for run in data.runs],
        "simulada": data.simulated,
        **({"advertencia": SIMULATED_WARNING} if data.simulated else {}),
        "estaciones": (
            "Los puntos con campo 'codigo' son estaciones SISAIRE cercanas a la trayectoria; "
            "sus mediciones horarias están en el miembro 'mediciones' (unidas por 'id_est')."
        ),
        "mediciones_estado": measurements_note(data),
        "mediciones_fuente": "SISAIRE – IDEAM (datos.gov.co y portal SISAIRE)",
        "capas": (
            "El campo 'capa' distingue cada elemento: trayectoria, nodo, estacion (SISAIRE) "
            "o punto_calor (FIRMS)."
        ),
        "puntos_calor_estado": hotspots_note(data),
        "puntos_calor_fuente": "NASA FIRMS (https://firms.modaps.eosdis.nasa.gov/)",
    }
    # Miembro adicional (RFC 7946, sección 6.1): la tabla de mediciones.
    collection["mediciones"] = data.measurements
    target.write_text(json.dumps(collection, ensure_ascii=False, indent=1), encoding="utf-8")


# --- Shapefile ------------------------------------------------------------------


def _truncate_for_dbf(features: list[dict]) -> list[dict]:
    """dBASE admite textos de hasta 254 caracteres; se recortan con '...'."""
    result = []
    for feature in features:
        properties = {
            key: (
                value[: DBF_MAX_TEXT - 3] + "..."
                if isinstance(value, str) and len(value) > DBF_MAX_TEXT
                else value
            )
            for key, value in feature["properties"].items()
        }
        result.append({**feature, "properties": properties})
    return result


def _ogr2ogr(source: Path, target: Path, layer: str, geometry_type: str) -> None:
    command = [
        "ogr2ogr",
        "-f",
        "ESRI Shapefile",
        "-lco",
        "ENCODING=UTF-8",
        # dBASE no tiene tipo fecha y hora: si GDAL interpreta las fechas, guarda
        # solo el día y se pierde la hora de cada nodo. Se conserva el texto ISO 8601.
        "-oo",
        "DATE_AS_STRING=YES",
        "-nln",
        layer,
        "-nlt",
        geometry_type,
        str(target),
        str(source),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise ExportError(f"ogr2ogr no pudo generar la capa {layer}: {detail}") from exc


def _measurements_csv(rows: list[dict[str, Any]]) -> str:
    from apps.exports.attributes import MEASUREMENT_FIELDS

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(MEASUREMENT_FIELDS), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def write_shapefile_zip(data: ExportData, target: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        layers = [
            ("trayectorias", "LINESTRING", data.lines),
            ("puntos", "POINT", data.points),
        ]
        if data.stations:
            layers.append(("estaciones", "POINT", data.stations))
        if data.hotspots:
            layers.append(("puntos_calor", "POINT", data.hotspots))
        if data.measurements:
            # Tabla sin geometría: ogr2ogr escribe solo el .dbf.
            rows = [
                {"type": "Feature", "geometry": None, "properties": row}
                for row in data.measurements
            ]
            layers.append(("mediciones", "NONE", rows))
        for name, geometry_type, features in layers:
            source = work / f"{name}.geojson"
            source.write_text(
                json.dumps(_collection(_truncate_for_dbf(features), name), ensure_ascii=False),
                encoding="utf-8",
            )
            _ogr2ogr(source, work / f"{name}.shp", name, geometry_type)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, _, _ in layers:
                for extension in ("shp", "shx", "dbf", "prj", "cpg"):
                    path = work / f"{name}.{extension}"
                    if path.exists():
                        archive.write(path, path.name)
            if data.measurements:
                archive.writestr("mediciones.csv", _measurements_csv(data.measurements))
            archive.writestr("LEAME.txt", readme_text(data))


# --- KMZ ------------------------------------------------------------------------


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    element = ET.SubElement(parent, tag, attrs)
    if text is not None:
        element.text = text
    return element


def _extended_data(placemark: ET.Element, properties: dict[str, Any]) -> None:
    extended = _sub(placemark, "ExtendedData")
    for key, value in properties.items():
        data = _sub(extended, "Data", name=key)
        _sub(data, "value", "" if value is None else str(value))


def _coordinates(coords: list) -> str:
    return " ".join(f"{lon},{lat},0" for lon, lat in coords)


def _by_run(features: list[dict[str, Any]], run_id: int) -> list[dict[str, Any]]:
    return [f for f in features if f["properties"]["corrida"] == run_id]


def _run_label(run: Run, lines: list[dict[str, Any]]) -> str:
    place = lines[0]["properties"]["lugar"] if lines else ""
    where = place or f"{run.latitude:.2f}, {run.longitude:.2f}"
    direction = DIRECTION_SHORT.get(run.direction, run.direction)
    return f"Corrida {run.pk} · {where} · {direction} · {run.start_time:%Y-%m-%d %H} UTC"


def write_kmz(data: ExportData, target: Path) -> None:
    kml = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    document = _sub(kml, "Document")
    _sub(document, "name", data.title)
    description = f"{meteorology_note(data)} {DISCLAIMER} Fuente: {data.source}."
    if data.simulated:
        description = f"{SIMULATED_WARNING} {description}"
    _sub(document, "description", description)

    # Colores por altura dentro de cada corrida, como en el mapa.
    for run in data.runs:
        heights = sorted(f["properties"]["altura_m"] for f in _by_run(data.lines, run.pk))
        for index, height in enumerate(heights):
            style = _sub(document, "Style", id=f"altura-{run.pk}-{height}")
            line_style = _sub(style, "LineStyle")
            _sub(line_style, "color", KML_COLORS[index % len(KML_COLORS)])
            _sub(line_style, "width", "3")
            icon_style = _sub(style, "IconStyle")
            _sub(icon_style, "color", KML_COLORS[index % len(KML_COLORS)])
            _sub(icon_style, "scale", "0.5")
            icon = _sub(icon_style, "Icon")
            _sub(icon, "href", "http://maps.google.com/mapfiles/kml/shapes/placemark_circle.png")
            label_style = _sub(style, "LabelStyle")
            _sub(label_style, "scale", "0")

    # Con varias corridas, cada carpeta tiene una subcarpeta por corrida.
    lines_folder = _sub(document, "Folder")
    _sub(lines_folder, "name", "Trayectorias")
    nodes_folder = _sub(document, "Folder")
    _sub(nodes_folder, "name", "Nodos")
    for run in data.runs:
        run_lines = _by_run(data.lines, run.pk)
        line_parent, node_parent = lines_folder, nodes_folder
        if data.combined:
            label = _run_label(run, run_lines)
            line_parent = _sub(lines_folder, "Folder")
            _sub(line_parent, "name", label)
            node_parent = _sub(nodes_folder, "Folder")
            # Nombre distinto al de la carpeta de líneas: QGIS muestra cada carpeta como capa.
            _sub(node_parent, "name", f"Nodos · {label}")
        for feature in run_lines:
            props = feature["properties"]
            placemark = _sub(line_parent, "Placemark")
            _sub(placemark, "name", props["nombre"])
            _sub(placemark, "styleUrl", f"#altura-{run.pk}-{props['altura_m']}")
            _extended_data(placemark, props)
            line = _sub(placemark, "LineString")
            _sub(line, "tessellate", "1")
            _sub(line, "coordinates", _coordinates(feature["geometry"]["coordinates"]))
        for feature in _by_run(data.points, run.pk):
            props = feature["properties"]
            placemark = _sub(node_parent, "Placemark")
            _sub(placemark, "name", f"{props['altura_m']} m · {props['fecha_utc']}")
            _sub(placemark, "styleUrl", f"#altura-{run.pk}-{props['altura_m']}")
            _extended_data(placemark, props)
            point = _sub(placemark, "Point")
            _sub(point, "coordinates", _coordinates([feature["geometry"]["coordinates"]]))

    if data.stations:
        _kml_stations(document, data)
    if data.hotspots:
        _kml_hotspots(document, data)

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("doc.kml", ET.tostring(kml, encoding="utf-8", xml_declaration=True))


def _measurements_table(rows: list[dict[str, Any]]) -> str:
    """Tabla HTML (hora local × contaminante) para el globo de la estación en el KMZ."""
    from html import escape

    if not rows:
        return "<p>Sin mediciones en el periodo de la corrida.</p>"
    pollutants = sorted({row["contamin"] for row in rows})
    by_hour: dict[str, dict[str, Any]] = {}
    for row in rows:
        by_hour.setdefault(row["ini_local"], {})[row["contamin"]] = row["valor"]
    unit = escape(rows[0]["unidad"])
    head = "".join(f"<th>{escape(p)}</th>" for p in pollutants)
    body = "".join(
        "<tr><td>"
        + escape(hour[:16].replace("T", " "))
        + "</td>"
        + "".join(f"<td>{values.get(p, '')}</td>" for p in pollutants)
        + "</tr>"
        for hour, values in sorted(by_hour.items())
    )
    return (
        f"<p>Mediciones horarias ({unit}), hora local de Colombia (UTC-5). "
        "Fuente: SISAIRE – IDEAM.</p>"
        f"<table border='1' cellpadding='2'><tr><th>Hora</th>{head}</tr>{body}</table>"
    )


def _kml_stations(document: ET.Element, data: ExportData) -> None:
    for kind, color in KML_STATION_COLORS.items():
        style = _sub(document, "Style", id=f"estacion-{kind}")
        icon_style = _sub(style, "IconStyle")
        _sub(icon_style, "color", color)
        _sub(icon_style, "scale", "0.8")
        icon = _sub(icon_style, "Icon")
        _sub(icon, "href", "http://maps.google.com/mapfiles/kml/shapes/square.png")
    folder = _sub(document, "Folder")
    _sub(folder, "name", "Estaciones SISAIRE")
    _sub(folder, "description", measurements_note(data))
    rows_by_station: dict[str, list[dict[str, Any]]] = {}
    for row in data.measurements:
        rows_by_station.setdefault(row["id_est"], []).append(row)
    parents: dict[int, ET.Element] = {}
    for run in data.runs:
        if data.combined:
            parents[run.pk] = _sub(folder, "Folder")
            _sub(parents[run.pk], "name", f"Corrida {run.pk}")
        else:
            parents[run.pk] = folder
    for feature in data.stations:
        props = feature["properties"]
        kind = "indicativa" if props["tipo"].lower() == "indicativa" else "fija"
        placemark = _sub(parents[props["corrida"]], "Placemark")
        _sub(placemark, "name", props["nombre"])
        _sub(placemark, "styleUrl", f"#estacion-{kind}")
        _sub(
            placemark, "description", _measurements_table(rows_by_station.get(props["id_est"], []))
        )
        _extended_data(placemark, props)
        point = _sub(placemark, "Point")
        _sub(point, "coordinates", _coordinates([feature["geometry"]["coordinates"]]))


def _kml_hotspots(document: ET.Element, data: ExportData) -> None:
    style = _sub(document, "Style", id="punto-calor")
    icon_style = _sub(style, "IconStyle")
    _sub(icon_style, "color", KML_HOTSPOT_COLOR)
    _sub(icon_style, "scale", "0.6")
    icon = _sub(icon_style, "Icon")
    _sub(icon, "href", "http://maps.google.com/mapfiles/kml/shapes/firedept.png")
    label_style = _sub(style, "LabelStyle")
    _sub(label_style, "scale", "0")
    folder = _sub(document, "Folder")
    _sub(folder, "name", "Puntos de calor (FIRMS)")
    _sub(folder, "description", hotspots_note(data))
    parents: dict[int, ET.Element] = {}
    for run in data.runs:
        if data.combined:
            parents[run.pk] = _sub(folder, "Folder")
            _sub(parents[run.pk], "name", f"Puntos de calor · corrida {run.pk}")
        else:
            parents[run.pk] = folder
    for feature in data.hotspots:
        props = feature["properties"]
        placemark = _sub(parents[props["corrida"]], "Placemark")
        _sub(placemark, "name", f"{props['fuente']} · {props['fecha_utc']}")
        _sub(placemark, "styleUrl", "#punto-calor")
        _extended_data(placemark, props)
        point = _sub(placemark, "Point")
        _sub(point, "coordinates", _coordinates([feature["geometry"]["coordinates"]]))


WRITERS = {"shp": write_shapefile_zip, "kmz": write_kmz, "geojson": write_geojson}
# Se incrementa cuando cambia el contenido de los archivos (campos, avisos), para que
# los ya generados se vuelvan a crear.
EXPORT_LAYOUT_VERSION = 5


def get_or_create_export(
    run: Run,
    fmt: str,
    *,
    stations_km: float | None = None,
    hotspots_km: float | None = None,
) -> Export:
    """Devuelve el archivo ya generado o lo genera. La corrida debe estar completada.

    stations_km y hotspots_km: radios elegidos por el usuario (None: por defecto).
    """
    if fmt not in EXPORT_FORMATS:
        raise ExportError(f"Formato no soportado: {fmt}.")
    if run.status != Run.Status.COMPLETED:
        raise ExportError("La corrida aún no tiene resultados para exportar.")

    root = Path(settings.EXPORTS_ROOT)
    info = run_measurements(run, buffer_km=stations_km)
    fires = run_hotspots(run, buffer_km=hotspots_km)
    signature = f"v{EXPORT_LAYOUT_VERSION}:{info.signature}:{fires.signature}"
    # Se reutiliza el archivo solo si el formato, los radios, las mediciones y los puntos de
    # calor no han cambiado (las firmas incluyen el radio).
    existing = Export.objects.filter(run=run, format=fmt).first()
    if (
        existing
        and existing.content_signature == signature
        and (root / existing.file_path).exists()
    ):
        return existing

    relative = Path(f"run_{run.pk}") / export_filename(run, fmt)
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    WRITERS[fmt](build_export_data(run, info, fires), target)
    export, _ = Export.objects.update_or_create(
        run=run,
        format=fmt,
        defaults={
            "file_path": relative.as_posix(),
            "size_bytes": target.stat().st_size,
            "content_signature": signature,
        },
    )
    return export


def generate_combined_export(
    runs: list[Run],
    fmt: str,
    *,
    stations_km: float | None = None,
    hotspots_km: float | None = None,
) -> bytes:
    """Genera un archivo con varias corridas completadas. No se guarda: se arma a pedido."""
    if fmt not in EXPORT_FORMATS:
        raise ExportError(f"Formato no soportado: {fmt}.")
    pending = [run.pk for run in runs if run.status != Run.Status.COMPLETED]
    if pending:
        raise ExportError(f"Corridas sin resultados: {', '.join(map(str, pending))}.")
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / f"combinado.{EXTENSIONS[fmt]}"
        data = build_combined_export_data(
            runs,
            [run_measurements(run, buffer_km=stations_km) for run in runs],
            [run_hotspots(run, buffer_km=hotspots_km) for run in runs],
        )
        WRITERS[fmt](data, target)
        return target.read_bytes()
