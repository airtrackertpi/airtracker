import json
from datetime import datetime
from pathlib import Path

from apps.sisaire.providers.base import SisaireProvider, SisaireProviderError, StationRecord

DEFAULT_SAMPLE_PATH = Path(__file__).resolve().parent.parent / "sample_data" / "stations.json"


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class FixtureSisaireProvider(SisaireProvider):
    """Estaciones de ejemplo leídas de un archivo JSON, para pruebas o trabajo sin red."""

    mode = "fixture"
    simulated = True

    def __init__(self, path: Path = DEFAULT_SAMPLE_PATH) -> None:
        self.path = path

    def fetch_stations(self) -> list[StationRecord]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SisaireProviderError(f"No se pudo leer {self.path.name}: {exc}") from exc

        records = []
        for index, item in enumerate(data.get("stations", []), start=1):
            try:
                records.append(
                    StationRecord(
                        code=str(item["code"]).strip(),
                        name=str(item["name"]).strip(),
                        municipality=str(item.get("municipality", "")).strip(),
                        department=str(item.get("department", "")).strip(),
                        status=str(item.get("status", "")).strip(),
                        latitude=float(item["latitude"]),
                        longitude=float(item["longitude"]),
                        last_updated=_parse_datetime(item.get("last_updated")),
                        station_type=str(item.get("station_type", "")).strip(),
                        variables=str(item.get("variables", "")).strip(),
                    )
                )
            except (KeyError, ValueError, TypeError) as exc:
                raise SisaireProviderError(
                    f"Registro {index} inválido en {self.path.name}: {exc}"
                ) from exc
        return records
