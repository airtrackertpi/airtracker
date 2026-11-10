"""Mediciones del año en curso desde el formulario de consultas del portal SISAIRE.

El portal no tiene API (el IDEAM confirmó que no hay otra vía para el año en
curso). El formulario es JSF/PrimeFaces y se reproduce con peticiones HTTP,
sin navegador, en el mismo orden que lo hace la página:

1. GET de consultas.xhtml (sesión, ViewState y lista de estaciones).
2. Selección de estaciones (evento AJAX toggleSelect): el portal responde con
   los contaminantes que miden.
3. Por contaminante: selección (valueChange), consulta horaria (btnConsultar)
   y exportación a CSV (POST normal del formulario de resultados).

Verificado el 2026-11-09 contra datos.gov.co: mismos valores hora a hora.
Si el portal cambia, los selectores están en este módulo y las pruebas usan
respuestas reales guardadas en tests/portal_samples/.
"""

import csv
import io
import re
import time
from datetime import date, datetime
from html import unescape

import requests
from django.conf import settings

from apps.sisaire.measurements.base import MeasurementRecord, MeasurementSourceError

USER_AGENT = "AirTracker/1.0 (geovisor IDEAM)"
PAGE_PATH = "/ideam-sisaire-web/consultas.xhtml"
FORM = "filtroForm"
HOURLY_REPORT = "1"  # Opciones del portal: 1 = Hora, 2 = Día (promedio), 3 = Año (promedio).
POLLUTANT_RENDER = f"{FORM}:labelFIniLimite {FORM}:labelFFinLimite msgs-globales"
STATION_RENDER = f"{FORM}:contaminanteSel {POLLUTANT_RENDER}"
CSV_DATETIME = "%Y-%m-%d %H:%M"

