"""Clientes de mediciones: datos.gov.co y formulario del portal SISAIRE (sin red)."""

from datetime import date, datetime
from pathlib import Path

import pytest
import requests

from apps.sisaire.measurements import portal as portal_module
from apps.sisaire.measurements.base import MeasurementSourceError
from apps.sisaire.measurements.open_data import OpenDataClient
from apps.sisaire.measurements.portal import PortalClient, parse_portal_csv

# CSV real del portal (CAJICA - UMNG y CHIA - URBANO, PM2.5, 20 y 21 de octubre de 2026).
PORTAL_CSV = (Path(__file__).parent / "portal_samples" / "reporte_pm25.csv").read_text(
    encoding="utf-8"
)
STATIONS = {"31877": "CAJICA - UMNG", "31862": "CHIA - URBANO"}


# --- datos.gov.co -----------------------------------------------------------------


class FakeResponse:
    def __init__(self, payload=None, status=200, text=None, headers=None, content=b""):
        self.payload = payload
        self.status_code = status
        self.text = text if text is not None else ""
        self.headers = headers or {}
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Error")

    def json(self):
        if self.payload is None:
            raise ValueError("no es JSON")
        return self.payload


class FakeSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append(params)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def open_data_row(**overrides):
    row = {
        "estacion_id": "31877",
        "msfl_code": "PM2.5",
        "med_concentracion_estandar": "12.99",
        "med_fecha_inicio": "2025-12-02 23:00:00",
        "med_fecha_final": "2025-12-03 00:00:00",
        "sigla_unidad": "ug/m3",
    }
    row.update(overrides)
    return row


def test_open_data_builds_the_query_and_parses_rows():
    session = FakeSession(
        FakeResponse([open_data_row(), open_data_row(med_concentracion_estandar=None)])
    )
    client = OpenDataClient(url="https://datos.example/x.json", timeout=5, session=session)

    records = client.fetch(
        ["31877", "8219"], ["PM2.5", "PM10"], date(2025, 12, 1), date(2025, 12, 2)
    )

    where = session.calls[0]["$where"]
    assert "estacion_id in ('31877', '8219')" in where
    assert "msfl_code in ('PM2.5', 'PM10')" in where
    assert "med_fecha_inicio >= '2025-12-01 00:00:00'" in where
    assert "med_fecha_inicio < '2025-12-03 00:00:00'" in where
    # La fila sin valor se descarta.
    assert len(records) == 1
    record = records[0]
    assert (record.station_code, record.pollutant, record.value) == ("31877", "PM2.5", 12.99)
    assert record.start_local == datetime(2025, 12, 2, 23)
    assert record.unit == "µg/m³"


def test_open_data_pages_until_a_short_page(monkeypatch):
    monkeypatch.setattr("apps.sisaire.measurements.open_data.PAGE_SIZE", 2)
    session = FakeSession(
        FakeResponse([open_data_row(), open_data_row(med_fecha_inicio="2025-12-02 22:00:00")]),
        FakeResponse([open_data_row(med_fecha_inicio="2025-12-02 21:00:00")]),
    )
    client = OpenDataClient(url="https://datos.example/x.json", session=session)

    records = client.fetch(["31877"], ["PM2.5"], date(2025, 12, 2), date(2025, 12, 2))

    assert len(records) == 3
    assert [call["$offset"] for call in session.calls] == [0, 2]


def test_open_data_latest_day():
    session = FakeSession(FakeResponse([{"ultima": "2025-12-31T23:00:00.000"}]))

    assert OpenDataClient(url="https://x", session=session).latest_day() == date(2025, 12, 31)


@pytest.mark.parametrize(
    "response",
    [
        requests.ConnectionError("sin red"),
        FakeResponse(status=500),
        FakeResponse(payload=None),
        FakeResponse({"error": True, "message": "query error"}),
    ],
)
def test_open_data_errors_become_source_errors(response):
    client = OpenDataClient(url="https://x", session=FakeSession(response))

    with pytest.raises(MeasurementSourceError):
        client.fetch(["31877"], ["PM2.5"], date(2025, 1, 1), date(2025, 1, 1))


