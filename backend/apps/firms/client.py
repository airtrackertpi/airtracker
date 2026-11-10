"""Cliente de la API de área de FIRMS (NASA).

Formato verificado en https://firms.modaps.eosdis.nasa.gov/api/area/ :

    /api/area/csv/{MAP_KEY}/{FUENTE}/{oeste,sur,este,norte}/{DÍAS}/{FECHA}

DÍAS va de 1 a 5 y FECHA (AAAA-MM-DD) es el primer día del bloque: la API
devuelve las detecciones de FECHA a FECHA + DÍAS - 1.

Las fechas que cubre cada fuente se consultan en
/api/data_availability/csv/{MAP_KEY}/ALL (columnas data_id, min_date, max_date).
"""

import csv
import io
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import requests

from apps.core.geo import BBox

logger = logging.getLogger(__name__)

# Fuentes con cobertura global (LANDSAT_NRT solo cubre EE. UU. y Canadá).
# NRT: casi tiempo real (últimos meses). SP: procesamiento estándar (histórico).
FIRMS_SOURCES = (
    "VIIRS_SNPP_NRT",
    "VIIRS_NOAA20_NRT",
    "VIIRS_NOAA21_NRT",
    "MODIS_NRT",
    "VIIRS_SNPP_SP",
    "VIIRS_NOAA20_SP",
    "MODIS_SP",
)
MAX_DAY_RANGE = 5

# Fecha de referencia para alinear los bloques de días.
_BLOCK_EPOCH = date(2000, 1, 1)


