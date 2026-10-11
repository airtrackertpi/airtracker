"""Carga de límites administrativos del Marco Geoestadístico Nacional (MGN) del DANE.

Capas usadas (carpeta ADMINISTRATIVO del MGN): MGN_DPTO_POLITICO y
MGN_MPIO_POLITICO. Vienen en MAGNA-SIRGAS (EPSG:4686) y se guardan en WGS 84
(EPSG:4326), como el resto del sistema.
"""

from dataclasses import dataclass
from pathlib import Path

from django.contrib.gis.gdal import CoordTransform, DataSource, SpatialReference
from django.contrib.gis.gdal.feature import Feature
from django.contrib.gis.gdal.layer import Layer
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.db import connection, transaction

from apps.boundaries.models import AdminDivision
from apps.boundaries.text import normalize_name

DEPARTMENTS_FILE = "MGN_DPTO_POLITICO.shp"
MUNICIPALITIES_FILE = "MGN_MPIO_POLITICO.shp"


class BoundaryLoadError(Exception):
    """Los archivos no existen o no tienen la estructura esperada del MGN."""


@dataclass(frozen=True)
class LoadResult:
    departments: int
    municipalities: int
    repaired: int


def _open_layer(path: Path) -> Layer:
    if not path.exists():
        raise BoundaryLoadError(f"No se encontró el archivo {path}.")
    return DataSource(str(path), encoding="utf-8")[0]


def _multipolygon(feature: Feature, transform: CoordTransform) -> MultiPolygon:
    geometry = feature.geom
    geometry.transform(transform)
    geos = geometry.geos
    if isinstance(geos, Polygon):
        geos = MultiPolygon(geos)
    geos.srid = 4326
    return geos


def _field(feature: Feature, name: str) -> str:
    try:
        return str(feature.get(name)).strip()
    except IndexError as exc:
        raise BoundaryLoadError(f"Falta el campo {name} en la capa {feature.layer_name}.") from exc


def _repair_and_set_centroids() -> int:
    """Corrige polígonos inválidos y calcula el centroide de cada división.

    Si el centroide geométrico cae fuera del polígono (formas muy irregulares),
    se usa un punto garantizado dentro de él (ST_PointOnSurface).
    """
    table = AdminDivision._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(
            f"UPDATE {table} SET geometry = "
            "ST_Multi(ST_CollectionExtract(ST_MakeValid(geometry), 3)) "
            "WHERE NOT ST_IsValid(geometry)"
        )
        repaired = cursor.rowcount
        cursor.execute(
            f"UPDATE {table} SET centroid = CASE "
            "WHEN ST_Contains(geometry, ST_Centroid(geometry)) THEN ST_Centroid(geometry) "
            "ELSE ST_PointOnSurface(geometry) END"
        )
    return repaired


def load_boundaries(directory: Path, source: str) -> LoadResult:
    """Crea o actualiza departamentos y municipios. Se puede ejecutar varias veces."""
    departments_layer = _open_layer(directory / DEPARTMENTS_FILE)
    municipalities_layer = _open_layer(directory / MUNICIPALITIES_FILE)
    wgs84 = SpatialReference(4326)

    with transaction.atomic():
        departments: dict[str, AdminDivision] = {}
        transform = CoordTransform(departments_layer.srs, wgs84)
        for feature in departments_layer:
            code = _field(feature, "DPTO_CCDGO")
            name = _field(feature, "DPTO_CNMBR")
            departments[code], _ = AdminDivision.objects.update_or_create(
                dane_code=code,
                defaults={
                    "name": name,
                    "level": AdminDivision.Level.DEPARTMENT,
                    "division_type": "DEPARTAMENTO",
                    "parent": None,
                    "search_name": normalize_name(name),
                    "geometry": _multipolygon(feature, transform),
                    "source": source,
                },
            )

        municipalities = 0
        transform = CoordTransform(municipalities_layer.srs, wgs84)
        for feature in municipalities_layer:
            code = _field(feature, "MPIO_CDPMP")
            name = _field(feature, "MPIO_CNMBR")
            parent = departments.get(_field(feature, "DPTO_CCDGO"))
            if parent is None:
                raise BoundaryLoadError(f"El municipio {code} no tiene departamento en la capa.")
            AdminDivision.objects.update_or_create(
                dane_code=code,
                defaults={
                    "name": name,
                    "level": AdminDivision.Level.MUNICIPALITY,
                    "division_type": _field(feature, "MPIO_TIPO"),
                    "parent": parent,
                    "search_name": normalize_name(f"{name} {parent.name}"),
                    "geometry": _multipolygon(feature, transform),
                    "source": source,
                },
            )
            municipalities += 1

        repaired = _repair_and_set_centroids()
    return LoadResult(len(departments), municipalities, repaired)