# --- Portal SISAIRE ---------------------------------------------------------------

PAGE = """
<form id="filtroForm" name="filtroForm" method="post"
      action="/ideam-sisaire-web/consultas.xhtml;jsessionid=ABC">
<input type="hidden" name="filtroForm" value="filtroForm" />
<select id="filtroForm:tipoSel_input" name="filtroForm:tipoSel_input">
<option value="3">Año (promedio)</option><option value="1">Hora</option></select>
<input id="filtroForm:estacionesSel:0" name="filtroForm:estacionesSel" type="checkbox" value="31877" data-escaped="false" /><label for="filtroForm:estacionesSel:0">CAJICA - UMNG</label>
<input id="filtroForm:estacionesSel:1" name="filtroForm:estacionesSel" type="checkbox" value="31862" data-escaped="false" /><label for="filtroForm:estacionesSel:1">CHIA - URBANO</label>
<input id="filtroForm:estacionesSel:2" name="filtroForm:estacionesSel" type="checkbox" value="99" data-escaped="false" /><label for="filtroForm:estacionesSel:2">&quot;CHIA - URBANO&quot;</label>
</form>
<input type="hidden" name="javax.faces.ViewState" value="vs-1" />
"""  # noqa: E501
VIEWSTATE = '<update id="j_id1:javax.faces.ViewState:0"><![CDATA[vs-2]]></update>'
OPTIONS = (
    '<partial-response><changes><update id="filtroForm:contaminanteSel"><![CDATA['
    '<option value="" selected="selected">Seleccione...</option>'
    '<option value="CO">CO</option><option value="PM2.5">PM2.5</option>'
    f"]]></update>{VIEWSTATE}</changes></partial-response>"
)
RESULTS = (
    '<partial-response><changes><update id="contenedorResultados"><![CDATA['
    '<form id="j_idt91:j_idt93:j_idt94"><a href="#" title="csv" onclick="mojarra.jsfcljs('
    "document.getElementById('j_idt91:j_idt93:j_idt94'),{'j_idt91:j_idt93:j_idt94:tablaCons:j_idt99'"
    ":'j_idt91:j_idt93:j_idt94:tablaCons:j_idt99'},'');return false\">"
    '<span class="fa fa-file-text-o"></span></a>'
    '<input name="j_idt91:j_idt93:j_idt94:tablaCons_columnOrder" value="" /></form>'
    '<script>PrimeFaces.cw("DataTable","tablaCons",{id:"j_idt91:j_idt93:j_idt94:tablaCons",'
    "paginator:{rows:10,rowCount:96,page:0}})</script>"
    f"]]></update>{VIEWSTATE}</changes></partial-response>"
)
NO_RESULTS = (
    '<partial-response><changes><update id="msgs-globales"><![CDATA[msgs:[{summary:"No se '
    'encontraron resultados para los filtros seleccionados"}]]]></update>'
    f"{VIEWSTATE}</changes></partial-response>"
)
ERROR = (
    "<partial-response><changes><eval><![CDATA[PF('growl').renderMessage({summary:'Ha ocurrido "
    "un error'});]]></eval></changes></partial-response>"
)


class FakePortal:
    """Responde como el portal según el paso del formulario."""

    def __init__(self, consult=RESULTS, csv_text=PORTAL_CSV, toggle=OPTIONS):
        self.consult = consult
        self.csv_text = csv_text
        self.toggle = toggle
        self.calls = []

    def __call__(self, session, method, path, **kwargs):
        data = kwargs.get("data") or {}
        source = data.get("javax.faces.source")
        self.calls.append((method, source, data))
        if method == "GET":
            return FakeResponse(text=PAGE)
        if source == "filtroForm:estacionesSel":
            return FakeResponse(text=self.toggle)
        if source == "filtroForm:contaminanteSel":
            return FakeResponse(text=f"<partial-response>{VIEWSTATE}</partial-response>")
        if source == "filtroForm:btnConsultar":
            return FakeResponse(text=self.consult)
        return FakeResponse(
            text=self.csv_text,
            headers={"Content-Type": "text/csv;charset=UTF-8"},
            content=self.csv_text.encode("utf-8"),
        )


