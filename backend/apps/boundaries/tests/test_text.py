import pytest

from apps.boundaries.text import normalize_name


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("BOGOTÁ, D.C.", "bogota dc"),
        ("San José del Guaviare", "san jose del guaviare"),
        ("NARIÑO", "narino"),
        ("  Medellín  ANTIOQUIA ", "medellin antioquia"),
        (
            "ARCHIPIÉLAGO DE SAN ANDRÉS, PROVIDENCIA Y SANTA CATALINA",
            "archipielago de san andres providencia y santa catalina",
        ),
    ],
)
def test_normalize_name(text, expected):
    assert normalize_name(text) == expected
