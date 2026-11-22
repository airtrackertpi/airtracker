"""Puntos de calor FIRMS cercanos a una corrida (capa puntos_calor de las exportaciones).

- Área: detecciones a menos de buffer_km de alguna trayectoria de la corrida
  (FIRMS_RUN_BUFFER_KM por defecto; el usuario lo ajusta hasta RUN_BUFFER_MAX_KM).
  Es un criterio espacial de selección, no una relación causal.
- Periodo: las horas que cubre la corrida (run_window), en UTC.
- Satélites: los de FIRMS_DEFAULT_SOURCES. Para cada uno se usa el procesamiento
  estándar (SP) en los días que FIRMS ya publicó y el casi tiempo real (NRT)
  después. Nunca se combinan SP y NRT del mismo satélite para un mismo día, para
  no duplicar detecciones.
- Las detecciones se descargan con ensure_hotspots (misma caché por bloques que
  el mapa) y cada llamada queda en ApiLog.
"""

import hashlib
import math
import time
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.gis.db.models import Extent
from django.core.cache import cache
from django.db import connection

from apps.core import geojson
from apps.core.geo import BBox
from apps.core.models import ApiLog
from apps.firms.client import FIRMS_SOURCES, FirmsClient, FirmsError
from apps.firms.models import FireHotspot
from apps.firms.services import HotspotQuery, ensure_hotspots, get_firms_client
from apps.hysplit.models import Run, Trajectory
from apps.hysplit.summary import run_window

AVAILABILITY_CACHE_KEY = "firms:data-availability"
AVAILABILITY_CACHE_SECONDS = 6 * 3600
KM_PER_DEGREE = 111.32


@dataclass(frozen=True)
class SourceSegment:
    """Días (UTC) que se consultan con una fuente."""

    source: str
    first_day: date
    last_day: date


@dataclass(frozen=True)
class NearbyHotspot:
    hotspot: FireHotspot
    distance_km: float


@dataclass(frozen=True)
class RunHotspots:
    window_start: datetime
    window_end: datetime
    hotspots: list[NearbyHotspot] = field(default_factory=list)
    segments: list[SourceSegment] = field(default_factory=list)
    error: str = ""
    truncated: bool = False
    buffer_km: float = 0.0

    @property
    def sources(self) -> list[str]:
        return list(dict.fromkeys(segment.source for segment in self.segments))

    @property
    def signature(self) -> str:
        """Cambia si cambian las detecciones o el estado; decide si regenerar el archivo."""
        ids = ",".join(str(item.hotspot.pk) for item in self.hotspots)
        raw = f"{self.buffer_km:g}|{ids}|{self.error}|{self.truncated}"
        return hashlib.sha1(raw.encode()).hexdigest()[:16]


def satellite_families() -> list[str]:
    """Satélites (sin el sufijo _NRT o _SP) de las fuentes por defecto."""
    families = []
    for source in settings.FIRMS_DEFAULT_SOURCES:
        family = source.rsplit("_", 1)[0]
        if family not in families:
            families.append(family)
    return families


def plan_sources(
    families: list[str],
    first_day: date,
    last_day: date,
    availability: dict[str, tuple[date, date]],
) -> list[SourceSegment]:
    """Qué fuente consultar en qué días: SP donde ya existe y NRT después."""
    segments: list[SourceSegment] = []
    for family in families:
        sp_source, nrt_source = f"{family}_SP", f"{family}_NRT"
        sp = availability.get(sp_source) if sp_source in FIRMS_SOURCES else None
        nrt = availability.get(nrt_source) if nrt_source in FIRMS_SOURCES else None
        nrt_from = first_day
        if sp:
            start, end = max(first_day, sp[0]), min(last_day, sp[1])
            if start <= end:
                segments.append(SourceSegment(sp_source, start, end))
            nrt_from = max(nrt_from, sp[1] + timedelta(days=1))
        if nrt:
            start, end = max(nrt_from, nrt[0]), min(last_day, nrt[1])
            if start <= end:
                segments.append(SourceSegment(nrt_source, start, end))
    return segments


def data_availability(client: FirmsClient) -> dict[str, tuple[date, date]]:
    """Fechas que cubre cada fuente de FIRMS (en caché unas horas)."""
    cached = cache.get(AVAILABILITY_CACHE_KEY)
    if cached:
        return cached
    started = time.monotonic()
    try:
        availability = client.fetch_availability()
    except FirmsError as exc:
        ApiLog.objects.create(
            service=ApiLog.Service.FIRMS,
            operation="data_availability",
            success=False,
            http_status=exc.status_code,
            duration_ms=int((time.monotonic() - started) * 1000),
            detail=str(exc),
        )
        raise
    ApiLog.objects.create(
        service=ApiLog.Service.FIRMS,
        operation="data_availability",
        success=True,
        http_status=200,
        duration_ms=int((time.monotonic() - started) * 1000),
        detail=f"{len(availability)} fuentes",
    )
    cache.set(AVAILABILITY_CACHE_KEY, availability, timeout=AVAILABILITY_CACHE_SECONDS)
    return availability


