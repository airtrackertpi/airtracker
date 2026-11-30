import io
import json
import zipfile
from datetime import UTC, datetime
from xml.etree import ElementTree as ET

import pytest
from django.contrib.gis.gdal import DataSource

from apps.boundaries.tests.helpers import make_division
from apps.exports.attributes import (
    FORECAST_WARNING,
    HOTSPOT_FIELDS,
    LINE_FIELDS,
    MIXED_METEOROLOGY_NOTE,
    POINT_FIELDS,
)
from apps.exports.models import Export
from apps.exports.services import EXPORT_LAYOUT_VERSION, _truncate_for_dbf
from apps.hysplit.models import Run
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


def test_suggested_name_follows_the_agreed_format(client, completed_run):
    department = make_division("25", "CUNDINAMARCA", (-78, -4, -66, 6))
    make_division("25001", "Bogotá", (-74.3, 4.4, -73.8, 4.9), parent=department)
    Run.objects.filter(pk=completed_run.pk).update(simulated=False)

    response, _ = download(client, completed_run, "geojson")

    expected = (
        "air_tracker_bogota_4.61N_74.08W_retrotrayectoria_GDAS1_"
        f"2025-02-10_18h_n{completed_run.pk}.geojson"
    )
    assert expected in response["Content-Disposition"]


def test_suggested_name_uses_only_coordinates_without_a_known_municipality(
    client, mock_mode, enqueued, settings, tmp_path
):
    settings.EXPORTS_ROOT = str(tmp_path / "exports")
    department = make_division("25", "CUNDINAMARCA", (-78, -4, -66, 6))
    make_division("25001", "Bogotá", (-74.3, 4.4, -73.8, 4.9), parent=department)
    # Origen en el mar del Caribe, fuera de todo municipio del DANE.
    run = request_run(make_params(latitude=12.5, longitude=-80.5)).run
    run_to_completion(run.pk)
    run.refresh_from_db()

    response, _ = download(client, run, "geojson")

    expected = (
        f"air_tracker_12.50N_80.50W_retrotrayectoria_GDAS1_2025-02-10_18h"
        f"_n{run.pk}_SIMULADA.geojson"
    )
    assert expected in response["Content-Disposition"]


def test_suggested_name_uses_the_hemisphere_of_the_origin(
    client, mock_mode, enqueued, settings, tmp_path
):
    settings.EXPORTS_ROOT = str(tmp_path / "exports")
    # Origen al sur del ecuador: Leticia (Amazonas).
    run = request_run(make_params(latitude=-4.19, longitude=-70.0)).run
    run_to_completion(run.pk)
    run.refresh_from_db()

    response, _ = download(client, run, "geojson")

    expected = (
        f"air_tracker_4.19S_70.00W_retrotrayectoria_GDAS1_2025-02-10_18h"
        f"_n{run.pk}_SIMULADA.geojson"
    )
    assert expected in response["Content-Disposition"]


def test_suggested_name_uses_the_spanish_direction(
    client, mock_mode, enqueued, settings, tmp_path
):
    settings.EXPORTS_ROOT = str(tmp_path / "exports")
    run = request_run(make_params(direction="forward")).run
    run_to_completion(run.pk)
    run.refresh_from_db()

    response, _ = download(client, run, "geojson")

    expected = (
        f"air_tracker_4.61N_74.08W_trayectoria_GDAS1_2025-02-10_18h"
        f"_n{run.pk}_SIMULADA.geojson"
    )
    assert expected in response["Content-Disposition"]


def test_suggested_name_normalizes_the_municipality(client, completed_run):
    department = make_division("91", "AMAZONAS", (-78, -5, -66, 7))
    make_division("91001", "Puerto Nariño", (-74.3, 4.4, -73.8, 4.9), parent=department)
    Run.objects.filter(pk=completed_run.pk).update(simulated=False)

    response, _ = download(client, completed_run, "geojson")

    expected = (
        "air_tracker_puerto_narino_4.61N_74.08W_retrotrayectoria_GDAS1_"
        f"2025-02-10_18h_n{completed_run.pk}.geojson"
    )
    assert expected in response["Content-Disposition"]


def test_suggested_name_marks_simulated_runs(client, completed_run):
    response, _ = download(client, completed_run, "geojson")
    assert response["Content-Disposition"].endswith('_SIMULADA.geojson"')

    # Una corrida real (no simulada) no lleva la marca.
    Run.objects.filter(pk=completed_run.pk).update(simulated=False)
    response, _ = download(client, completed_run, "geojson")
    assert "SIMULADA" not in response["Content-Disposition"]