_VIEWSTATE_RE = (
    re.compile(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"'),
    re.compile(r'<update id="[^"]*javax\.faces\.ViewState[^"]*"><!\[CDATA\[(.*?)\]\]>'),
)
_STATION_RE = re.compile(
    rf'name="{FORM}:estacionesSel" type="checkbox" value="(\d+)"[^>]*/>'
    rf'<label for="{FORM}:estacionesSel:\d+">([^<]*)</label>'
)
_OPTION_RE = re.compile(r'<option value="([^"]+)"[^>]*>([^<]*)</option>')
_CSV_LINK_RE = re.compile(
    r"mojarra\.jsfcljs\(document\.getElementById\('([^']+)'\),\{'([^']+)':'[^']+'\},''\);"
    r"return false\">\s*<span[^>]*fa-file-text-o"
)
_ROW_COUNT_RE = re.compile(r'PrimeFaces\.cw\("DataTable","tablaCons",\{[^;]*?rowCount:(\d+)')
_PORTAL_ERROR = "Ha ocurrido un error"
_NO_RESULTS = "No se encontraron resultados para los filtros seleccionados"


def _clean_label(label: str) -> str:
    """Nombre de estación comparable entre la lista del portal y el CSV."""
    return " ".join(unescape(label).strip().strip('"').upper().split())


class PortalSession:
    """Una sesión del formulario: estaciones fijas y consultas por contaminante."""

    def __init__(self, base_url: str, timeout: int, pause: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.pause = pause
        self.http = requests.Session()
        self.http.headers["User-Agent"] = USER_AGENT
        self.viewstate = ""
        self.action = PAGE_PATH
        self.fields: dict[str, str | list[str]] = {}
        self.stations: dict[str, str] = {}  # código → nombre en el portal

    # --- HTTP -------------------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        try:
            response = self.http.request(
                method, self.base_url + path, timeout=self.timeout, **kwargs
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise MeasurementSourceError(f"No se pudo consultar el portal SISAIRE: {exc}") from exc
        finally:
            if self.pause:
                time.sleep(self.pause)  # Ritmo moderado con el portal.
        return response

    def _update_viewstate(self, text: str) -> None:
        for pattern in _VIEWSTATE_RE:
            match = pattern.search(text)
            if match:
                self.viewstate = unescape(match.group(1))
                return

    def _ajax(
        self, source: str, render: str, event: str | None = None, execute: str | None = None
    ) -> str:
        data: dict[str, str | list[str]] = {
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": source,
            "javax.faces.partial.execute": execute or source,
            "javax.faces.partial.render": render,
            FORM: FORM,
            **self.fields,
            "javax.faces.ViewState": self.viewstate,
        }
        if event:
            data["javax.faces.behavior.event"] = event
            data["javax.faces.partial.event"] = event
        text = self._request(
            "POST",
            self.action,
            data=data,
            headers={"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"},
        ).text
        if _PORTAL_ERROR in text:
            raise MeasurementSourceError(f"El portal SISAIRE respondió con un error ({source}).")
        self._update_viewstate(text)
        return text

    # --- Pasos del formulario ---------------------------------------------------

    def open(self) -> None:
        text = self._request("GET", PAGE_PATH).text
        form_start = text.find(f'<form id="{FORM}"')
        if form_start < 0:
            raise MeasurementSourceError("El portal SISAIRE cambió: no se encontró el formulario.")
        form = text[form_start : text.find("</form>", form_start)]
        action = re.search(r'action="([^"]+)"', form)
        self.action = unescape(action.group(1)) if action else PAGE_PATH
        self._update_viewstate(text)
        if not self.viewstate:
            raise MeasurementSourceError("El portal SISAIRE cambió: no se encontró el ViewState.")
        # Valores por defecto de los campos, como los envía el navegador.
        self.fields = {}
        for name in re.findall(
            rf'<input[^>]*type="(?:text|hidden)"[^>]*name="({FORM}:[^"]+)"', form
        ):
            self.fields[name] = ""
        for name, body in re.findall(
            rf'<select[^>]*name="({FORM}:[^"]+)"[^>]*>(.*?)</select>', form, re.S
        ):
            selected = re.search(r'<option value="([^"]*)" selected', body)
            self.fields[name] = selected.group(1) if selected else ""
        self.stations = {code: unescape(label) for code, label in _STATION_RE.findall(form)}
        if not self.stations:
            raise MeasurementSourceError(
                "El portal SISAIRE cambió: no se encontró la lista de estaciones."
            )

    def select_stations(self, codes: list[str]) -> list[str]:
        """Selecciona las estaciones y devuelve los contaminantes que ofrece el portal."""
        self.fields[f"{FORM}:estacionesSel"] = codes
        text = self._ajax(f"{FORM}:estacionesSel", STATION_RENDER, event="toggleSelect")
        return [value for value, _ in _OPTION_RE.findall(text)]

    def query_csv(self, pollutant: str, first_day: date, last_day: date) -> str | None:
        """CSV horario del contaminante en las estaciones seleccionadas, o None si no hay datos."""
        self.fields[f"{FORM}:contaminanteSel_input"] = pollutant
        self._ajax(f"{FORM}:contaminanteSel", POLLUTANT_RENDER, event="valueChange")
        self.fields.update(
            {
                f"{FORM}:fechaIni_input": first_day.isoformat(),
                f"{FORM}:fechaFin_input": last_day.isoformat(),
                f"{FORM}:tipoSel_input": HOURLY_REPORT,
            }
        )
        consult = f"{FORM}:btnConsultar"
        self.fields[consult] = consult
        try:
            # El botón procesa todo el formulario (process="@all" de PrimeFaces):
            # con solo el botón, el portal ignora fechas y tipo y no responde datos.
            text = self._ajax(consult, "contenedorResultados msgs-globales", execute="@all")
        finally:
            self.fields.pop(consult, None)
        if _NO_RESULTS in text:
            return None  # Consulta válida sin mediciones en el periodo.
        rows = _ROW_COUNT_RE.search(text)
        if rows is None:
            # Sin tabla de resultados: el portal cambió o no procesó la consulta.
            # No se interpreta como "sin datos" para no ocultar el problema.
            raise MeasurementSourceError(
                f"El portal SISAIRE no devolvió la tabla de resultados ({pollutant})."
            )
        if int(rows.group(1)) == 0:
            return None  # Consulta válida sin mediciones en el periodo.
        link = _CSV_LINK_RE.search(text)
        if not link:
            raise MeasurementSourceError("El portal SISAIRE cambió: no se encontró el enlace CSV.")
        form_id, param = link.groups()
        data = {form_id: form_id, param: param, "javax.faces.ViewState": self.viewstate}
        for name in re.findall(rf'name="({re.escape(form_id)}:[^"]*)"', text):
            data.setdefault(name, "")
        response = self._request("POST", PAGE_PATH, data=data)
        if "csv" not in response.headers.get("Content-Type", ""):
            raise MeasurementSourceError("El portal SISAIRE no entregó el CSV de la consulta.")
        return response.content.decode("utf-8-sig")


def parse_portal_csv(
    text: str, pollutant: str, station_names: dict[str, str]
) -> list[MeasurementRecord]:
    """Convierte el CSV del portal. Las estaciones vienen por nombre, no por código."""
    by_name = {_clean_label(name): code for code, name in station_names.items()}
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header or len(header) < 4 or header[0].strip() != "Estacion":
        raise MeasurementSourceError(f"El CSV del portal SISAIRE cambió de formato: {header}")
    records = []
    for row in reader:
        if len(row) < 4 or not row[3].strip():
            continue
        code = by_name.get(_clean_label(row[0]))
        if code is None:
            raise MeasurementSourceError(f"Estación desconocida en el CSV del portal: {row[0]!r}")
        try:
            start = datetime.strptime(row[1].strip(), CSV_DATETIME)
            end = datetime.strptime(row[2].strip(), CSV_DATETIME) if row[2].strip() else None
            value = float(row[3])
        except ValueError as exc:
            raise MeasurementSourceError(f"Fila inválida en el CSV del portal: {row}") from exc
        records.append(MeasurementRecord(code, pollutant, start, end, value))
    return records


class PortalClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout: int | None = None,
        pause: float | None = None,
        batch_size: int | None = None,
    ) -> None:
        self.base_url = base_url or settings.SISAIRE_PORTAL_URL
        self.timeout = timeout or settings.SISAIRE_TIMEOUT_SECONDS
        self.pause = settings.SISAIRE_PORTAL_PAUSE_SECONDS if pause is None else pause
        self.batch_size = batch_size or settings.SISAIRE_PORTAL_BATCH_SIZE
        self.requests_made = 0

    def _session(self) -> PortalSession:
        return PortalSession(self.base_url, self.timeout, self.pause)

    def fetch(
        self, station_codes: list[str], pollutants: list[str], first_day: date, last_day: date
    ) -> list[MeasurementRecord]:
        records: list[MeasurementRecord] = []
        for start in range(0, len(station_codes), self.batch_size):
            batch = station_codes[start : start + self.batch_size]
            records.extend(self._fetch_batch(batch, pollutants, first_day, last_day))
        return records

    def _fetch_batch(
        self, codes: list[str], pollutants: list[str], first_day: date, last_day: date
    ) -> list[MeasurementRecord]:
        session = self._session()
        session.open()
        known = [code for code in codes if code in session.stations]
        names = {code: session.stations[code] for code in known}
        # El CSV identifica las estaciones por nombre: dos con el mismo nombre en
        # una consulta serían ambiguas, así que la segunda se consulta aparte.
        seen: dict[str, str] = {}
        unique, repeated = [], []
        for code in known:
            key = _clean_label(names[code])
            (repeated if key in seen else unique).append(code)
            seen.setdefault(key, code)
        records: list[MeasurementRecord] = []
        if unique:
            offered = session.select_stations(unique)
            for pollutant in pollutants:
                if pollutant not in offered:
                    continue  # Ninguna estación del grupo mide este contaminante.
                text = session.query_csv(pollutant, first_day, last_day)
                if text:
                    unique_names = {code: names[code] for code in unique}
                    records.extend(parse_portal_csv(text, pollutant, unique_names))
        if repeated:
            for code in repeated:
                records.extend(self._fetch_batch([code], pollutants, first_day, last_day))
        return records
