"""Mediciones de las estaciones cercanas a una corrida: selección, fuentes, caché y salida."""

import io
import json
import zipfile
from datetime import UTC, date, datetime, timedelta
from unittest import mock
from xml.etree import ElementTree as ET

import pytest
from django.contrib.gis.geos import Point
from django.core.cache import cache

from apps.core.models import ApiLog
from apps.hysplit.services import request_run
from apps.hysplit.tests.helpers import make_params, run_to_completion
from apps.sisaire.measurements import services
from apps.sisaire.measurements.base import MeasurementRecord, MeasurementSourceError
from apps.sisaire.models import MeasurementCoverage, SisaireMeasurement, SisaireStation

pytestmark = pytest.mark.django_db

# La corrida de prueba es una retrotrayectoria de 24 h desde Bogotá que inicia el
# 2025-02-10 a las 18 UTC: cubre de 2025-02-09 18 UTC a 2025-02-10 18 UTC, es
# decir, los días locales 2025-02-09 y 2025-02-10.
DAYS = [date(2025, 2, 9), date(2025, 2, 10)]
NOW = datetime(2025, 3, 1, tzinfo=UTC)


def make_station(code, lat, lon, variables="PM10, PM2.5", **extra):
    return SisaireStation.objects.create(
        code=code,
        name=f"Estación {code}",
        location=Point(lon, lat, srid=4326),
        source="arcgis",
        variables=variables,
        **extra,
    )


@pytest.fixture
def run(mock_mode, enqueued, settings, tmp_path):
    settings.EXPORTS_ROOT = str(tmp_path / "exports")
    settings.SISAIRE_STATION_BUFFER_KM = 25
    run = request_run(make_params()).run
    run_to_completion(run.pk)
    run.refresh_from_db()
    return run


@pytest.fixture
def stations(run):
    near = make_station("8219", 4.6097, -74.0817)  # en el origen
    far = make_station("9025", 6.25, -75.57)  # Medellín, lejos de la trayectoria
    return near, far


class FakeClient:
    """Fuente de mediciones que devuelve una medición por hora en cada día pedido."""

    def __init__(self, latest=date(2025, 12, 31), error=None):
        self.latest = latest
        self.error = error
        self.calls = []

    def latest_day(self):
        return self.latest

    def fetch(self, codes, pollutants, first_day, last_day):
        self.calls.append((tuple(codes), tuple(pollutants), first_day, last_day))
        if self.error:
            raise self.error
        records = []
        day = first_day
        while day <= last_day:
            for hour in range(24):
                start = datetime(day.year, day.month, day.day, hour)
                for code in codes:
                    records.append(
                        MeasurementRecord(
                            code, "PM2.5", start, start + timedelta(minutes=59), 10.0
                        )
                    )
            day += timedelta(days=1)
        return records


# --- Selección -------------------------------------------------------------------


def test_only_stations_near_the_trajectory_are_selected(run, stations):
    near, _ = stations

    selected = services.nearby_stations(run)

    assert [item.station for item in selected] == [near]
    assert selected[0].distance_km < 1


def test_non_current_stations_are_ignored(run, stations):
    near, _ = stations
    near.is_current = False
    near.save()

    assert services.nearby_stations(run) == []


def test_window_follows_the_direction_and_stops_at_now(run):
    start, end = services.run_window(run, NOW)
    assert (start, end) == (run.start_time - timedelta(hours=24), run.start_time)
    assert services.window_days(start, end) == DAYS

    run.direction = "forward"
    start, end = services.run_window(run, run.start_time + timedelta(hours=5))
    assert (start, end) == (run.start_time, run.start_time + timedelta(hours=5))


def test_pollutants_follow_what_the_station_measures(settings):
    settings.SISAIRE_POLLUTANTS = ("PM10", "PM2.5", "O3")
    station = SisaireStation(variables="PM10, T10, PM2.5")
    assert services.station_pollutants(station) == ["PM10", "PM2.5"]
    assert services.station_pollutants(SisaireStation(variables="")) == ["PM10", "PM2.5", "O3"]
    assert services.station_pollutants(SisaireStation(variables="T10")) == []


# --- Descarga, fuentes y caché ---------------------------------------------------


def test_closed_years_come_from_open_data_and_are_not_requested_twice(run, stations):
    open_data, portal = FakeClient(), FakeClient()

    stored = services.ensure_run_measurements(run, open_data, portal, now=NOW)
    again = services.ensure_run_measurements(run, open_data, portal, now=NOW)

    assert stored == 48 and again == 0
    assert open_data.calls == [(("8219",), ("PM10", "PM2.5"), DAYS[0], DAYS[1])]
    assert portal.calls == []
    assert SisaireMeasurement.objects.filter(source="open_data").count() == 48
    assert MeasurementCoverage.objects.count() == 2
    # Horas guardadas en UTC: las 00:00 locales son las 05:00 UTC.
    first = SisaireMeasurement.objects.order_by("start_time").first()
    assert first.start_time == datetime(2025, 2, 9, 5, tzinfo=UTC)
    log = ApiLog.objects.get(operation="measurements_open_data")
    assert log.run == run and log.success


