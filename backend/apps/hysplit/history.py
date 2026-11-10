"""Histórico de corridas: filtros, paginación y municipio de origen de cada corrida."""

from datetime import UTC, date, datetime, time, timedelta

from django.db.models import Exists, OuterRef, QuerySet, Subquery
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination

from apps.boundaries.models import AdminDivision
from apps.boundaries.text import normalize_name
from apps.hysplit.models import Run


class RunHistoryPagination(PageNumberPagination):
    """Páginas de 20 corridas; "cargar más" pide páginas más grandes (page_size)."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 500


def _municipalities_at_origin() -> QuerySet[AdminDivision]:
    # Un origen sobre un límite toca dos municipios: se toma el de código menor.
    return AdminDivision.objects.filter(
        level=AdminDivision.Level.MUNICIPALITY, geometry__intersects=OuterRef("location")
    ).order_by("dane_code")


def with_origin_place(runs: QuerySet[Run]) -> QuerySet[Run]:
    """Agrega el municipio (DANE) que contiene el origen y su departamento."""
    at_origin = _municipalities_at_origin()
    return runs.annotate(
        origin_municipality=Subquery(at_origin.values("name")[:1]),
        origin_department=Subquery(at_origin.values("parent__name")[:1]),
    )


def _date(value: str, name: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError({name: "Use el formato AAAA-MM-DD."}) from exc


def filter_runs(runs: QuerySet[Run], params: dict[str, str]) -> QuerySet[Run]:
    """Filtros del histórico.

    - start_from / start_to: fecha de inicio de la corrida (UTC), ambas incluidas.
    - direction: forward o backward.
    - place: texto del municipio de origen o de su departamento (sin tildes ni
      mayúsculas). Se compara con el municipio que contiene el origen.
    """
    start_from = params.get("start_from", "").strip()
    start_to = params.get("start_to", "").strip()
    if start_from:
        first = _date(start_from, "start_from")
        runs = runs.filter(start_time__gte=datetime.combine(first, time.min, tzinfo=UTC))
    if start_to:
        last = _date(start_to, "start_to")
        end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=UTC)
        runs = runs.filter(start_time__lt=end)

    direction = params.get("direction", "").strip()
    if direction:
        if direction not in Run.Direction.values:
            raise ValidationError({"direction": "Use forward o backward."})
        runs = runs.filter(direction=direction)

    place = normalize_name(params.get("place", ""))
    if place:
        matching = _municipalities_at_origin()
        for token in place.split():
            matching = matching.filter(search_name__contains=token)
        runs = runs.filter(Exists(matching))
    return runs
