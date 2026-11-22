"""Mediciones SISAIRE de las estaciones cercanas a una corrida.

- Estaciones: las vigentes a menos de buffer_km de alguna trayectoria de la
  corrida (SISAIRE_STATION_BUFFER_KM por defecto; el usuario lo ajusta hasta
  RUN_BUFFER_MAX_KM). Es un filtro espacial; no implica relación causal.
- Periodo: las horas que cubre la corrida (hacia atrás desde el inicio en una
  retrotrayectoria, hacia adelante en una directa), sin pasar de la hora actual.
- Contaminantes: SISAIRE_POLLUTANTS (criterio), según lo que mida cada estación.
- Fuente por día: datos.gov.co hasta el último día publicado; después, el
  portal SISAIRE. Cada día consultado queda en MeasurementCoverage para no
  repetir la consulta; los días recientes del portal se refrescan.
"""

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from apps.core.audit import api_call
from apps.core.models import ApiLog
from apps.hysplit.models import Run, Trajectory
from apps.hysplit.summary import run_window
from apps.sisaire.measurements.base import (
    COLOMBIA_TZ,
    MeasurementRecord,
    MeasurementSourceError,
)
from apps.sisaire.measurements.open_data import OpenDataClient
from apps.sisaire.measurements.portal import PortalClient
from apps.sisaire.models import MeasurementCoverage, SisaireMeasurement, SisaireStation

Source = SisaireMeasurement.Source

LATEST_OPEN_DATA_KEY = "sisaire:open-data:latest-day"
RUN_LOCK_KEY = "sisaire:measurements:run:{}"
RUN_ERROR_KEY = "sisaire:measurements:error:{}"
PORTAL_LOCK_KEY = "sisaire:portal:busy"

NEARBY_STATIONS_SQL = f"""
    SELECT s.id, MIN(ST_Distance(s.location::geography, t.path::geography)) AS distance_m
    FROM {SisaireStation._meta.db_table} s
    JOIN {Trajectory._meta.db_table} t ON t.run_id = %s
    WHERE s.is_current
      AND ST_DWithin(s.location::geography, t.path::geography, %s)
    GROUP BY s.id
    ORDER BY distance_m, s.id
"""


@dataclass(frozen=True)
class NearbyStation:
    station: SisaireStation
    distance_km: float


@dataclass(frozen=True)
class MeasurementStatus:
    state: str  # complete, loading, pending, error
    missing_days: int
    error: str = ""


# --- Estaciones, periodo y contaminantes ----------------------------------------


def station_buffer_km(buffer_km: float | None) -> float:
    return settings.SISAIRE_STATION_BUFFER_KM if buffer_km is None else buffer_km


def nearby_stations(run: Run, buffer_km: float | None = None) -> list[NearbyStation]:
    buffer_m = station_buffer_km(buffer_km) * 1000
    with connection.cursor() as cursor:
        cursor.execute(NEARBY_STATIONS_SQL, [run.pk, buffer_m])
        distances = {station_id: distance for station_id, distance in cursor.fetchall()}
    stations = SisaireStation.objects.in_bulk(list(distances))
    return [
        NearbyStation(stations[station_id], round(distance / 1000, 2))
        for station_id, distance in distances.items()
    ]


def window_days(start: datetime, end: datetime) -> list[date]:
    """Días en hora local de Colombia que cubren el periodo."""
    first = start.astimezone(COLOMBIA_TZ).date()
    last = end.astimezone(COLOMBIA_TZ).date()
    return [first + timedelta(days=offset) for offset in range((last - first).days + 1)]


def station_pollutants(station: SisaireStation) -> list[str]:
    """Contaminantes configurados que mide la estación (todos si la capa no lo dice)."""
    configured = list(settings.SISAIRE_POLLUTANTS)
    measured = {item.strip().upper() for item in station.variables.split(",") if item.strip()}
    if not measured:
        return configured
    return [pollutant for pollutant in configured if pollutant.upper() in measured]


# --- Cobertura (qué días ya se consultaron) -------------------------------------


