"""Consulta de puntos de calor: descarga desde FIRMS, almacenamiento y lectura."""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from django.conf import settings
from django.contrib.gis.geos import Point, Polygon
from django.core.cache import cache

from apps.core import geojson
from apps.core.geo import BBox
from apps.core.models import ApiLog
from apps.firms.client import FirmsClient, FirmsError, HotspotRecord, aligned_blocks
from apps.firms.models import FireHotspot

# Descargas simultáneas a FIRMS (muy por debajo del límite de 5.000 por 10 min).
MAX_PARALLEL_DOWNLOADS = 4


@dataclass(frozen=True)
class HotspotQuery:
    bbox: BBox
    start: date
    end: date
    sources: list[str]


@dataclass
class FetchSummary:
    downloaded_blocks: int = 0
    cached_blocks: int = 0
    failed_blocks: list[str] = field(default_factory=list)


def get_firms_client() -> FirmsClient:
    return FirmsClient(
        map_key=settings.FIRMS_MAP_KEY,
        base_url=settings.FIRMS_BASE_URL,
        timeout=settings.FIRMS_TIMEOUT_SECONDS,
    )


def utc_today() -> date:
    return datetime.now(UTC).date()


def _block_cache_key(source: str, area: BBox, block_start: date, days: int) -> str:
    return f"firms-block:{source}:{area}:{block_start:%Y-%m-%d}:{days}"


def _block_ttl(block_start: date, days: int, today: date) -> int:
    """Los bloques recientes pueden recibir detecciones nuevas; los antiguos no."""
    block_end = block_start + timedelta(days=days - 1)
    if block_end >= today - timedelta(days=1):
        return settings.FIRMS_RECENT_CACHE_SECONDS
    return settings.FIRMS_PAST_CACHE_SECONDS


def _download(
    client: FirmsClient, source: str, area: BBox, block_start: date, days: int
) -> tuple[list[HotspotRecord] | None, FirmsError | None, int]:
    started = time.monotonic()
    try:
        records = client.fetch_area(source, area, block_start, days)
        error = None
    except FirmsError as exc:
        records, error = None, exc
    return records, error, int((time.monotonic() - started) * 1000)


def _store(records: list[HotspotRecord]) -> None:
    # Una misma detección repetida en el lote haría fallar el ON CONFLICT.
    unique = {(r.source, r.acquired_at, r.latitude, r.longitude): r for r in records}
    objects = [
        FireHotspot(
            source=r.source,
            acquired_at=r.acquired_at,
            latitude=r.latitude,
            longitude=r.longitude,
            location=Point(r.longitude, r.latitude, srid=4326),
            satellite=r.satellite,
            instrument=r.instrument,
            confidence=r.confidence,
            brightness=r.brightness,
            frp=r.frp,
            daynight=r.daynight,
            version=r.version,
        )
        for r in unique.values()
    ]
    FireHotspot.objects.bulk_create(
        objects,
        batch_size=1000,
        update_conflicts=True,
        unique_fields=["source", "acquired_at", "latitude", "longitude"],
        update_fields=[
            "satellite",
            "instrument",
            "confidence",
            "brightness",
            "frp",
            "daynight",
            "version",
            "fetched_at",
        ],
    )


def ensure_hotspots(
    query: HotspotQuery, *, client: FirmsClient | None = None, today: date | None = None
) -> FetchSummary:
    """Descarga de FIRMS los bloques de la consulta que no estén en caché.

    El área se amplía a grados enteros y los días se agrupan en bloques
    alineados, de modo que mover un poco el mapa o cambiar el rango de fechas
    reutiliza lo ya descargado. Cada llamada queda registrada en ApiLog.
    """
    client = client or get_firms_client()
    today = today or utc_today()
    area = query.bbox.snapped()
    summary = FetchSummary()

    pending: list[tuple[str, date, int, str]] = []
    for source in query.sources:
        for block_start, days in aligned_blocks(query.start, query.end, today):
            key = _block_cache_key(source, area, block_start, days)
            if cache.get(key):
                summary.cached_blocks += 1
            else:
                pending.append((source, block_start, days, key))

    if not pending:
        return summary

    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_DOWNLOADS) as pool:
        futures = {
            pool.submit(_download, client, source, area, block_start, days): (
                source,
                block_start,
                days,
                key,
            )
            for source, block_start, days, key in pending
        }
        for future in as_completed(futures):
            source, block_start, days, key = futures[future]
            records, error, duration_ms = future.result()
            ApiLog.objects.create(
                service=ApiLog.Service.FIRMS,
                operation="area",
                success=error is None,
                http_status=error.status_code if error else 200,
                duration_ms=duration_ms,
                request_params={
                    "source": source,
                    "bbox": str(area),
                    "start": block_start.isoformat(),
                    "days": days,
                },
                detail=str(error) if error else f"{len(records or [])} detecciones",
            )
            if error is not None:
                summary.failed_blocks.append(f"{source} desde {block_start}: {error}")
                continue
            _store(records or [])
            cache.set(key, True, timeout=_block_ttl(block_start, days, today))
            summary.downloaded_blocks += 1

    if summary.failed_blocks and not (summary.downloaded_blocks or summary.cached_blocks):
        raise FirmsError(summary.failed_blocks[0])
    return summary


def query_hotspots(query: HotspotQuery) -> tuple[list[dict[str, Any]], bool]:
    """Detecciones almacenadas dentro del área, las fechas y las fuentes pedidas.

    Devuelve las features GeoJSON y si el resultado se recortó al máximo.
    """
    area = Polygon.from_bbox(query.bbox.as_tuple())
    area.srid = 4326
    start = datetime.combine(query.start, datetime.min.time(), tzinfo=UTC)
    end = datetime.combine(query.end + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    limit = settings.FIRMS_MAX_FEATURES

    rows = list(
        FireHotspot.objects.filter(
            source__in=query.sources,
            acquired_at__gte=start,
            acquired_at__lt=end,
            location__intersects=area,
        )
        .order_by("acquired_at")
        .values_list(
            "id",
            "longitude",
            "latitude",
            "source",
            "acquired_at",
            "satellite",
            "instrument",
            "confidence",
            "brightness",
            "frp",
            "daynight",
        )[: limit + 1]
    )
    truncated = len(rows) > limit
    features = [
        geojson.feature(
            geojson.point(lon, lat),
            {
                "source": source,
                "acquired_at": geojson.utc_iso(acquired_at),
                "satellite": satellite,
                "instrument": instrument,
                "confidence": confidence,
                "brightness": brightness,
                "frp": frp,
                "daynight": daynight,
            },
            feature_id=pk,
        )
        for (
            pk,
            lon,
            lat,
            source,
            acquired_at,
            satellite,
            instrument,
            confidence,
            brightness,
            frp,
            daynight,
        ) in rows[:limit]
    ]
    return features, truncated
