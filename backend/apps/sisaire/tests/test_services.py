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
def test_command_reports_failure(settings):
    settings.SISAIRE_MODE = "scraper"

    with pytest.raises(CommandError, match="última carga válida"):
        call_command("sync_stations")