def _is_fresh(coverage: MeasurementCoverage, today: date, now: datetime) -> bool:
    """Los días recientes del portal pueden recibir datos tardíos: se refrescan."""
    if coverage.source == Source.OPEN_DATA:
        return True
    if coverage.day < today - timedelta(days=settings.SISAIRE_RECENT_DAYS):
        return True
    return coverage.fetched_at >= now - timedelta(hours=settings.SISAIRE_RECENT_CACHE_HOURS)


def missing_days(
    stations: list[SisaireStation], days: list[date], now: datetime | None = None
) -> dict[SisaireStation, list[date]]:
    now = now or timezone.now()
    today = now.astimezone(COLOMBIA_TZ).date()
    covered = MeasurementCoverage.objects.filter(station__in=stations, day__in=days)
    fresh = {(c.station_id, c.day) for c in covered if _is_fresh(c, today, now)}
    result: dict[SisaireStation, list[date]] = {}
    for station in stations:
        if not station_pollutants(station):
            continue
        pending = [day for day in days if day <= today and (station.pk, day) not in fresh]
        if pending:
            result[station] = pending
    return result


# --- Descarga y guardado --------------------------------------------------------


def latest_open_data_day(client: OpenDataClient | None = None) -> date | None:
    """Último día publicado en datos.gov.co (se consulta una vez al día)."""
    cached = cache.get(LATEST_OPEN_DATA_KEY)
    if cached:
        return date.fromisoformat(cached)
    client = client or OpenDataClient()
    with api_call(ApiLog.Service.SISAIRE, "measurements_open_data_latest") as log:
        latest = client.latest_day()
        log.detail = f"Último día publicado: {latest}"
    if latest:
        cache.set(LATEST_OPEN_DATA_KEY, latest.isoformat(), timeout=24 * 3600)
    return latest


def _to_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=COLOMBIA_TZ).astimezone(UTC)


def _store(
    records: list[MeasurementRecord],
    source: str,
    stations: list[SisaireStation],
    days: list[date],
    now: datetime,
) -> int:
    """Guarda las mediciones y marca los días como consultados, en una transacción."""
    by_code = {station.code: station for station in stations}
    rows = [
        SisaireMeasurement(
            station=by_code[record.station_code],
            pollutant=record.pollutant,
            start_time=_to_utc(record.start_local),
            end_time=_to_utc(record.end_local),
            value=record.value,
            unit=record.unit,
            source=source,
        )
        for record in records
        if record.station_code in by_code and record.start_local.date() in days
    ]
    with transaction.atomic():
        SisaireMeasurement.objects.bulk_create(
            rows,
            update_conflicts=True,
            unique_fields=["station", "pollutant", "start_time"],
            update_fields=["end_time", "value", "unit", "source", "fetched_at"],
            batch_size=2000,
        )
        for station in stations:
            for day in days:
                MeasurementCoverage.objects.update_or_create(
                    station=station, day=day, defaults={"source": source, "fetched_at": now}
                )
    return len(rows)


def _group_by_days(pending: dict[SisaireStation, list[date]]) -> dict[tuple[date, ...], list]:
    """Agrupa estaciones que necesitan los mismos días, para pedirlas juntas."""
    groups: dict[tuple[date, ...], list[SisaireStation]] = defaultdict(list)
    for station, days in pending.items():
        groups[tuple(days)].append(station)
    return groups


def _fetch_and_store(
    run: Run,
    source: str,
    client: Any,
    pending: dict[SisaireStation, list[date]],
    now: datetime,
) -> int:
    stored = 0
    for days, stations in _group_by_days(pending).items():
        pollutants = sorted({p for station in stations for p in station_pollutants(station)})
        codes = [station.code for station in stations]
        operation = (
            "measurements_open_data" if source == Source.OPEN_DATA else "measurements_portal"
        )
        params = {
            "stations": codes,
            "pollutants": pollutants,
            "first_day": days[0].isoformat(),
            "last_day": days[-1].isoformat(),
        }
        with api_call(ApiLog.Service.SISAIRE, operation, run=run, params=params) as log:
            records = client.fetch(codes, pollutants, days[0], days[-1])
            count = _store(records, source, stations, list(days), now)
            log.detail = f"{count} mediciones guardadas"
        stored += count
    return stored