class FirmsError(Exception):
    """Error al consultar FIRMS."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class FirmsNotConfiguredError(FirmsError):
    """Falta la MAP_KEY de FIRMS."""


@dataclass(frozen=True)
class HotspotRecord:
    source: str
    latitude: float
    longitude: float
    acquired_at: datetime
    satellite: str
    instrument: str
    confidence: str
    brightness: float | None
    frp: float | None
    daynight: str
    version: str


def aligned_blocks(start: date, end: date, today: date) -> list[tuple[date, int]]:
    """Bloques de hasta 5 días que cubren [start, end], alineados a una grilla fija.

    Alinear los bloques hace que consultas con rangos distintos reutilicen los
    mismos bloques ya consultados. Los bloques que llegan hasta hoy se recortan.
    """
    offset = (start - _BLOCK_EPOCH).days // MAX_DAY_RANGE * MAX_DAY_RANGE
    block_start = _BLOCK_EPOCH + timedelta(days=offset)
    blocks: list[tuple[date, int]] = []
    while block_start <= end:
        days = min(MAX_DAY_RANGE, (today - block_start).days + 1)
        if days >= 1:
            blocks.append((block_start, days))
        block_start += timedelta(days=MAX_DAY_RANGE)
    return blocks


def _optional_float(value: str | None) -> float | None:
    if value is None or value.strip() == "":
        return None
    return float(value)


def _parse_row(row: dict[str, str], source: str) -> HotspotRecord:
    acq_time = row["acq_time"].strip().zfill(4)
    acquired_at = datetime.strptime(f"{row['acq_date'].strip()} {acq_time}", "%Y-%m-%d %H%M")
    return HotspotRecord(
        source=source,
        latitude=float(row["latitude"]),
        longitude=float(row["longitude"]),
        acquired_at=acquired_at.replace(tzinfo=UTC),
        satellite=(row.get("satellite") or "").strip(),
        instrument=(row.get("instrument") or "").strip(),
        confidence=(row.get("confidence") or "").strip(),
        # VIIRS entrega bright_ti4 y MODIS brightness.
        brightness=_optional_float(row.get("bright_ti4") or row.get("brightness")),
        frp=_optional_float(row.get("frp")),
        daynight=(row.get("daynight") or "").strip()[:1],
        version=(row.get("version") or "").strip(),
    )


def parse_availability_csv(text: str) -> dict[str, tuple[date, date]]:
    """Primer y último día con datos de cada fuente (respuesta de data_availability)."""
    content = text.lstrip("﻿").strip()
    header = content.splitlines()[0] if content else ""
    if not header.lower().startswith("data_id"):
        raise FirmsError(f"Respuesta inesperada de FIRMS: {header[:200]}")
    availability: dict[str, tuple[date, date]] = {}
    for row in csv.DictReader(io.StringIO(content)):
        try:
            availability[row["data_id"].strip()] = (
                date.fromisoformat(row["min_date"].strip()),
                date.fromisoformat(row["max_date"].strip()),
            )
        except (KeyError, ValueError, AttributeError):
            continue
    return availability


def parse_area_csv(text: str, source: str) -> list[HotspotRecord]:
    """Convierte la respuesta CSV de FIRMS en registros.

    FIRMS responde con texto plano (por ejemplo, "Invalid MAP_KEY.") cuando
    hay un error, así que se exige que la primera línea sea el encabezado.
    """
    content = text.lstrip("﻿").strip()
    if not content:
        return []
    header = content.splitlines()[0]
    if not header.lower().startswith("latitude"):
        raise FirmsError(f"Respuesta inesperada de FIRMS: {header[:200]}")

    records: list[HotspotRecord] = []
    skipped = 0
    for row in csv.DictReader(io.StringIO(content)):
        try:
            records.append(_parse_row(row, source))
        except (KeyError, ValueError, TypeError):
            skipped += 1
    if skipped:
        logger.warning("FIRMS %s: se omitieron %d filas con formato inválido", source, skipped)
    return records


class FirmsClient:
    def __init__(
        self,
        map_key: str,
        base_url: str,
        timeout: int,
        session: requests.Session | None = None,
    ) -> None:
        if not map_key:
            raise FirmsNotConfiguredError("Falta FIRMS_MAP_KEY en la configuración.")
        self._map_key = map_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        # Sin sesión explícita cada llamada usa su propia conexión, lo que
        # permite descargar bloques en paralelo desde varios hilos.
        self._get = session.get if session is not None else requests.get

    def _hide_key(self, text: str) -> str:
        return text.replace(self._map_key, "***")

    def area_url(self, source: str, bbox: BBox, start: date, days: int) -> str:
        return (
            f"{self._base_url}/api/area/csv/{self._map_key}/{source}/{bbox}/{days}/"
            f"{start:%Y-%m-%d}"
        )

    def _fetch(self, url: str) -> str:
        try:
            response = self._get(url, timeout=self._timeout)
        except requests.RequestException as exc:
            # El mensaje de requests incluye la URL, que contiene la MAP_KEY; por
            # eso se oculta y no se encadena la excepción original.
            message = f"No fue posible conectar con FIRMS: {self._hide_key(str(exc))}"
            raise FirmsError(message) from None
        if response.status_code != 200:
            raise FirmsError(
                f"FIRMS respondió con código {response.status_code}: "
                f"{self._hide_key(response.text.strip()[:200])}",
                status_code=response.status_code,
            )
        return response.text

    def fetch_area(self, source: str, bbox: BBox, start: date, days: int) -> list[HotspotRecord]:
        if source not in FIRMS_SOURCES:
            raise ValueError(f"Fuente FIRMS no soportada: {source}")
        if not 1 <= days <= MAX_DAY_RANGE:
            raise ValueError(f"FIRMS acepta de 1 a {MAX_DAY_RANGE} días por consulta.")
        return parse_area_csv(self._fetch(self.area_url(source, bbox, start, days)), source)

    def availability_url(self) -> str:
        return f"{self._base_url}/api/data_availability/csv/{self._map_key}/ALL"

    def fetch_availability(self) -> dict[str, tuple[date, date]]:
        """Primer y último día con datos de cada fuente de FIRMS."""
        return parse_availability_csv(self._fetch(self.availability_url()))