def test_shapefile_zip_has_both_layers_in_wgs84_with_all_fields(client, completed_run, tmp_path):
    response, content = download(client, completed_run, "shp")

    disposition = response["Content-Disposition"]
    assert (
        f"air_tracker_4.61N_74.08W_retrotrayectoria_GDAS1_2025-02-10_18h"
        f"_n{completed_run.pk}_SIMULADA.zip" in disposition
    )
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
    assert export.content_signature.startswith(f"v{EXPORT_LAYOUT_VERSION}:")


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


def test_lines_and_points_carry_a_readable_name_and_a_join_id(client, completed_run):
    _, content = download(client, completed_run, "geojson")

    features = json.loads(content)["features"]
    lines = [f["properties"] for f in features if f["geometry"]["type"] == "LineString"]
    points = [f["properties"] for f in features if f["geometry"]["type"] == "Point"]
    pk = completed_run.pk
    assert {line["id_tray"] for line in lines} == {f"{pk}-500", f"{pk}-1500"}
    first = next(line for line in lines if line["altura_m"] == 500)
    # Sin límites del DANE cargados, el nombre usa las coordenadas del origen.
    assert first["nombre"] == (
        f"4.61, -74.08 · retrotrayectoria · 500 m · 2025-02-10 18 UTC · corrida {pk}"
    )
    node = next(p for p in points if p["id_tray"] == f"{pk}-500")
    assert node["nombre"] == first["nombre"]
    assert (node["direccion"], node["duracion_h"], node["meteo"]) == ("backward", 24, "archivo")
    assert node["inicio_utc"] == "2025-02-10T18:00:00Z"
    assert node["municipio"] == "" and node["depto"] == ""


@pytest.fixture
def two_runs(mock_mode, enqueued, settings, tmp_path):
    settings.EXPORTS_ROOT = str(tmp_path / "exports")
    runs = []
    for params in (
        make_params(),
        make_params(
            dataset="GFS", direction="forward", start_time=datetime(2025, 3, 2, 12, tzinfo=UTC)
        ),
    ):
        run = request_run(params).run
        run_to_completion(run.pk)
        run.refresh_from_db()
        runs.append(run)
    return runs


def combined(client, runs, fmt):
    ids = ",".join(str(run.pk) for run in runs)
    return client.get(f"/api/runs/export/{fmt}/?ids={ids}")


def test_combined_geojson_joins_runs_and_marks_mixed_meteorology(client, two_runs):
    response = combined(client, two_runs, "geojson")

    assert response.status_code == 200
    first, second = (run.pk for run in two_runs)
    assert f"air_tracker_corridas_{first}-{second}_" in response["Content-Disposition"]
    collection = json.loads(response.content)
    features = collection["features"]
    lines = [f["properties"] for f in features if f["geometry"]["type"] == "LineString"]
    assert len(lines) == 4
    assert len({line["id_tray"] for line in lines}) == 4
    assert {line["meteo"] for line in lines} == {"archivo", "pronostico"}
    assert collection["metadata"]["corridas"] == [first, second]
    assert collection["metadata"]["meteorologia"] == MIXED_METEOROLOGY_NOTE


def test_combined_shapefile_and_kmz(client, two_runs, tmp_path):
    shp = combined(client, two_runs, "shp")
    with zipfile.ZipFile(io.BytesIO(shp.content)) as archive:
        archive.extractall(tmp_path)
        readme = archive.read("LEAME.txt").decode("utf-8")
    lines = DataSource(str(tmp_path / "trayectorias.shp"), encoding="utf-8")[0]
    points = DataSource(str(tmp_path / "puntos.shp"), encoding="utf-8")[0]
    assert len(lines) == 4
    assert len({feature.get("id_tray") for feature in points}) == 4
    assert "Exportación combinada de 2 corridas" in readme

    kmz = combined(client, two_runs, "kmz")
    with zipfile.ZipFile(io.BytesIO(kmz.content)) as archive:
        root = ET.fromstring(archive.read("doc.kml"))
    top = root.findall("k:Document/k:Folder", KML_NS)
    assert [f.find("k:name", KML_NS).text for f in top] == ["Trayectorias", "Nodos"]
    run_folders = top[0].findall("k:Folder", KML_NS)
    assert [f.find("k:name", KML_NS).text.split(" · ")[0] for f in run_folders] == [
        f"Corrida {run.pk}" for run in two_runs
    ]
    assert all(len(f.findall("k:Placemark", KML_NS)) == 2 for f in run_folders)


