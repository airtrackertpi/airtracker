"""Carga del MGN con shapefiles pequeños generados con ogr2ogr (incluido en la imagen)."""

import json
import shutil
import subprocess

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.boundaries.models import AdminDivision

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.skipif(shutil.which("ogr2ogr") is None, reason="requiere ogr2ogr (GDAL)"),
]

MAGNA_SIRGAS = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4686"}}


def square(west, south, east, north):
    return [[[west, south], [east, south], [east, north], [west, north], [west, south]]]


# Forma de "U": su centroide geométrico cae en el hueco, fuera del polígono.
U_SHAPE = [
    [
        [-73.0, 4.0],
        [-72.0, 4.0],
        [-72.0, 5.0],
        [-72.2, 5.0],
        [-72.2, 4.2],
        [-72.8, 4.2],
        [-72.8, 5.0],
        [-73.0, 5.0],
        [-73.0, 4.0],
    ]
]


def write_layer(directory, filename, features):
    collection = {
        "type": "FeatureCollection",
        "crs": MAGNA_SIRGAS,
        "features": [
            {
                "type": "Feature",
                "properties": props,
                "geometry": {"type": "Polygon", "coordinates": coords},
            }
            for props, coords in features
        ],
    }
    source = directory / f"{filename}.geojson"
    source.write_text(json.dumps(collection), encoding="utf-8")
    subprocess.run(
        [
            "ogr2ogr",
            "-f",
            "ESRI Shapefile",
            "-lco",
            "ENCODING=UTF-8",
            str(directory / f"{filename}.shp"),
            str(source),
        ],
        check=True,
    )


@pytest.fixture
def mgn_dir(tmp_path):
    write_layer(
        tmp_path,
        "MGN_DPTO_POLITICO",
        [
            ({"DPTO_CCDGO": "50", "DPTO_CNMBR": "META"}, square(-74.0, 3.0, -71.5, 5.5)),
            ({"DPTO_CCDGO": "05", "DPTO_CNMBR": "ANTIOQUIA"}, square(-77.0, 5.5, -74.0, 8.0)),
        ],
    )
    write_layer(
        tmp_path,
        "MGN_MPIO_POLITICO",
        [
            (
                {
                    "DPTO_CCDGO": "50",
                    "MPIO_CDPMP": "50001",
                    "MPIO_CNMBR": "VILLAVICENCIO",
                    "MPIO_TIPO": "MUNICIPIO",
                },
                square(-73.8, 3.9, -73.4, 4.3),
            ),
            (
                {
                    "DPTO_CCDGO": "50",
                    "MPIO_CDPMP": "50999",
                    "MPIO_CNMBR": "EN FORMA DE U",
                    "MPIO_TIPO": "ÁREA NO MUNICIPALIZADA",
                },
                U_SHAPE,
            ),
            (
                {
                    "DPTO_CCDGO": "05",
                    "MPIO_CDPMP": "05001",
                    "MPIO_CNMBR": "MEDELLÍN",
                    "MPIO_TIPO": "MUNICIPIO",
                },
                square(-75.7, 6.1, -75.4, 6.4),
            ),
        ],
    )
    return tmp_path


def test_loads_departments_and_municipalities_in_wgs84(mgn_dir):
    call_command("load_dane_boundaries", "--path", str(mgn_dir))

    assert AdminDivision.objects.filter(level="department").count() == 2
    assert AdminDivision.objects.filter(level="municipality").count() == 3
    medellin = AdminDivision.objects.get(dane_code="05001")
    assert medellin.name == "MEDELLÍN"
    assert medellin.parent.name == "ANTIOQUIA"
    assert medellin.search_name == "medellin antioquia"
    assert medellin.geometry.srid == 4326
    assert medellin.geometry.geom_type == "MultiPolygon"
    # MAGNA-SIRGAS y WGS 84 coinciden a menos de un metro.
    assert medellin.centroid.x == pytest.approx(-75.55, abs=1e-4)
    assert medellin.centroid.y == pytest.approx(6.25, abs=1e-4)
    assert medellin.source == "MGN2021"


def test_centroid_outside_polygon_is_replaced_by_interior_point(mgn_dir):
    call_command("load_dane_boundaries", "--path", str(mgn_dir))

    u_shape = AdminDivision.objects.get(dane_code="50999")
    assert u_shape.division_type == "ÁREA NO MUNICIPALIZADA"
    assert u_shape.geometry.contains(u_shape.centroid)


def test_reloading_updates_without_duplicates(mgn_dir):
    call_command("load_dane_boundaries", "--path", str(mgn_dir))
    call_command("load_dane_boundaries", "--path", str(mgn_dir))

    assert AdminDivision.objects.count() == 5


def test_if_empty_skips_when_boundaries_are_already_loaded(mgn_dir, tmp_path):
    call_command("load_dane_boundaries", "--path", str(mgn_dir))
    # Con datos ya cargados ni siquiera busca los archivos (la carpeta está vacía).
    call_command("load_dane_boundaries", "--path", str(tmp_path), "--if-empty")

    assert AdminDivision.objects.count() == 5


def test_if_empty_loads_when_the_table_is_empty(mgn_dir):
    call_command("load_dane_boundaries", "--path", str(mgn_dir), "--if-empty")

    assert AdminDivision.objects.count() == 5


def test_missing_files_report_a_clear_error(tmp_path):
    with pytest.raises(CommandError, match="MGN_DPTO_POLITICO.shp"):
        call_command("load_dane_boundaries", "--path", str(tmp_path))
