"""Carga masiva de corridas desde un archivo de Excel (.xlsx): POST /api/runs/upload/.

Una fila por corrida, con las columnas: latitud, longitud, fecha (AAAA-MM-DD),
hora (0-23), direccion (forward/backward), duracion (h), altura_1 (obligatoria),
altura_2 y altura_3 (opcionales) y dataset.
"""

import io

import openpyxl
import pytest

from apps.hysplit.models import Run

URL = "/api/runs/upload/"

HEADERS = [
    "latitud",
    "longitud",
    "fecha",
    "hora",
    "direccion",
    "duracion",
    "altura_1",
    "altura_2",
    "altura_3",
    "dataset",
]


def row(**overrides) -> list:
    values = {
        "latitud": 4.6097,
        "longitud": -74.0817,
        "fecha": "2025-02-10",
        "hora": 18,
        "direccion": "backward",
        "duracion": 24,
        "altura_1": 500,
        "altura_2": 1500,
        "altura_3": None,
        "dataset": "GDAS1",
    }
    values.update(overrides)
    return [values[header] for header in HEADERS]


def excel_file(rows, headers=None) -> io.BytesIO:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(headers or HEADERS)
    for values in rows:
        sheet.append(values)
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    buffer.name = "corridas.xlsx"
    return buffer


def upload(client, rows, headers=None):
    return client.post(URL, {"file": excel_file(rows, headers)}, format="multipart")


