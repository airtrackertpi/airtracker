from typing import Any

from django.contrib.gis.geos import Point
from django.db.models import Case, IntegerField, QuerySet, Value, When

from apps.boundaries.models import AdminDivision
from apps.boundaries.text import normalize_name

MIN_QUERY_LENGTH = 2
MAX_RESULTS = 15


def municipalities() -> QuerySet[AdminDivision]:
    return AdminDivision.objects.filter(level=AdminDivision.Level.MUNICIPALITY).select_related(
        "parent"
    )


def search_municipalities(query: str, limit: int = MAX_RESULTS) -> list[AdminDivision]:
    """Municipios cuyo nombre (o departamento) contiene todas las palabras buscadas.

    No distingue tildes ni mayúsculas: "bogota" encuentra "BOGOTÁ, D.C." y
    "rionegro antioquia" distingue el Rionegro de Antioquia del de Santander.
    Primero aparecen los que empiezan por el texto buscado.
    """
    normalized = normalize_name(query)
    tokens = normalized.split()
    if len(normalized) < MIN_QUERY_LENGTH:
        return []
    results = municipalities()
    for token in tokens:
        results = results.filter(search_name__contains=token)
    results = results.annotate(
        rank=Case(
            When(search_name__startswith=normalized, then=Value(0)),
            When(search_name__startswith=tokens[0], then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
    ).order_by("rank", "name")
    return list(results[:limit])


def municipality_at(latitude: float, longitude: float) -> AdminDivision | None:
    """Municipio que contiene el punto, o None si está fuera de Colombia."""
    point = Point(longitude, latitude, srid=4326)
    return municipalities().filter(geometry__intersects=point).first()


def division_payload(division: AdminDivision) -> dict[str, Any]:
    centroid = division.centroid
    return {
        "dane_code": division.dane_code,
        "name": division.name,
        "department": division.parent.name if division.parent else None,
        "type": division.division_type,
        "latitude": round(centroid.y, 6) if centroid else None,
        "longitude": round(centroid.x, 6) if centroid else None,
    }


def boundaries_loaded() -> bool:
    return municipalities().exists()
