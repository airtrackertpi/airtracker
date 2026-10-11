import pytest

from apps.boundaries.tests.helpers import make_division

pytestmark = pytest.mark.django_db


@pytest.fixture
def divisions():
    antioquia = make_division("05", "ANTIOQUIA", (-77.0, 5.5, -74.0, 8.0))
    santander = make_division("68", "SANTANDER", (-74.0, 6.0, -72.5, 8.0))
    bogota_dep = make_division("11", "BOGOTÁ, D.C.", (-74.3, 4.4, -73.9, 4.9))
    make_division("05615", "RIONEGRO", (-75.5, 6.1, -75.3, 6.2), antioquia)
    make_division("68615", "RIONEGRO", (-73.3, 7.2, -73.1, 7.4), santander)
    make_division("05001", "MEDELLÍN", (-75.7, 6.2, -75.5, 6.4), antioquia)
    make_division("11001", "BOGOTÁ, D.C.", (-74.3, 4.4, -73.9, 4.9), bogota_dep)


def search(client, q):
    return client.get("/api/municipalities/", {"q": q})


def test_search_ignores_accents_and_case(client, divisions):
    response = search(client, "bogota")

    assert response.status_code == 200
    (result,) = response.json()["results"]
    assert result["name"] == "BOGOTÁ, D.C."
    assert result["dane_code"] == "11001"
    assert result["latitude"] == pytest.approx(4.65)
    assert result["longitude"] == pytest.approx(-74.1)


def test_search_matches_department_to_disambiguate(client, divisions):
    both = [r["dane_code"] for r in search(client, "rionegro").json()["results"]]
    antioquia = [r["dane_code"] for r in search(client, "rionegro antioquia").json()["results"]]

    assert sorted(both) == ["05615", "68615"]
    assert antioquia == ["05615"]


def test_names_starting_with_query_come_first(client, divisions):
    results = [r["name"] for r in search(client, "me").json()["results"]]

    assert results[0] == "MEDELLÍN"


def test_departments_are_not_returned(client, divisions):
    results = search(client, "antioquia").json()["results"]

    assert {r["name"] for r in results} == {"RIONEGRO", "MEDELLÍN"}
    assert all(r["department"] == "ANTIOQUIA" for r in results)


def test_short_query_is_rejected(client, divisions):
    assert search(client, "b").status_code == 400


def test_municipality_at_point(client, divisions):
    inside = client.get("/api/municipalities/at/", {"lat": 6.3, "lon": -75.6})
    outside = client.get("/api/municipalities/at/", {"lat": 40.0, "lon": -3.7})

    assert inside.json()["municipality"]["name"] == "MEDELLÍN"
    assert inside.json()["municipality"]["department"] == "ANTIOQUIA"
    assert outside.json() == {"municipality": None}


def test_municipality_at_validates_coordinates(client, divisions):
    response = client.get("/api/municipalities/at/", {"lat": 95, "lon": -74})

    assert response.status_code == 400
