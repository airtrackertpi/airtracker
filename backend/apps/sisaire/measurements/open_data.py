"""Mediciones de los años cerrados desde datos.gov.co.

Conjunto "Calidad del Aire en Colombia" (g4t8-zkc3), publicado por la
Subdirección de Estudios Ambientales del IDEAM con la API Socrata (SODA).
Verificado el 2026-11-09: mediciones horarias de 2020 a 2025, actualización
anual, sin credenciales. Las fechas son texto 'AAAA-MM-DD HH:MM:SS'.
"""

from datetime import date, datetime, timedelta
from typing import Any

import requests
from django.conf import settings

from apps.sisaire.measurements.base import (
    MeasurementRecord,
    MeasurementSourceError,
    normalize_unit,
)

USER_AGENT = "AirTracker/1.0 (geovisor IDEAM)"
PAGE_SIZE = 50000
MAX_PAGES = 40
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _quoted(values: list[str]) -> str:
    # Los códigos y contaminantes vienen de la configuración y de la capa del
    # IDEAM; aun así se escapan las comillas simples (sintaxis SoQL).
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).replace("T", " ")[:19]
    try:
        return datetime.strptime(text, DATE_FORMAT)
    except ValueError:
        return None


class OpenDataClient:
    def __init__(
        self,
        url: str | None = None,
        timeout: int | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.url = url or settings.SISAIRE_OPEN_DATA_URL
        self.timeout = timeout or settings.SISAIRE_TIMEOUT_SECONDS
        self.session = session or requests.Session()

    def _get(self, params: dict[str, str | int]) -> list[dict[str, Any]]:
        try:
            response = self.session.get(
                self.url, params=params, timeout=self.timeout, headers={"User-Agent": USER_AGENT}
            )
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as exc:
            raise MeasurementSourceError(f"No se pudo consultar datos.gov.co: {exc}") from exc
        except ValueError as exc:
            raise MeasurementSourceError("datos.gov.co no respondió en formato JSON.") from exc
        if not isinstance(data, list):
            raise MeasurementSourceError(
                f"Respuesta inesperada de datos.gov.co: {str(data)[:200]}"
            )
        return data

    def latest_day(self) -> date | None:
        """Último día con mediciones publicadas (se usa PM2.5, la serie más completa)."""
        rows = self._get(
            {"$select": "max(med_fecha_inicio) AS ultima", "$where": "msfl_code='PM2.5'"}
        )
        latest = _parse_datetime(rows[0].get("ultima")) if rows else None
        return latest.date() if latest else None

    def fetch(
        self, station_codes: list[str], pollutants: list[str], first_day: date, last_day: date
    ) -> list[MeasurementRecord]:
        """Mediciones de las estaciones y contaminantes en los días indicados (hora local)."""
        if not station_codes or not pollutants:
            return []
        start = datetime.combine(first_day, datetime.min.time())
        end = datetime.combine(last_day + timedelta(days=1), datetime.min.time())
        where = (
            f"estacion_id in ({_quoted(station_codes)}) "
            f"AND msfl_code in ({_quoted(pollutants)}) "
            f"AND med_fecha_inicio >= '{start:{DATE_FORMAT}}' "
            f"AND med_fecha_inicio < '{end:{DATE_FORMAT}}'"
        )
        records: list[MeasurementRecord] = []
        for page in range(MAX_PAGES):
            rows = self._get(
                {
                    "$select": "estacion_id,msfl_code,med_concentracion_estandar,"
                    "med_fecha_inicio,med_fecha_final,sigla_unidad",
                    "$where": where,
                    "$order": "estacion_id,msfl_code,med_fecha_inicio",
                    "$limit": PAGE_SIZE,
                    "$offset": page * PAGE_SIZE,
                }
            )
            records.extend(record for row in rows if (record := self._to_record(row)))
            if len(rows) < PAGE_SIZE:
                return records
        raise MeasurementSourceError("datos.gov.co devolvió demasiadas páginas; se suspende.")

    @staticmethod
    def _to_record(row: dict[str, Any]) -> MeasurementRecord | None:
        start = _parse_datetime(row.get("med_fecha_inicio"))
        try:
            value = float(row["med_concentracion_estandar"])
        except (KeyError, TypeError, ValueError):
            return None
        if start is None or not row.get("estacion_id") or not row.get("msfl_code"):
            return None
        return MeasurementRecord(
            station_code=str(row["estacion_id"]).strip(),
            pollutant=str(row["msfl_code"]).strip(),
            start_local=start,
            end_local=_parse_datetime(row.get("med_fecha_final")),
            value=value,
            unit=normalize_unit(str(row.get("sigla_unidad") or "ug/m3")),
        )