@pytest.fixture
def fake_portal(monkeypatch):
    def install(**kwargs):
        portal = FakePortal(**kwargs)
        monkeypatch.setattr(
            portal_module.PortalSession,
            "_request",
            lambda self, method, path, **kw: portal(self, method, path, **kw),
        )
        return portal

    return install


def client() -> PortalClient:
    return PortalClient(base_url="https://portal.example", timeout=5, pause=0, batch_size=15)


def test_portal_follows_the_form_and_parses_the_csv(fake_portal):
    portal = fake_portal()

    records = client().fetch(
        ["31877", "31862"], ["PM2.5", "O3"], date(2026, 10, 20), date(2026, 10, 21)
    )

    # O3 no lo ofrece el portal para estas estaciones: no se consulta.
    assert len(records) == 96
    assert {record.station_code for record in records} == {"31877", "31862"}
    first = next(r for r in records if r.station_code == "31877")
    assert first.start_local == datetime(2026, 10, 21, 23) and first.value == 4.45
    steps = [source for method, source, _ in portal.calls if method == "POST"]
    assert steps == [
        "filtroForm:estacionesSel",
        "filtroForm:contaminanteSel",
        "filtroForm:btnConsultar",
        None,  # exportación a CSV
    ]
    consult = next(data for _, source, data in portal.calls if source == "filtroForm:btnConsultar")
    # El botón procesa todo el formulario; con solo el botón, el portal ignora las fechas.
    assert consult["javax.faces.partial.execute"] == "@all"
    assert consult["filtroForm:fechaIni_input"] == "2026-10-20"
    assert consult["filtroForm:tipoSel_input"] == "1"  # horario
    assert consult["filtroForm:estacionesSel"] == ["31877", "31862"]
    assert consult["javax.faces.ViewState"] == "vs-2"


def test_portal_query_without_results_returns_nothing(fake_portal):
    fake_portal(consult=NO_RESULTS)

    assert client().fetch(["31877"], ["PM2.5"], date(2026, 10, 20), date(2026, 10, 21)) == []


@pytest.mark.parametrize(
    "consult",
    [
        ERROR,
        "<partial-response><changes></changes></partial-response>",  # sin tabla ni mensaje
    ],
)
def test_portal_unexpected_answers_are_errors_not_empty_data(fake_portal, consult):
    fake_portal(consult=consult)

    with pytest.raises(MeasurementSourceError):
        client().fetch(["31877"], ["PM2.5"], date(2026, 10, 20), date(2026, 10, 21))


def test_portal_queries_stations_with_the_same_name_separately(fake_portal):
    chia_only = "\n".join(line for line in PORTAL_CSV.splitlines() if "CAJICA" not in line)
    portal = fake_portal(csv_text=chia_only)

    client().fetch(["31862", "99"], ["PM2.5"], date(2026, 10, 20), date(2026, 10, 21))

    selections = [
        data["filtroForm:estacionesSel"]
        for _, source, data in portal.calls
        if source == "filtroForm:estacionesSel"
    ]
    assert selections == [["31862"], ["99"]]


def test_portal_ignores_stations_it_does_not_list(fake_portal):
    portal = fake_portal()

    assert client().fetch(["123456"], ["PM2.5"], date(2026, 10, 20), date(2026, 10, 20)) == []
    assert [method for method, _, _ in portal.calls] == ["GET"]


def test_portal_csv_rejects_unknown_stations_and_changed_headers():
    with pytest.raises(MeasurementSourceError, match="desconocida"):
        parse_portal_csv(PORTAL_CSV, "PM2.5", {"31877": "CAJICA - UMNG"})
    with pytest.raises(MeasurementSourceError, match="formato"):
        parse_portal_csv('"Station","Start","End","PM2.5"\n', "PM2.5", STATIONS)


def test_portal_csv_skips_empty_values():
    text = (
        '"Estacion","Fecha inicial","Fecha final","PM2.5"\n'
        '"CHIA - URBANO","2026-10-20 00:00","2026-10-20 00:59",""\n'
    )

    assert parse_portal_csv(text, "PM2.5", STATIONS) == []