def test_combined_export_validates_the_request(client, two_runs, mock_mode, enqueued, settings):
    first = two_runs[0].pk
    pending = request_run(make_params(heights_m=[700])).run

    assert client.get(f"/api/runs/export/shp/?ids={first}").status_code == 400
    assert client.get("/api/runs/export/shp/?ids=1,x").status_code == 400
    assert client.get(f"/api/runs/export/shp/?ids={first},999999").status_code == 404
    assert client.get(f"/api/runs/export/shp/?ids={first},{pending.pk}").status_code == 409
    assert client.get(f"/api/runs/export/tif/?ids={first},{two_runs[1].pk}").status_code == 404
    settings.EXPORT_MAX_RUNS = 1
    assert combined(client, two_runs, "shp").status_code == 400


def test_every_format_includes_the_nearby_firms_hotspots(
    client, completed_run, settings, tmp_path, monkeypatch
):
    from apps.firms import runs as firms_runs
    from apps.firms.tests.test_runs import StubFirmsClient, record

    settings.FIRMS_MAP_KEY = "KEY"
    settings.FIRMS_DEFAULT_SOURCES = ["VIIRS_SNPP_NRT"]
    origin = completed_run.trajectories.first().points.order_by("sequence").first()
    near = record(
        "VIIRS_SNPP_NRT",
        origin.location.y + 0.02,
        origin.location.x,
        datetime(2025, 2, 10, 6, 30, tzinfo=UTC),
    )
    monkeypatch.setattr(firms_runs, "get_firms_client", lambda: StubFirmsClient([near]))

    _, content = download(client, completed_run, "shp")
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        archive.extractall(tmp_path)
        readme = archive.read("LEAME.txt").decode("utf-8")
    hotspots = DataSource(str(tmp_path / "puntos_calor.shp"), encoding="utf-8")[0]
    assert len(hotspots) == 1
    assert set(HOTSPOT_FIELDS) <= set(hotspots.fields)
    assert hotspots[0].get("fuente") == "VIIRS_SNPP_NRT"
    assert hotspots[0].get("fecha_utc") == "2025-02-10T06:30:00Z"
    assert hotspots[0].get("fecha_loc") == "2025-02-10T01:30:00-05:00"
    assert 0 < hotspots[0].get("dist_km") < 25
    assert "Capa puntos_calor" in readme and "1 puntos de calor a menos de 25 km" in readme
    assert "no implica que el fuego haya" in readme

    _, kmz = download(client, completed_run, "kmz")
    with zipfile.ZipFile(io.BytesIO(kmz)) as archive:
        root = ET.fromstring(archive.read("doc.kml"))
    names = [f.find("k:name", KML_NS).text for f in root.findall("k:Document/k:Folder", KML_NS)]
    assert names[-1] == "Puntos de calor (FIRMS)"

    _, geo = download(client, completed_run, "geojson")
    collection = json.loads(geo)
    layers = [feature["properties"]["capa"] for feature in collection["features"]]
    assert layers.count("punto_calor") == 1 and layers.count("trayectoria") == 2
    assert "1 puntos de calor" in collection["metadata"]["puntos_calor_estado"]

    # Con un radio menor que la distancia del punto (unos 2,2 km), el archivo cambia.
    response = client.get(
        f"/api/runs/{completed_run.pk}/export/geojson/", {"hotspots_km": 1, "stations_km": 5}
    )
    collection = json.loads(b"".join(response.streaming_content))
    layers = [feature["properties"]["capa"] for feature in collection["features"]]
    assert "punto_calor" not in layers
    assert "0 puntos de calor a menos de 1 km" in collection["metadata"]["puntos_calor_estado"]


def test_export_rejects_radius_out_of_range(client, completed_run, settings):
    settings.RUN_BUFFER_MAX_KM = 100

    response = client.get(f"/api/runs/{completed_run.pk}/export/shp/", {"hotspots_km": 500})

    assert response.status_code == 400
    assert "hotspots_km" in response.json()


def test_export_states_when_firms_is_not_available(client, completed_run):
    _, content = download(client, completed_run, "geojson")

    metadata = json.loads(content)["metadata"]
    assert "PUNTOS DE CALOR INCOMPLETOS" in metadata["puntos_calor_estado"]
    assert "FIRMS_MAP_KEY" in metadata["puntos_calor_estado"]
