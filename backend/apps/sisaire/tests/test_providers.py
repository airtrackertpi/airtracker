import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.sisaire.providers import (
    FixtureSisaireProvider,
    ScraperSisaireProvider,
    SisaireProviderError,
    get_sisaire_provider,
)
from apps.sisaire.services import validate_records


def test_sample_stations_are_valid_and_marked_as_examples():
    records = FixtureSisaireProvider().fetch_stations()

    assert len(records) >= 10
    assert validate_records(records) == records
    assert all(record.code.startswith("EJEMPLO-") for record in records)
    assert all("ejemplo" in record.name.lower() for record in records)


def test_unreadable_sample_file_raises(tmp_path):
    broken = tmp_path / "stations.json"
    broken.write_text("{no es json", encoding="utf-8")

    with pytest.raises(SisaireProviderError):
        FixtureSisaireProvider(broken).fetch_stations()


def test_record_without_coordinates_raises(tmp_path):
    path = tmp_path / "stations.json"
    path.write_text('{"stations": [{"code": "X", "name": "Sin ubicación"}]}', encoding="utf-8")

    with pytest.raises(SisaireProviderError, match="Registro 1"):
        FixtureSisaireProvider(path).fetch_stations()


def test_scraper_is_not_integrated_yet():
    with pytest.raises(SisaireProviderError):
        ScraperSisaireProvider().fetch_stations()


@pytest.mark.parametrize(
    ("mode", "expected"),
    [("fixture", FixtureSisaireProvider), ("scraper", ScraperSisaireProvider)],
)
def test_provider_is_selected_by_mode(settings, mode, expected):
    settings.SISAIRE_MODE = mode

    assert isinstance(get_sisaire_provider(), expected)


def test_unknown_mode_is_rejected(settings):
    settings.SISAIRE_MODE = "otro"

    with pytest.raises(ImproperlyConfigured):
        get_sisaire_provider()
