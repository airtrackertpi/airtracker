import io
import json
import zipfile
from datetime import UTC, datetime
from xml.etree import ElementTree as ET

import pytest
from django.contrib.gis.gdal import DataSource

from apps.exports.attributes import FORECAST_WARNING, LINE_FIELDS, POINT_FIELDS
from apps.exports.models import Export
from apps.exports.services import _truncate_for_dbf
from apps.hysplit.services import request_run
from apps.hysplit.tests.helpers import make_params, run_to_completion

pytestmark = pytest.mark.django_db

KML_NS = {"k": "http://www.opengis.net/kml/2.2"}


@pytest.fixture
def completed_run(mock_mode, enqueued, settings, tmp_path):
    settings.EXPORTS_ROOT = str(tmp_path / "exports")
    run = request_run(make_params()).run  # 2 alturas, 24 h: 2 líneas y 50 nodos
    run_to_completion(run.pk)
    run.refresh_from_db()
    return run


def download(client, run, fmt):
    response = client.get(f"/api/runs/{run.pk}/export/{fmt}/")
    assert response.status_code == 200, response.content
    return response, b"".join(response.streaming_content)


def test_shapefile_zip_has_both_layers_in_wgs84_with_all_fields(client, completed_run, tmp_path):
    response, content = download(client, completed_run, "shp")

    disposition = response["Content-Disposition"]
    assert f"air_tracker_corrida_{completed_run.pk}_GDAS1_2025021018_SIMULADA.zip" in disposition
    folder = tmp_path / "shp"
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = set(archive.namelist())
        archive.extractall(folder)
    assert {"trayectorias.shp", "trayectorias.prj", "puntos.shp", "LEAME.txt"} <= names

    lines = DataSource(str(folder / "trayectorias.shp"), encoding="utf-8")[0]
    assert lines.geom_type.name == "LineString"
    assert len(lines) == 2
    assert set(LINE_FIELDS) <= set(lines.fields)
    assert lines.srs.srid == 4326 or "WGS" in lines.srs.name
    assert {feature.get("simulada") for feature in lines} == {"SI"}
    assert {feature.get("meteo") for feature in lines} == {"archivo"}

    points = DataSource(str(folder / "puntos.shp"), encoding="utf-8")[0]
    assert points.geom_type.name == "Point"
    assert len(points) == 50
    assert set(POINT_FIELDS) <= set(points.fields)
    # La fecha y hora de cada nodo se conservan completas (dBASE no tiene tipo fecha y hora).
    second = points[1]
    assert second.get("fecha_utc") == "2025-02-10T17:00:00Z"
    assert lines[0].get("inicio_utc") == "2025-02-10T18:00:00Z"

    readme = (folder / "LEAME.txt").read_text(encoding="utf-8")
    assert "CORRIDA SIMULADA" in readme
    assert "Meteorología de archivo" in readme
    assert "EPSG:4326" in readme


def test_kmz_has_colored_lines_nodes_and_attributes(client, completed_run, tmp_path):
    _, content = download(client, completed_run, "kmz")

    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        kml_bytes = archive.read("doc.kml")
    root = ET.fromstring(kml_bytes)
    folders = root.findall(".//k:Folder", KML_NS)
    assert [f.find("k:name", KML_NS).text for f in folders] == ["Trayectorias", "Nodos"]
    assert len(folders[0].findall("k:Placemark/k:LineString", KML_NS)) == 2
    assert len(folders[1].findall("k:Placemark/k:Point", KML_NS)) == 50
    # Mismos colores que el mapa: rojo para la primera altura, azul para la segunda.
    colors = [c.text for c in root.findall(".//k:Style/k:LineStyle/k:color", KML_NS)]
    assert colors == ["ff2a2ac9", "ffc27119"]
    data_names = {d.get("name") for d in folders[0].findall(".//k:Data", KML_NS)}
    assert {"dist_km", "municipios", "simulada"} <= data_names
    assert "SIMULADA" in root.find("k:Document/k:description", KML_NS).text

    # GDAL también puede leerlo (compatibilidad con QGIS).
    kml_path = tmp_path / "doc.kml"
    kml_path.write_bytes(kml_bytes)
    assert len(DataSource(str(kml_path))) == 2


def test_geojson_contains_lines_and_nodes_with_metadata(client, completed_run):
    _, content = download(client, completed_run, "geojson")

    collection = json.loads(content)
    kinds = [feature["geometry"]["type"] for feature in collection["features"]]
    assert kinds.count("LineString") == 2
    assert kinds.count("Point") == 50
    assert collection["metadata"]["simulada"] is True
    assert "advertencia" in collection["metadata"]


def test_forecast_runs_are_labeled_as_forecast_in_every_format(
    client, mock_mode, enqueued, settings, tmp_path
):
    settings.EXPORTS_ROOT = str(tmp_path / "exports")
    params = make_params(
        dataset="GFS", direction="forward", start_time=datetime(2025, 3, 2, 12, tzinfo=UTC)
    )
    run = request_run(params).run
    run_to_completion(run.pk)
    run.refresh_from_db()

    _, geojson_content = download(client, run, "geojson")
    collection = json.loads(geojson_content)
    assert collection["metadata"]["meteorologia"] == FORECAST_WARNING
    lines = [f for f in collection["features"] if f["geometry"]["type"] == "LineString"]
    assert {f["properties"]["meteo"] for f in lines} == {"pronostico"}

    _, kmz_content = download(client, run, "kmz")
    with zipfile.ZipFile(io.BytesIO(kmz_content)) as archive:
        kml = ET.fromstring(archive.read("doc.kml"))
    description = kml.find("k:Document/k:description", KML_NS).text
    assert FORECAST_WARNING in description

    _, shp_content = download(client, run, "shp")
    with zipfile.ZipFile(io.BytesIO(shp_content)) as archive:
        assert FORECAST_WARNING in archive.read("LEAME.txt").decode("utf-8")


def test_files_are_regenerated_when_the_layout_version_changes(client, completed_run):
    download(client, completed_run, "geojson")
    Export.objects.filter(run=completed_run).update(content_signature="v1:viejo")

    _, content = download(client, completed_run, "geojson")

    assert "meteorologia" in json.loads(content)["metadata"]
    export = Export.objects.get(run=completed_run, format="geojson")
    assert export.content_signature.startswith("v2:")


def test_generated_file_is_reused(client, completed_run):
    download(client, completed_run, "geojson")
    download(client, completed_run, "geojson")

    assert Export.objects.filter(run=completed_run, format="geojson").count() == 1


def test_pending_run_cannot_be_exported(client, mock_mode, enqueued):
    run = request_run(make_params()).run

    assert client.get(f"/api/runs/{run.pk}/export/shp/").status_code == 409


def test_unknown_format_returns_404(client, completed_run):
    assert client.get(f"/api/runs/{completed_run.pk}/export/tif/").status_code == 404


def test_long_texts_are_truncated_for_dbf():
    feature = {"properties": {"municipios": "x" * 300, "corrida": 1}}

    (truncated,) = _truncate_for_dbf([feature])

    assert len(truncated["properties"]["municipios"]) == 254
    assert truncated["properties"]["municipios"].endswith("...")
    assert truncated["properties"]["corrida"] == 1
