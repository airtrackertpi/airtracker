from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar


@dataclass(frozen=True)
class StationRecord:
    """Estación tal como la entrega un proveedor, antes de validarla y guardarla."""

    code: str
    name: str
    municipality: str
    department: str
    status: str
    latitude: float
    longitude: float
    last_updated: datetime | None


class SisaireProviderError(Exception):
    """El proveedor no pudo entregar las estaciones."""


class SisaireProvider(ABC):
    """Fuente de estaciones SISAIRE. La lógica de negocio solo conoce esta interfaz."""

    mode: ClassVar[str]
    simulated: ClassVar[bool]

    @abstractmethod
    def fetch_stations(self) -> list[StationRecord]:
        """Devuelve todas las estaciones disponibles o lanza SisaireProviderError."""
