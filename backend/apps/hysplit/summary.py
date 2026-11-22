"""Atributos de salida de una corrida: distancia, altitudes y divisiones atravesadas.

Solo describen la geometría de las trayectorias; no hacen análisis ni
atribución causal (ver CLAUDE.md, "Lo que la app NO hace").
"""

from datetime import datetime, timedelta
from typing import Any

from django.contrib.gis.db.models.functions import Length
from django.db import connection
from django.utils import timezone

from apps.boundaries.models import AdminDivision
from apps.boundaries.services import boundaries_loaded, division_payload, municipality_at
from apps.core import geojson
from apps.hysplit.meteorology import met_files_payload, run_met_files
from apps.hysplit.models import Run, Trajectory, TrajectoryPoint

# Divisiones que cruza la línea, ordenadas por la posición (0 a 1 a lo largo de
# la trayectoria, desde el origen) del punto de cruce más cercano al origen.
CROSSED_DIVISIONS_SQL = f"""
    SELECT d.dane_code, d.name, d.level, parent.name
    FROM {AdminDivision._meta.db_table} d
    JOIN {Trajectory._meta.db_table} t ON t.id = %s
    LEFT JOIN {AdminDivision._meta.db_table} parent ON parent.id = d.parent_id
    WHERE ST_Intersects(d.geometry, t.path)
    ORDER BY ST_LineLocatePoint(
        t.path,
        ST_ClosestPoint(ST_Intersection(t.path, d.geometry), ST_StartPoint(t.path))
    ), d.dane_code
"""


# Municipio (y su departamento) que contiene cada nodo de la corrida. Un nodo sobre
# un límite toca dos municipios: se toma el de código menor, para que sea estable.
NODE_DIVISIONS_SQL = f"""
    SELECT DISTINCT ON (p.id) p.id, m.dane_code, m.name, dep.dane_code, dep.name
    FROM {TrajectoryPoint._meta.db_table} p
    JOIN {Trajectory._meta.db_table} t ON t.id = p.trajectory_id
    JOIN {AdminDivision._meta.db_table} m
        ON m.level = %s AND ST_Intersects(m.geometry, p.location)
    LEFT JOIN {AdminDivision._meta.db_table} dep ON dep.id = m.parent_id
    WHERE t.run_id = %s
    ORDER BY p.id, m.dane_code
"""


def node_divisions(run: Run) -> dict[int, dict[str, str | None]]:
    """Municipio y departamento de cada nodo (por id del punto); fuera de Colombia no aparece."""
    if not boundaries_loaded():
        return {}
    result: dict[int, dict[str, str | None]] = {}
    with connection.cursor() as cursor:
        cursor.execute(NODE_DIVISIONS_SQL, [AdminDivision.Level.MUNICIPALITY, run.pk])
        for point_id, code, name, department_code, department in cursor.fetchall():
            result[point_id] = {
                "municipality_code": code,
                "municipality": name,
                "department_code": department_code,
                "department": department,
            }
    return result


def _crossed_divisions(trajectory_id: int) -> tuple[list[dict], list[dict]]:
    departments: list[dict[str, Any]] = []
    municipalities: list[dict[str, Any]] = []
    with connection.cursor() as cursor:
        cursor.execute(CROSSED_DIVISIONS_SQL, [trajectory_id])
        for code, name, level, parent_name in cursor.fetchall():
            if level == AdminDivision.Level.DEPARTMENT:
                departments.append({"dane_code": code, "name": name})
            else:
                municipalities.append({"dane_code": code, "name": name, "department": parent_name})
    return departments, municipalities


def _merge(groups: list[list[dict]]) -> list[dict]:
    """Une listas conservando el primer orden de aparición y sin repetir."""
    seen: set[str] = set()
    merged = []
    for group in groups:
        for item in group:
            if item["dane_code"] not in seen:
                seen.add(item["dane_code"])
                merged.append(item)
    return merged


def run_summary(run: Run) -> dict[str, Any]:
    loaded = boundaries_loaded()
    origin = municipality_at(run.latitude, run.longitude) if loaded else None
    trajectories = []
    for trajectory in (
        run.trajectories.annotate(length=Length("path")).prefetch_related("points").all()
    ):
        points = list(trajectory.points.all())
        altitudes = [point.altitude_m for point in points]
        end = points[-1]
        departments, municipalities = _crossed_divisions(trajectory.pk) if loaded else ([], [])
        trajectories.append(
            {
                "height_m": trajectory.height_m,
                "distance_km": round(trajectory.length.km, 1),
                "altitude_min_m": round(min(altitudes)),
                "altitude_max_m": round(max(altitudes)),
                "points": len(points),
                "end": {
                    "timestamp": geojson.utc_iso(end.timestamp),
                    "latitude": round(end.location.y, 4),
                    "longitude": round(end.location.x, 4),
                    "altitude_m": round(end.altitude_m),
                },
                "departments": departments,
                "municipalities": municipalities,
            }
        )
    return {
        "boundaries_loaded": loaded,
        "origin_municipality": division_payload(origin) if origin else None,
        "meteorology_files": met_files_payload(run_met_files(run)),
        "trajectories": trajectories,
        "departments": _merge([t["departments"] for t in trajectories]),
        "municipalities": _merge([t["municipalities"] for t in trajectories]),
    }


def run_window(run: Run, now: datetime | None = None) -> tuple[datetime, datetime]:
    """Horas (UTC) que cubre la corrida, sin pasar de la hora actual.

    Hacia atrás desde el inicio en una retrotrayectoria y hacia adelante en una
    directa. Lo usan las mediciones SISAIRE y los puntos de calor FIRMS de la corrida.
    """
    span = timedelta(hours=run.duration_hours)
    if run.direction == Run.Direction.BACKWARD:
        start, end = run.start_time - span, run.start_time
    else:
        start, end = run.start_time, run.start_time + span
    return start, min(end, now or timezone.now())
