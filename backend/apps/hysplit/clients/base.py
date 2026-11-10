"""Interfaz común de los clientes de HYSPLIT (READY Web API de NOAA).

Referencia: docs/READY_Web_API_User_Guide_v0.7.0.pdf, sección 2.
"""

import io
import zipfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar

from apps.hysplit.params import TrajectoryParams


class NoaaJobStatus:
    """Estados de una corrida en NOAA (guía, sección 2.2)."""

    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    GRAPHICS_RUNNING = "GRAPHICS_RUNNING"
    COMPLETED = "COMPLETED"
    CRASHED = "CRASHED"
    GRAPHICS_FAILED = "GRAPHICS_FAILED"
    EXPIRED = "EXPIRED"


# Nombres que espera la API (no distingue mayúsculas, se usan los de la guía).
API_DATASET_NAMES = {"GDAS1": "GDAS1", "GFS": "GFS", "GFS0P25": "GFS0p25"}


class HysplitClientError(Exception):
    """Falla al comunicarse con la READY Web API o al leer su respuesta."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class DailyCounts:
    """Consumo del día que informa NOAA en cada respuesta."""

    calls: int
    limit: int


@dataclass(frozen=True)
class SubmitResult:
    uuid: str
    daily_counts: DailyCounts | None


@dataclass(frozen=True)
class StatusResult:
    uuid: str
    job_status: str
    daily_counts: DailyCounts | None


class HysplitClient(ABC):
    """Acceso a HYSPLIT. La lógica de negocio solo conoce esta interfaz."""

    simulated: ClassVar[bool]

    @abstractmethod
    def submit_trajectory(self, params: TrajectoryParams) -> SubmitResult:
        """POST /api/v1/traj: envía la corrida y devuelve su UUID."""

    @abstractmethod
    def get_trajectory_status(self, uuid: str) -> StatusResult:
        """GET /api/v1/traj/status/{UUID}."""

    @abstractmethod
    def download_trajectory(self, uuid: str) -> bytes:
        """GET /api/v1/traj/download/{UUID}: contenido del zip de resultados."""


def build_trajectory_payload(params: TrajectoryParams) -> dict[str, Any]:
    """Cuerpo de POST /api/v1/traj según la guía (sección 2.1)."""
    return {
        "meteorologicalData": API_DATASET_NAMES[params.dataset],
        "latitude": params.latitude,
        "longitude": params.longitude,
        "levels": list(params.heights_m),
        "startDate": params.start_time.strftime("%Y-%m-%d"),
        "startHour": params.start_time.hour,
        "direction": params.direction,
        "duration": params.duration_hours,
        "motion": params.vertical_motion,
        "endpointInterval": params.endpoint_interval_minutes,
        "mode": "std",
        "verticalPlot": "agl",
        # Air Tracker lee el tdump directamente: pedir gráficos solo agrega
        # tiempo y un posible estado GRAPHICS_FAILED.
        "graphic": ["none"],
        "includeDiagnostics": False,
    }


def parse_daily_counts(data: dict[str, Any]) -> DailyCounts | None:
    counts = data.get("dailyCounts")
    if not isinstance(counts, dict):
        return None
    try:
        return DailyCounts(calls=int(counts["calls"]), limit=int(counts["limit"]))
    except (KeyError, TypeError, ValueError):
        return None


TDUMP_NAMES = ("tdump", "tdump.txt")


def extract_tdump(zip_bytes: bytes) -> str:
    """Extrae el archivo tdump del zip de resultados (guía, sección 2.3).

    La guía lo llama tdump, pero la API real lo entrega como tdump.txt (junto con
    CONTROL.txt, SETUP.txt, MESSAGE.txt y README.txt); se aceptan los dos nombres.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            names = [n for n in archive.namelist() if n.rsplit("/", 1)[-1].lower() in TDUMP_NAMES]
            if not names:
                found = ", ".join(archive.namelist()[:10]) or "vacío"
                raise HysplitClientError(
                    f"El zip de resultados no contiene el archivo tdump (contiene: {found})."
                )
            return archive.read(names[0]).decode("utf-8", errors="replace")
    except zipfile.BadZipFile as exc:
        raise HysplitClientError("La descarga de resultados no es un zip válido.") from exc
