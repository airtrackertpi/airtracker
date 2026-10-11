"""Generación de archivos SIG de una corrida: Shapefile (zip), KMZ y GeoJSON."""

import json
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from django.conf import settings

from apps.exports.attributes import (
    DISCLAIMER,
    SIMULATED_WARNING,
    ExportData,
    build_export_data,
    readme_text,
)
from apps.exports.models import Export
from apps.hysplit.models import Run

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


class ExportError(Exception):
    """No fue posible generar el archivo."""


def export_filename(run: Run, fmt: str) -> str:
    suffix = "_SIMULADA" if run.simulated else ""
    return (
        f"air_tracker_corrida_{run.pk}_{run.dataset}_{run.start_time:%Y%m%d%H}"
        f"{suffix}.{EXTENSIONS[fmt]}"
    )


def _collection(features: list[dict], name: str) -> dict[str, Any]:
    return {"type": "FeatureCollection", "name": name, "features": features}


# --- GeoJSON --------------------------------------------------------------------


def write_geojson(data: ExportData, target: Path) -> None:
    collection = _collection(data.lines + data.points, "air_tracker")
    collection["metadata"] = {
        "titulo": data.title,
        "aviso": DISCLAIMER,
        "fuente": data.source,
        "simulada": data.run.simulated,
        **({"advertencia": SIMULATED_WARNING} if data.run.simulated else {}),
    }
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


def write_shapefile_zip(data: ExportData, target: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        layers = [
            ("trayectorias", "LINESTRING", data.lines),
            ("puntos", "POINT", data.points),
        ]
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


def write_kmz(data: ExportData, target: Path) -> None:
    kml = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    document = _sub(kml, "Document")
    _sub(document, "name", data.title)
    description = f"{DISCLAIMER} Fuente: {data.source}."
    if data.run.simulated:
        description = f"{SIMULATED_WARNING} {description}"
    _sub(document, "description", description)

    heights = sorted(feature["properties"]["altura_m"] for feature in data.lines)
    for index, height in enumerate(heights):
        style = _sub(document, "Style", id=f"altura-{height}")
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

    folder = _sub(document, "Folder")
    _sub(folder, "name", "Trayectorias")
    for feature in data.lines:
        props = feature["properties"]
        placemark = _sub(folder, "Placemark")
        _sub(placemark, "name", f"Trayectoria a {props['altura_m']} m")
        _sub(placemark, "styleUrl", f"#altura-{props['altura_m']}")
        _extended_data(placemark, props)
        line = _sub(placemark, "LineString")
        _sub(line, "tessellate", "1")
        _sub(line, "coordinates", _coordinates(feature["geometry"]["coordinates"]))

    folder = _sub(document, "Folder")
    _sub(folder, "name", "Nodos")
    for feature in data.points:
        props = feature["properties"]
        placemark = _sub(folder, "Placemark")
        _sub(placemark, "name", f"{props['altura_m']} m · {props['fecha_utc']}")
        _sub(placemark, "styleUrl", f"#altura-{props['altura_m']}")
        _extended_data(placemark, props)
        point = _sub(placemark, "Point")
        _sub(point, "coordinates", _coordinates([feature["geometry"]["coordinates"]]))

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("doc.kml", ET.tostring(kml, encoding="utf-8", xml_declaration=True))


WRITERS = {"shp": write_shapefile_zip, "kmz": write_kmz, "geojson": write_geojson}


def get_or_create_export(run: Run, fmt: str) -> Export:
    """Devuelve el archivo ya generado o lo genera. La corrida debe estar completada."""
    if fmt not in EXPORT_FORMATS:
        raise ExportError(f"Formato no soportado: {fmt}.")
    if run.status != Run.Status.COMPLETED:
        raise ExportError("La corrida aún no tiene resultados para exportar.")

    root = Path(settings.EXPORTS_ROOT)
    existing = Export.objects.filter(run=run, format=fmt).first()
    if existing and (root / existing.file_path).exists():
        return existing

    relative = Path(f"run_{run.pk}") / export_filename(run, fmt)
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    WRITERS[fmt](build_export_data(run), target)
    export, _ = Export.objects.update_or_create(
        run=run,
        format=fmt,
        defaults={"file_path": relative.as_posix(), "size_bytes": target.stat().st_size},
    )
    return export