def test_days_after_the_last_published_day_come_from_the_portal(run, stations):
    open_data, portal = FakeClient(latest=DAYS[0]), FakeClient()

    services.ensure_run_measurements(run, open_data, portal, now=NOW)

    assert [call[2:] for call in open_data.calls] == [(DAYS[0], DAYS[0])]
    assert [call[2:] for call in portal.calls] == [(DAYS[1], DAYS[1])]
    sources = dict(MeasurementCoverage.objects.values_list("day", "source"))
    assert sources == {DAYS[0]: "open_data", DAYS[1]: "portal"}


def test_recent_portal_days_are_refreshed(run, stations, settings):
    settings.SISAIRE_RECENT_DAYS = 3
    settings.SISAIRE_RECENT_CACHE_HOURS = 6
    open_data, portal = FakeClient(latest=date(2024, 12, 31)), FakeClient()
    just_after = run.start_time + timedelta(hours=1)

    services.ensure_run_measurements(run, open_data, portal, now=just_after)
    services.ensure_run_measurements(run, open_data, portal, now=just_after + timedelta(hours=1))
    services.ensure_run_measurements(run, open_data, portal, now=just_after + timedelta(hours=7))

    # Segunda llamada: aún vigente. Tercera: más de 6 h, se vuelve a consultar.
    assert len(portal.calls) == 2


def test_days_without_data_are_also_remembered(run, stations):
    empty = FakeClient()
    empty.fetch = lambda *args: empty.calls.append(args) or []

    services.ensure_run_measurements(run, empty, FakeClient(), now=NOW)
    services.ensure_run_measurements(run, empty, FakeClient(), now=NOW)

    assert len(empty.calls) == 1
    assert services.measurement_status(run, NOW).state == "complete"


def test_only_one_portal_download_at_a_time(run, stations):
    cache.add(services.PORTAL_LOCK_KEY, "otra", timeout=60)

    with pytest.raises(services.PortalBusyError):
        services.ensure_run_measurements(run, FakeClient(latest=None), FakeClient(), now=NOW)


# --- Estado y tarea --------------------------------------------------------------


def test_request_enqueues_once_and_reports_loading(
    run, stations, django_capture_on_commit_callbacks
):
    with (
        mock.patch("apps.sisaire.tasks.fetch_run_measurements_task.delay") as delay,
        django_capture_on_commit_callbacks(execute=True),
    ):
        first = services.request_run_measurements(run)
        second = services.request_run_measurements(run)

    assert first.state == second.state == "loading"
    delay.assert_called_once_with(run.pk, 25.0)


def test_failed_download_is_reported_and_can_be_retried(run, stations, monkeypatch):
    error = MeasurementSourceError("portal caído")
    monkeypatch.setattr(services, "OpenDataClient", lambda: FakeClient(error=error))
    cache.add(services.RUN_LOCK_KEY.format(run.pk), True)

    assert services.run_fetch_task(run.pk) == "error"

    status = services.measurement_status(run)
    assert status.state == "error" and "portal caído" in status.error
    assert cache.get(services.RUN_LOCK_KEY.format(run.pk)) is None


def test_no_nearby_stations_means_nothing_to_download(run):
    assert services.measurement_status(run).state == "complete"


# --- API y exportación -----------------------------------------------------------


@pytest.fixture
def measured_run(run, stations):
    services.ensure_run_measurements(run, FakeClient(), FakeClient(), now=NOW)
    return run


def test_api_returns_nearby_stations_with_hourly_series(client, measured_run):
    response = client.get(f"/api/runs/{measured_run.pk}/stations/")

    assert response.status_code == 200
    body = response.json()
    assert body["metadata"]["status"] == "complete"
    assert body["metadata"]["window_start"] == "2025-02-09T18:00:00Z"
    (feature,) = body["features"]
    props = feature["properties"]
    assert props["code"] == "8219" and props["distance_km"] < 1
    series = props["series"]["PM2.5"]
    # Solo las horas dentro del periodo de la corrida (25 horas, extremos incluidos).
    assert len(series["values"]) == 25
    assert series["values"][0] == ["2025-02-09T18:00:00Z", 10.0]
    assert series["unit"] == "µg/m³" and series["sources"] == ["open_data"]


