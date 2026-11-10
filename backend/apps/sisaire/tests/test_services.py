from datetime import UTC, datetime

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.core.models import ApiLog
from apps.sisaire.models import SisaireStation
from apps.sisaire.providers import SisaireProvider, SisaireProviderError, StationRecord
from apps.sisaire.services import StationValidationError, sync_stations


def make_record(code="EST-1", lat=4.6, lon=-74.08, name="Estación 1") -> StationRecord:
    return StationRecord(
        code=code,
        name=name,
        municipality="Bogotá, D.C.",
        department="Bogotá, D.C.",
        status="Activa",
        latitude=lat,
        longitude=lon,
        last_updated=datetime(2026, 10, 1, tzinfo=UTC),
    )


class StubProvider(SisaireProvider):
    mode = "fixture"
    simulated = True

    def __init__(self, records=None, error=None):
        self.records = records or []
        self.error = error

    def fetch_stations(self):
        if self.error:
            raise self.error
        return self.records


@pytest.mark.django_db
def test_sync_loads_stations_and_audits():
    result = sync_stations(StubProvider([make_record(), make_record("EST-2", 6.2, -75.5)]))

    assert result.loaded == 2
    assert SisaireStation.objects.filter(is_current=True).count() == 2
    log = ApiLog.objects.get(service=ApiLog.Service.SISAIRE)
    assert log.success and log.simulated


@pytest.mark.django_db
def test_sync_saves_layer_attributes():
    record = StationRecord(
        code="31877",
        name="CAJICA - UMNG",
        municipality="CAJICÁ",
        department="CUNDINAMARCA",
        status="",
        latitude=4.9237,
        longitude=-74.0533,
        last_updated=None,
        municipality_code="25126",
        station_type="Fija",
        variables="PM10, PM2.5",
        network="SISAIRE - CAR",
        detail_url="https://sisaire.ideam.gov.co/ideam-sisaire-web/ficha_tecnica_estacion.xhtml?id=31877",
    )

    sync_stations(StubProvider([record]))

    station = SisaireStation.objects.get(code="31877")
    assert (station.municipality_code, station.station_type, station.network) == (
        "25126",
        "Fija",
        "SISAIRE - CAR",
    )
    assert station.variables == "PM10, PM2.5"
    assert station.detail_url.endswith("id=31877")


@pytest.mark.django_db
def test_station_missing_from_new_load_is_no_longer_current():
    sync_stations(StubProvider([make_record("EST-1"), make_record("EST-2")]))

    sync_stations(StubProvider([make_record("EST-1", name="Nombre corregido")]))

    assert list(SisaireStation.objects.filter(is_current=True).values_list("code", "name")) == [
        ("EST-1", "Nombre corregido")
    ]
    assert SisaireStation.objects.get(code="EST-2").is_current is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("provider", "error"),
    [
        (StubProvider(error=SisaireProviderError("portal caído")), SisaireProviderError),
        (StubProvider([make_record(), make_record()]), StationValidationError),  # código repetido
        (StubProvider([make_record(lat=-74.08, lon=4.6)]), StationValidationError),  # invertidas
        (StubProvider([]), StationValidationError),
    ],
)
def test_failed_sync_keeps_last_valid_load(provider, error):
    sync_stations(StubProvider([make_record("EST-1"), make_record("EST-2")]))

    with pytest.raises(error):
        sync_stations(provider)

    assert SisaireStation.objects.filter(is_current=True).count() == 2
    assert ApiLog.objects.filter(service=ApiLog.Service.SISAIRE, success=False).count() == 1


@pytest.mark.django_db
def test_command_loads_sample_stations_and_skips_when_not_empty(settings):
    settings.SISAIRE_MODE = "fixture"

    call_command("sync_stations")
    loaded = SisaireStation.objects.count()
    call_command("sync_stations", "--if-empty")

    assert loaded >= 10
    assert ApiLog.objects.filter(service=ApiLog.Service.SISAIRE).count() == 1


@pytest.mark.django_db
def test_command_if_empty_loads_when_the_source_changes(settings, monkeypatch):
    settings.SISAIRE_MODE = "fixture"
    call_command("sync_stations")

    class ArcgisStub(StubProvider):
        mode = "arcgis"
        simulated = False

    monkeypatch.setattr(
        "apps.sisaire.management.commands.sync_stations.get_sisaire_provider",
        lambda: ArcgisStub([make_record("31877")]),
    )
    call_command("sync_stations", "--if-empty")

    current = SisaireStation.objects.filter(is_current=True)
    assert list(current.values_list("code", "source")) == [("31877", "arcgis")]


@pytest.mark.django_db
def test_command_reports_failure(monkeypatch):
    monkeypatch.setattr(
        "apps.sisaire.management.commands.sync_stations.get_sisaire_provider",
        lambda: StubProvider(error=SisaireProviderError("capa caída")),
    )

    with pytest.raises(CommandError, match="última carga válida"):
        call_command("sync_stations")