def ensure_run_measurements(
    run: Run,
    open_data: OpenDataClient | None = None,
    portal: PortalClient | None = None,
    now: datetime | None = None,
    buffer_km: float | None = None,
) -> int:
    """Descarga las mediciones que falten para la corrida. Devuelve cuántas guardó."""
    now = now or timezone.now()
    stations = [item.station for item in nearby_stations(run, buffer_km)]
    days = window_days(*run_window(run, now))
    pending = missing_days(stations, days, now)
    if not pending:
        return 0
    open_data = open_data or OpenDataClient()
    latest = latest_open_data_day(open_data)
    from_open_data: dict[SisaireStation, list[date]] = {}
    from_portal: dict[SisaireStation, list[date]] = {}
    for station, station_days in pending.items():
        old = [day for day in station_days if latest and day <= latest]
        recent = [day for day in station_days if not latest or day > latest]
        if old:
            from_open_data[station] = old
        if recent:
            from_portal[station] = recent

    stored = _fetch_and_store(run, Source.OPEN_DATA, open_data, from_open_data, now)
    if from_portal:
        # Una sola descarga del portal a la vez en todo el sistema.
        if not cache.add(PORTAL_LOCK_KEY, run.pk, timeout=settings.SISAIRE_PORTAL_LOCK_SECONDS):
            raise PortalBusyError("Otra descarga del portal SISAIRE está en curso.")
        try:
            stored += _fetch_and_store(
                run, Source.PORTAL, portal or PortalClient(), from_portal, now
            )
        finally:
            cache.delete(PORTAL_LOCK_KEY)
    return stored


class PortalBusyError(Exception):
    """El portal está atendiendo otra descarga; la tarea se reintenta más tarde."""


# --- Estado y solicitud asíncrona -----------------------------------------------


def measurement_status(
    run: Run, now: datetime | None = None, buffer_km: float | None = None
) -> MeasurementStatus:
    stations = [item.station for item in nearby_stations(run, buffer_km)]
    pending = missing_days(stations, window_days(*run_window(run, now)), now)
    count = sum(len(days) for days in pending.values())
    if not pending:
        return MeasurementStatus("complete", 0)
    if cache.get(RUN_LOCK_KEY.format(run.pk)):
        return MeasurementStatus("loading", count)
    error = cache.get(RUN_ERROR_KEY.format(run.pk))
    if error:
        return MeasurementStatus("error", count, error)
    return MeasurementStatus("pending", count)


def request_run_measurements(run: Run, buffer_km: float | None = None) -> MeasurementStatus:
    """Encola la descarga si faltan mediciones y no hay otra en curso para la corrida.

    Si hay otra en curso (por ejemplo, con otro radio), la siguiente consulta del
    cliente encola la que falte cuando esa termine.
    """
    status = measurement_status(run, buffer_km=buffer_km)
    if status.state != "pending":
        return status
    if cache.add(RUN_LOCK_KEY.format(run.pk), True, timeout=settings.SISAIRE_RUN_LOCK_SECONDS):
        from apps.sisaire.tasks import fetch_run_measurements_task

        radius = station_buffer_km(buffer_km)
        transaction.on_commit(lambda: fetch_run_measurements_task.delay(run.pk, radius))
        return MeasurementStatus("loading", status.missing_days)
    return MeasurementStatus("loading", status.missing_days)