@pytest.mark.django_db
def test_upload_valid_file_creates_all_runs(
    client, mock_mode, enqueued, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        response = upload(client, [row(), row(latitud=2.3, longitud=-76.4, altura_2=None)])

    assert response.status_code == 202
    body = response.json()
    assert len(body["runs"]) == 2
    assert all(run["status"] == "queued" for run in body["runs"])
    assert Run.objects.count() == 2
    assert enqueued.submit.call_count == 2

    history = client.get("/api/runs/")
    assert history.json()["count"] == 2
    assert {run["id"] for run in body["runs"]} <= {
        item["id"] for item in history.json()["results"]
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("bad_row", "field"),
    [
        (row(latitud=95), "latitude"),  # valor fuera de rango
        (row(latitud=None), "latitude"),  # celda vacía en columna obligatoria
        (row(fecha="10/02/2025"), "start_date"),  # fecha mal formateada
    ],
)
def test_upload_invalid_rows_abort_file_and_report_rows(
    client, mock_mode, enqueued, bad_row, field
):
    response = upload(client, [row(), bad_row])

    assert response.status_code == 400
    body = response.json()
    assert "filas inválidas" in body["detail"]
    assert len(body["rows"]) == 1
    assert body["rows"][0]["row"] == 3  # número de fila del Excel (1 = encabezados)
    assert field in body["rows"][0]["errors"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_empty_workbook_is_rejected(client, mock_mode, enqueued):
    workbook = openpyxl.Workbook()
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    buffer.name = "corridas.xlsx"

    response = client.post(URL, {"file": buffer}, format="multipart")

    assert response.status_code == 400
    assert "columnas" in response.json()["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_without_file_field_is_rejected(client, mock_mode, enqueued):
    response = client.post(URL, {}, format="multipart")

    assert response.status_code == 400
    assert "Excel (.xlsx)" in response.json()["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_non_xlsx_file_is_rejected(client, mock_mode, enqueued):
    file = io.BytesIO(b"latitud,longitud\n4.6,-74.1")
    file.name = "corridas.csv"

    response = client.post(URL, {"file": file}, format="multipart")

    assert response.status_code == 400
    assert "Excel (.xlsx)" in response.json()["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_over_max_rows_is_rejected(client, mock_mode, enqueued):
    mock_mode.HYSPLIT_BATCH_MAX_ROWS = 2

    response = upload(client, [row(), row(), row()])

    assert response.status_code == 400
    body = response.json()
    assert "3 corridas" in body["detail"]
    assert "máximo por carga es 2" in body["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_exceeding_quota_rejects_file_with_remaining_count(client, mock_mode, enqueued):
    # Límite 32 con 30 reservadas para corridas en curso: hoy caben 2 corridas nuevas.
    mock_mode.HYSPLIT_DAILY_LIMIT = 32

    response = upload(client, [row(), row(), row()])

    assert response.status_code == 429
    body = response.json()
    assert "3 corridas" in body["detail"]
    assert "caben 2" in body["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_quota_exhausted_mid_file_returns_429(
    client, mock_mode, enqueued, monkeypatch, django_capture_on_commit_callbacks
):
    # La pre-verificación pasa (2 filas, cupo para 2), pero la cuota se agota
    # antes de crear: NOAA reporta más consumo del contado entre ambas cosas.
    mock_mode.HYSPLIT_DAILY_LIMIT = 32
    from apps.hysplit import services
    from apps.hysplit.quota import QuotaStatus, quota_day_bounds

    def exhausted_quota(now):
        start, end = quota_day_bounds(now)
        return QuotaStatus(
            limit=32,
            reserve=30,
            used=32,
            reported_by_noaa=None,
            day_start=start,
            resets_at=end,
            simulated=True,
        )

    monkeypatch.setattr(services, "get_quota_status", exhausted_quota)

    with django_capture_on_commit_callbacks(execute=True):
        response = upload(client, [row(), row(latitud=2.3, longitud=-76.4, altura_2=None)])

    assert response.status_code == 429
    assert "límite diario" in response.json()["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_accepts_native_date_time_cells_and_trims_strings(
    client, mock_mode, enqueued, django_capture_on_commit_callbacks
):
    # Lo que Excel guarda cuando el técnico escribe una fecha, una hora o pega
    # valores con espacios: celdas nativas (datetime/time) y strings con borde.
    from datetime import datetime, time

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(HEADERS)
    sheet.append(
        [
            4.6097,
            -74.0817,
            datetime(2025, 2, 10),
            time(18, 0),
            " backward ",
            24,
            500,
            None,
            None,
            " gdas1 ",
        ]
    )
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    buffer.name = "corridas.xlsx"

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(URL, {"file": buffer}, format="multipart")

    assert response.status_code == 202
    run = response.json()["runs"][0]
    assert run["direction"] == "backward"
    assert run["dataset"] == "GDAS1"
    assert run["start_time"] == "2025-02-10T18:00:00Z"
    assert Run.objects.count() == 1


@pytest.mark.django_db
def test_upload_workbook_without_rows_is_rejected(client, mock_mode, enqueued):
    response = upload(client, [])

    assert response.status_code == 400
    assert "no tiene corridas" in response.json()["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_missing_column_is_rejected(client, mock_mode, enqueued):
    headers = [h for h in HEADERS if h != "dataset"]

    response = upload(client, [row()], headers=headers)

    assert response.status_code == 400
    assert "dataset" in response.json()["detail"]
    assert Run.objects.count() == 0


@pytest.mark.django_db
def test_upload_accepts_headers_with_accents(
    client, mock_mode, enqueued, django_capture_on_commit_callbacks
):
    accented = [h for h in HEADERS]
    accented[HEADERS.index("direccion")] = "dirección"
    accented[HEADERS.index("duracion")] = "duración"

    with django_capture_on_commit_callbacks(execute=True):
        response = upload(client, [row()], headers=accented)

    assert response.status_code == 202
    assert Run.objects.count() == 1


@pytest.mark.django_db
def test_upload_optional_height_columns_can_be_absent(
    client, mock_mode, enqueued, django_capture_on_commit_callbacks
):
    headers = [h for h in HEADERS if h not in ("altura_2", "altura_3")]
    values = [4.6097, -74.0817, "2025-02-10", 18, "backward", 24, 500, "GDAS1"]

    with django_capture_on_commit_callbacks(execute=True):
        response = upload(client, [values], headers=headers)

    assert response.status_code == 202
    assert Run.objects.count() == 1


@pytest.mark.django_db
def test_upload_skips_empty_rows(client, mock_mode, enqueued, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        response = upload(client, [row(), [None] * len(HEADERS), [None] * len(HEADERS)])

    assert response.status_code == 202
    assert Run.objects.count() == 1
