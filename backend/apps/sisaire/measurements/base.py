"""Tipos comunes de las fuentes de mediciones SISAIRE."""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

# SISAIRE publica las horas en hora local de Colombia (UTC−5, sin horario de
# verano). Supuesto pendiente de confirmar con el IDEAM.
COLOMBIA_TZ = ZoneInfo("America/Bogota")
# Unidad de los contaminantes criterio en la serie de SISAIRE (concentración
# estándar). El CSV del portal no la trae; datos.gov.co la informa como ug/m3.
DEFAULT_UNIT = "µg/m³"


@dataclass(frozen=True)
class MeasurementRecord:
    station_code: str
    pollutant: str
    start_local: datetime  # Sin zona horaria: hora local de Colombia.
    end_local: datetime | None
    value: float
    unit: str = DEFAULT_UNIT


class MeasurementSourceError(Exception):
    """La fuente de mediciones no respondió o respondió algo inesperado."""


def normalize_unit(unit: str) -> str:
    return DEFAULT_UNIT if unit.strip().lower() in {"ug/m3", "µg/m3", "µg/m³"} else unit.strip()