def search_area(run: Run, buffer_km: float) -> BBox | None:
    """Rectángulo de las trayectorias ampliado en buffer_km por cada lado."""
    extent = Trajectory.objects.filter(run=run).aggregate(extent=Extent("path"))["extent"]
    if not extent:
        return None
    west, south, east, north = extent
    lat_margin = buffer_km / KM_PER_DEGREE
    widest = min(89.0, max(abs(south), abs(north)) + lat_margin)
    lon_margin = buffer_km / (KM_PER_DEGREE * math.cos(math.radians(widest)))
    return BBox(
        max(-180.0, west - lon_margin),
        max(-90.0, south - lat_margin),
        min(180.0, east + lon_margin),
        min(90.0, north + lat_margin),
    )


NEARBY_HOTSPOTS_SQL = """
    SELECT h.id, MIN(ST_Distance(h.location::geography, t.path::geography)) AS distance_m
    FROM {hotspots} h
    JOIN {trajectories} t ON t.run_id = %s
    WHERE h.acquired_at >= %s AND h.acquired_at <= %s
      AND ({sources})
      AND ST_DWithin(h.location::geography, t.path::geography, %s)
    GROUP BY h.id
    ORDER BY MIN(h.acquired_at), h.id
    LIMIT %s
"""


def _nearby(
    run: Run, window: tuple[datetime, datetime], segments: list[SourceSegment], buffer_km: float
) -> tuple[list[NearbyHotspot], bool]:
    conditions, params = [], []
    for segment in segments:
        conditions.append("(h.source = %s AND h.acquired_at >= %s AND h.acquired_at < %s)")
        params += [
            segment.source,
            segment.first_day,
            segment.last_day + timedelta(days=1),
        ]
    sql = NEARBY_HOTSPOTS_SQL.format(
        hotspots=FireHotspot._meta.db_table,
        trajectories=Trajectory._meta.db_table,
        sources=" OR ".join(conditions),
    )
    limit = settings.FIRMS_MAX_FEATURES
    with connection.cursor() as cursor:
        cursor.execute(sql, [run.pk, *window, *params, buffer_km * 1000, limit + 1])
        distances = dict(cursor.fetchall())
    truncated = len(distances) > limit
    ids = list(distances)[:limit]
    by_id = FireHotspot.objects.in_bulk(ids)
    return [NearbyHotspot(by_id[pk], round(distances[pk] / 1000, 2)) for pk in ids], truncated


def run_hotspots_payload(run: Run, info: RunHotspots) -> dict:
    """GeoJSON de los puntos de calor de la corrida (las mismas detecciones de la exportación)."""
    features = [
        geojson.feature(
            geojson.point(item.hotspot.longitude, item.hotspot.latitude),
            {
                "source": item.hotspot.source,
                "acquired_at": geojson.utc_iso(item.hotspot.acquired_at),
                "satellite": item.hotspot.satellite,
                "instrument": item.hotspot.instrument,
                "confidence": item.hotspot.confidence,
                "brightness": item.hotspot.brightness,
                "frp": item.hotspot.frp,
                "daynight": item.hotspot.daynight,
                "distance_km": item.distance_km,
            },
            feature_id=item.hotspot.pk,
        )
        for item in info.hotspots
    ]
    return geojson.feature_collection(
        features,
        metadata={
            "run_id": run.pk,
            "buffer_km": info.buffer_km,
            "window_start": geojson.utc_iso(info.window_start),
            "window_end": geojson.utc_iso(info.window_end),
            "sources": info.sources,
            "count": len(features),
            "truncated": info.truncated,
            "error": info.error,
            "attribution": "NASA FIRMS (Fire Information for Resource Management System)",
        },
    )


def run_hotspots(
    run: Run, *, buffer_km: float | None = None, client: FirmsClient | None = None
) -> RunHotspots:
    """Descarga (si hace falta) y devuelve los puntos de calor cercanos a la corrida.

    buffer_km: distancia máxima a la trayectoria (FIRMS_RUN_BUFFER_KM si se omite).
    Nunca lanza excepciones por FIRMS: si no responde, el error queda en el
    resultado y la exportación lo informa.
    """
    buffer_km = settings.FIRMS_RUN_BUFFER_KM if buffer_km is None else buffer_km
    window = run_window(run)
    empty = RunHotspots(window_start=window[0], window_end=window[1], buffer_km=buffer_km)
    if run.status != Run.Status.COMPLETED or window[0] >= window[1]:
        return empty
    if not settings.FIRMS_MAP_KEY:
        return replace(empty, error="FIRMS no está configurado (falta FIRMS_MAP_KEY).")
    area = search_area(run, buffer_km)
    if area is None:
        return empty

    errors: list[str] = []
    try:
        client = client or get_firms_client()
        availability = data_availability(client)
    except FirmsError as exc:
        return replace(empty, error=f"No fue posible consultar FIRMS: {exc}")
    segments = plan_sources(satellite_families(), window[0].date(), window[1].date(), availability)
    if not segments:
        return replace(
            empty, error="FIRMS no tiene datos de los satélites configurados en estas fechas."
        )
    for segment in segments:
        query = HotspotQuery(area, segment.first_day, segment.last_day, [segment.source])
        try:
            summary = ensure_hotspots(query, client=client)
        except FirmsError as exc:
            errors.append(f"{segment.source}: {exc}")
            continue
        errors.extend(summary.failed_blocks)

    hotspots, truncated = _nearby(run, window, segments, buffer_km)
    error = ""
    if errors:
        error = "Descarga incompleta de FIRMS: " + "; ".join(errors)
    return RunHotspots(*window, hotspots, segments, error, truncated, buffer_km)
