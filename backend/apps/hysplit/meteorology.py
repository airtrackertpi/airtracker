"""Archivos meteorológicos con que HYSPLIT calculó una corrida.

La READY Web API no deja elegir el archivo: lo escoge NOAA según la fecha y la
duración. Pero HYSPLIT declara en el encabezado del tdump cada archivo que leyó
(modelo y fecha de inicio) y, en cada nodo, con cuál lo calculó. Con eso se
informa el archivo usado, con el mismo nombre que muestra la web de HYSPLIT.

GDAS1 se publica en archivos semanales gdas1.<mes><año>.w<n>: w1 empieza el
día 1, w2 el 8, w3 el 15, w4 el 22 y w5 el 29 (hasta fin de mes). Para las
semanas recientes que NOAA aún no ha publicado como archivo semanal se usa
current7days (los mismos análisis GDAS, en un archivo de los últimos 7 días).
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from apps.core import geojson
from apps.hysplit.models import Run
from apps.hysplit.tdump import MetGrid, Tdump, TdumpParseError, parse_tdump

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
GDAS1_WEEK_START_DAYS = (1, 8, 15, 22, 29)
# Margen tras el fin de la semana para que NOAA publique su archivo semanal. Antes
# de eso, la corrida pudo usar current7days.
WEEKLY_PUBLICATION_MARGIN = timedelta(days=2)


@dataclass(frozen=True)
class MetFile:
    model: str
    start: datetime
    nodes: int  # nodos (de todas las alturas) calculados con este archivo
    name: str | None = None  # archivo semanal GDAS1 (gdas1.feb25.w3), si aplica
    maybe_current7days: bool = False

    @property
    def label(self) -> str:
        if self.name:
            return f"{self.name} (o current7days)" if self.maybe_current7days else self.name
        return f"{self.model} desde {self.start:%Y-%m-%d %H} UTC"


def _next_week_start(start: datetime) -> datetime:
    if start.day == GDAS1_WEEK_START_DAYS[-1]:
        month_start = start.replace(day=1)
        return (month_start + timedelta(days=32)).replace(day=1)
    return start + timedelta(days=7)


def gdas1_file_name(grid: MetGrid) -> str | None:
    """Nombre del archivo semanal GDAS1 si el inicio coincide con una semana."""
    if not grid.model.upper().startswith("GDAS"):
        return None
    start = grid.start
    if start.hour != 0 or start.minute != 0 or start.day not in GDAS1_WEEK_START_DAYS:
        return None
    week = GDAS1_WEEK_START_DAYS.index(start.day) + 1
    return f"gdas1.{MONTHS[start.month - 1]}{start.year % 100:02d}.w{week}"


def met_files(tdump: Tdump, computed_at: datetime | None = None) -> list[MetFile]:
    """Archivos que HYSPLIT usó en algún nodo, en orden cronológico."""
    used = Counter(point.grid for t in tdump.trajectories for point in t.points)
    files = []
    for index, grid in enumerate(tdump.met_grids, start=1):
        if not used.get(index):
            continue
        name = gdas1_file_name(grid)
        recent = bool(
            name
            and computed_at
            and computed_at < _next_week_start(grid.start) + WEEKLY_PUBLICATION_MARGIN
        )
        files.append(MetFile(grid.model, grid.start, used[index], name, recent))
    return sorted(files, key=lambda item: item.start)


def run_met_files(run: Run) -> list[MetFile]:
    if not run.tdump:
        return []
    try:
        tdump = parse_tdump(run.tdump)
    except TdumpParseError:
        return []
    return met_files(tdump, run.completed_at or run.created_at)


def met_files_label(files: list[MetFile]) -> str:
    return "; ".join(item.label for item in files)


def met_files_payload(files: list[MetFile]) -> list[dict]:
    return [
        {
            "label": item.label,
            "name": item.name,
            "model": item.model,
            "start": geojson.utc_iso(item.start),
            "nodes": item.nodes,
            "maybe_current7days": item.maybe_current7days,
        }
        for item in files
    ]
