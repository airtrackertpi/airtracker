from django.contrib.gis.geos import MultiPolygon, Polygon

from apps.boundaries.models import AdminDivision
from apps.boundaries.text import normalize_name


def make_division(
    code: str,
    name: str,
    bbox: tuple[float, float, float, float],
    parent: AdminDivision | None = None,
    division_type: str = "MUNICIPIO",
) -> AdminDivision:
    """División rectangular (oeste, sur, este, norte) para pruebas."""
    polygon = Polygon.from_bbox(bbox)
    polygon.srid = 4326
    level = AdminDivision.Level.MUNICIPALITY if parent else AdminDivision.Level.DEPARTMENT
    search = f"{name} {parent.name}" if parent else name
    return AdminDivision.objects.create(
        dane_code=code,
        name=name,
        level=level,
        division_type=division_type if parent else "DEPARTAMENTO",
        parent=parent,
        search_name=normalize_name(search),
        geometry=MultiPolygon(polygon, srid=4326),
        centroid=polygon.centroid,
        source="PRUEBA",
    )