def run_fetch_task(run_id: int, buffer_km: float | None = None) -> str:
    """Cuerpo de la tarea de Celery. Devuelve 'done', 'busy' o 'error'."""
    run = Run.objects.get(pk=run_id)
    try:
        ensure_run_measurements(run, buffer_km=buffer_km)
    except PortalBusyError:
        return "busy"
    except Exception as exc:
        # Cualquier falla (fuente caída, portal cambiado, error inesperado) se informa
        # al usuario y libera la corrida para reintentar; los días ya guardados se conservan.
        message = str(exc) if isinstance(exc, MeasurementSourceError) else "Error inesperado."
        cache.set(
            RUN_ERROR_KEY.format(run_id), message, timeout=settings.SISAIRE_ERROR_TTL_SECONDS
        )
        cache.delete(RUN_LOCK_KEY.format(run_id))
        if not isinstance(exc, MeasurementSourceError):
            raise
        return "error"
    cache.delete(RUN_ERROR_KEY.format(run_id))
    cache.delete(RUN_LOCK_KEY.format(run_id))
    return "done"


# --- Consulta para la API y la exportación --------------------------------------


@dataclass(frozen=True)
class RunMeasurements:
    window_start: datetime
    window_end: datetime
    stations: list[NearbyStation]
    measurements: dict[int, list[SisaireMeasurement]]  # id de estación → mediciones
    status: MeasurementStatus
    buffer_km: float

    @property
    def signature(self) -> str:
        """Huella de las estaciones y mediciones incluidas (para regenerar exportaciones).

        Cambia si cambia cualquier valor, no solo la cantidad: el portal puede
        corregir mediciones recientes al volver a consultarlas.
        """
        digest = hashlib.sha256()
        digest.update(f"{self.status.state}|{self.buffer_km:g}".encode())
        for item in self.stations:
            digest.update(f"|{item.station.code}:{item.distance_km}".encode())
            for m in self.measurements.get(item.station.pk, []):
                digest.update(f"|{m.pollutant}{m.start_time.isoformat()}={m.value}".encode())
        return digest.hexdigest()


def run_measurements(
    run: Run, now: datetime | None = None, buffer_km: float | None = None
) -> RunMeasurements:
    buffer_km = station_buffer_km(buffer_km)
    start, end = run_window(run, now)
    stations = nearby_stations(run, buffer_km)
    by_station: dict[int, list[SisaireMeasurement]] = defaultdict(list)
    queryset = SisaireMeasurement.objects.filter(
        station__in=[item.station for item in stations],
        start_time__gte=start,
        start_time__lte=end,
    ).order_by("station_id", "pollutant", "start_time")
    for measurement in queryset:
        by_station[measurement.station_id].append(measurement)
    status = measurement_status(run, now, buffer_km)
    return RunMeasurements(start, end, stations, dict(by_station), status, buffer_km)


def measurements_payload(data: RunMeasurements) -> dict[str, Any]:
    """Series por contaminante para la API: [[inicio UTC, valor], ...]."""
    from apps.core import geojson

    features = []
    for item in data.stations:
        station = item.station
        series: dict[str, dict[str, Any]] = {}
        for measurement in data.measurements.get(station.pk, []):
            entry = series.setdefault(
                measurement.pollutant, {"unit": measurement.unit, "sources": set(), "values": []}
            )
            entry["sources"].add(measurement.source)
            entry["values"].append([geojson.utc_iso(measurement.start_time), measurement.value])
        for entry in series.values():
            entry["sources"] = sorted(entry["sources"])
        features.append(
            geojson.feature(
                geojson.point(station.location.x, station.location.y),
                {
                    "code": station.code,
                    "name": station.name,
                    "municipality": station.municipality,
                    "department": station.department,
                    "station_type": station.station_type,
                    "variables": station.variables,
                    "network": station.network,
                    "detail_url": station.detail_url,
                    "distance_km": item.distance_km,
                    "pollutants": station_pollutants(station),
                    "series": series,
                },
                feature_id=station.pk,
            )
        )
    return geojson.feature_collection(
        features,
        metadata={
            "window_start": geojson.utc_iso(data.window_start),
            "window_end": geojson.utc_iso(data.window_end),
            "buffer_km": data.buffer_km,
            "status": data.status.state,
            "missing_days": data.status.missing_days,
            "error": data.status.error,
            "attribution": "SISAIRE – IDEAM (datos.gov.co y portal SISAIRE)",
        },
    )
