"""Sincronización de estaciones SISAIRE desde el proveedor configurado."""

from dataclasses import dataclass
from datetime import datetime

from django.contrib.gis.geos import Point
from django.db import transaction

from apps.core.audit import api_call
from apps.core.geo import BBox
from apps.core.models import ApiLog
from apps.sisaire.models import SisaireStation
from apps.sisaire.providers import SisaireProvider, StationRecord, get_sisaire_provider

# Rectángulo amplio que contiene el territorio colombiano, incluido San Andrés.
# Una estación fuera de él suele indicar latitud y longitud invertidas.
COLOMBIA_BBOX = BBox(-82.0, -5.0, -66.0, 14.0)


class StationValidationError(Exception):
    """El lote de estaciones no superó la validación; no se guarda nada."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors[:10]))
        self.errors = errors


@dataclass(frozen=True)
class SyncResult:
    loaded: int
    mode: str


def validate_records(records: list[StationRecord]) -> list[StationRecord]:
    """Valida el lote completo antes de escribir en la base de datos."""
    errors: list[str] = []
    if not records:
        errors.append("La fuente no entregó estaciones.")
    seen: set[str] = set()
    for index, record in enumerate(records, start=1):
        label = record.code or f"Registro {index}"
        if not record.code:
            errors.append(f"Registro {index}: falta el código.")
        elif record.code in seen:
            errors.append(f"{label}: código repetido.")
        seen.add(record.code)
        if not record.name:
            errors.append(f"{label}: falta el nombre.")
        inside = (
            COLOMBIA_BBOX.south <= record.latitude <= COLOMBIA_BBOX.north
            and COLOMBIA_BBOX.west <= record.longitude <= COLOMBIA_BBOX.east
        )
        if not inside:
            errors.append(
                f"{label}: coordenadas fuera de Colombia ({record.latitude}, {record.longitude})."
            )
    if errors:
        raise StationValidationError(errors)
    return records


def sync_stations(provider: SisaireProvider | None = None) -> SyncResult:
    """Reemplaza la carga de estaciones por la que entregue el proveedor.

    Si el proveedor falla o los datos no son válidos, no se modifica nada: se
    conserva la última carga válida y el error queda registrado en ApiLog.
    """
    provider = provider or get_sisaire_provider()
    with api_call(
        ApiLog.Service.SISAIRE,
        "sync",
        params={"mode": provider.mode},
        simulated=provider.simulated,
    ) as log:
        records = validate_records(provider.fetch_stations())
        with transaction.atomic():
            SisaireStation.objects.filter(is_current=True).update(is_current=False)
            for record in records:
                SisaireStation.objects.update_or_create(
                    code=record.code,
                    defaults={
                        "name": record.name,
                        "municipality": record.municipality,
                        "municipality_code": record.municipality_code,
                        "department": record.department,
                        "status": record.status,
                        "station_type": record.station_type,
                        "variables": record.variables,
                        "network": record.network,
                        "detail_url": record.detail_url,
                        "location": Point(record.longitude, record.latitude, srid=4326),
                        "last_updated": record.last_updated,
                        "source": provider.mode,
                        "is_current": True,
                    },
                )
        log.detail = f"{len(records)} estaciones cargadas"
    return SyncResult(loaded=len(records), mode=provider.mode)


def last_successful_sync() -> datetime | None:
    return (
        ApiLog.objects.filter(service=ApiLog.Service.SISAIRE, operation="sync", success=True)
        .values_list("created_at", flat=True)
        .first()
    )
