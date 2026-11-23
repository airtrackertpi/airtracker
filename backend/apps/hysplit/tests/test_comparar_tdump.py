from datetime import UTC, datetime

import pytest
from django.contrib.gis.geos import Point
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.hysplit.management.commands.comparar_tdump import comparar, extraer_puntos
from apps.hysplit.models import Run

# Filas de tdump compactas: el lector separa por espacios, igual que en el archivo real.
FILA_API = "1 1 26 11 10 12 0 0 0.0 4.7000 -74.2200 500.0 730.5"
FILA_WEB = "1 1 26 11 10 12 0 0 0.0 4.7200 -74.2190 498.0 730.9"
FILA_WEB_OTRA_HORA = "1 1 26 11 10 13 0 0 1.0 4.7030 -74.2195 497.0 731.2"


def filas(texto: str) -> dict:
    puntos, _ = extraer_puntos(texto)
    return puntos


def test_extraer_puntos_lee_nodos_e_ignora_cabecera():
    puntos = filas("       1     1\n      GDAS  26  11  8  0  0\n" + FILA_API)

    assert puntos == {(1, "11-10 12:00"): (4.7, -74.22, 500.0, 730.5, 0.0)}


def test_corridas_identicas_coinciden_a_2_decimales():
    resumen, solo_a, solo_b = comparar(filas(FILA_API), filas(FILA_API))

    assert solo_a == [] and solo_b == []
    assert resumen[0]["nodos"] == 1
    assert resumen[0]["deltas"] == [0.0, 0.0, 0.0, 0.0]
    assert resumen[0]["exactos"] == 1


def test_diferencias_se_miden_como_delta_maximo():
    resumen, *_ = comparar(filas(FILA_API), filas(FILA_WEB))

    # Valores esperados a mano: dlat |4.7000-4.7200|, dlon |-74.2200+74.2190|, etc.
    assert resumen[0]["deltas"] == pytest.approx([0.02, 0.001, 2.0, 0.4])
    assert resumen[0]["exactos"] == 0
    assert resumen[0]["peor"] == (1, "11-10 12:00")


def test_puntos_sin_contraparte_se_excluyen_y_se_reportan():
    resumen, solo_a, solo_b = comparar(filas(FILA_API), filas(FILA_WEB_OTRA_HORA))

    assert solo_a == [(1, "11-10 12:00")]
    assert solo_b == [(1, "11-10 13:00")]
    assert resumen == []


@pytest.mark.django_db
def test_comando_falla_si_no_hay_nodos_comparables(tmp_path):
    run = Run.objects.create(
        cache_key="validacion-prueba",
        location=Point(-75.2, 8.0),
        start_time=datetime(2026, 11, 10, 9, tzinfo=UTC),
        direction="forward",
        duration_hours=24,
        heights_m=[500],
        dataset="GDAS1",
        simulated=False,
        tdump=FILA_API,
    )
    archivo = tmp_path / "tdump_ready.txt"
    archivo.write_text(FILA_WEB_OTRA_HORA)

    with pytest.raises(CommandError, match="No hubo nodos comparables"):
        call_command("comparar_tdump", run.pk, str(archivo))