def test_api_uses_the_requested_radius(client, measured_run, django_capture_on_commit_callbacks):
    # Estación a unos 11 km al norte del origen (fuera de 5 km, dentro de 25 km).
    make_station("7001", 4.71, -74.0817)
    url = f"/api/runs/{measured_run.pk}/stations/"

    with (
        mock.patch("apps.sisaire.tasks.fetch_run_measurements_task.delay") as delay,
        django_capture_on_commit_callbacks(execute=True),
    ):
        small = client.get(url, {"buffer_km": 5}).json()
        large = client.get(url, {"buffer_km": 25}).json()

    assert small["metadata"]["buffer_km"] == 5
    assert [f["properties"]["code"] for f in small["features"]] == ["8219"]
    assert small["metadata"]["status"] == "complete"
    assert large["metadata"]["buffer_km"] == 25
    assert [f["properties"]["code"] for f in large["features"]] == ["8219", "7001"]
    # La estación nueva no tiene mediciones: se encola su descarga con el radio pedido.
    assert large["metadata"]["status"] == "loading"
    delay.assert_called_once_with(measured_run.pk, 25.0)


def test_api_rejects_runs_without_results(client, mock_mode, enqueued):
    run = request_run(make_params()).run

    assert client.get(f"/api/runs/{run.pk}/stations/").status_code == 409


def test_shapefile_includes_stations_and_measurement_table(client, measured_run, tmp_path):
    response = client.get(f"/api/runs/{measured_run.pk}/export/shp/")
    archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
    names = set(archive.namelist())

    assert {"estaciones.shp", "estaciones.dbf", "mediciones.dbf", "mediciones.csv"} <= names
    rows = archive.read("mediciones.csv").decode("utf-8").splitlines()
    assert rows[0] == (
        "corrida,id_est,codigo,contamin,ini_utc,fin_utc,ini_local,valor,unidad,fuente"
    )
    assert len(rows) == 26
    assert rows[1].startswith(
        f"{measured_run.pk},{measured_run.pk}-8219,8219,PM2.5,2025-02-09T18:00:00Z,2025-02-09T18:59:00Z,"
        "2025-02-09T13:00:00-05:00,10.0,µg/m³,datos.gov.co"
    )
    readme = archive.read("LEAME.txt").decode("utf-8")
    assert "Mediciones completas" in readme
    assert "no implica relación causal" in readme

    from django.contrib.gis.gdal import DataSource

    archive.extractall(tmp_path)
    layer = DataSource(str(tmp_path / "estaciones.shp"))[0]
    assert len(layer) == 1 and layer[0].get("codigo") == "8219"
    assert layer[0].get("n_medic") == 25


def test_geojson_and_kmz_include_stations(client, measured_run):
    response = client.get(f"/api/runs/{measured_run.pk}/export/geojson/")
    collection = json.loads(b"".join(response.streaming_content))
    assert len(collection["mediciones"]) == 25
    assert [
        f["properties"]["codigo"] for f in collection["features"] if "codigo" in f["properties"]
    ] == ["8219"]

    response = client.get(f"/api/runs/{measured_run.pk}/export/kmz/")
    kml = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))).read("doc.kml")
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    folders = ET.fromstring(kml).findall("k:Document/k:Folder", ns)
    assert [f.find("k:name", ns).text for f in folders][-1] == "Estaciones SISAIRE"
    (station,) = folders[-1].findall("k:Placemark", ns)
    # El globo lleva la tabla horaria (HTML escapado dentro del KML, como lo espera Google Earth).
    assert "<td>10.0</td>" in station.find("k:description", ns).text


def test_export_is_regenerated_when_measurements_change(client, measured_run):
    url = f"/api/runs/{measured_run.pk}/export/geojson/"
    first = json.loads(b"".join(client.get(url).streaming_content))
    # Un valor corregido (como al refrescar el portal) cambia el archivo aunque no cambie
    # la cantidad de mediciones.
    SisaireMeasurement.objects.update(value=99.0)
    second = json.loads(b"".join(client.get(url).streaming_content))

    assert {row["valor"] for row in first["mediciones"]} == {10.0}
    assert {row["valor"] for row in second["mediciones"]} == {99.0}


def test_combined_export_keeps_stations_per_run(client, measured_run, mock_mode, enqueued):
    other = request_run(make_params(direction="forward")).run
    run_to_completion(other.pk)

    response = client.get(f"/api/runs/export/geojson/?ids={measured_run.pk},{other.pk}")

    collection = json.loads(response.content)
    stations = [f["properties"] for f in collection["features"] if "codigo" in f["properties"]]
    ids = {s["id_est"] for s in stations}
    assert f"{measured_run.pk}-8219" in ids
    rows = collection["mediciones"]
    assert rows and {row["id_est"] for row in rows} <= ids
