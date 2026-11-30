"""Plantilla de Excel para la carga masiva: GET /api/runs/upload/template/.

La primera hoja trae los mismos encabezados que acepta el cargador y una segunda
hoja explica cada campo; llenarla y cargarla debe ser igual que preparar el
archivo a mano.
"""

import io

import openpyxl
import pytest
from openpyxl.utils import get_column_letter

from apps.hysplit.models import Run

TEMPLATE_URL = "/api/runs/upload/template/"
UPLOAD_URL = "/api/runs/upload/"

# El orden de las constantes del cargador (ROW_FIELDS + alturas).
EXPECTED_HEADERS = [
    "latitud",
    "longitud",
    "fecha",
    "hora",
    "direccion",
    "duracion",
    "dataset",
    "altura_1",
    "altura_2",
    "altura_3",
]


def downloaded_workbook(client) -> openpyxl.Workbook:
    response = client.get(TEMPLATE_URL)
    return openpyxl.load_workbook(io.BytesIO(response.content))


def test_download_returns_xlsx_attachment(client):
    response = client.get(TEMPLATE_URL)

    assert response.status_code == 200
    assert (
        response["Content-Type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert (
        response["Content-Disposition"] == 'attachment; filename="formato-corridas.xlsx"'
    )


def test_first_sheet_has_exact_loader_headers(client):
    sheet = downloaded_workbook(client).active

    first_row = next(sheet.iter_rows(values_only=True))
    assert list(first_row) == EXPECTED_HEADERS
    # Sin fila de ejemplo: se cargaría por descuido. (Las celdas con formato
    # Texto cuentan como filas aunque estén vacías.)
    assert all(
        cell is None
        for row in sheet.iter_rows(min_row=2, values_only=True)
        for cell in row
    )


def guide_rows(client):
    guide = downloaded_workbook(client).worksheets[1]
    return [tuple(cell for cell in row) for row in guide.iter_rows(values_only=True)]


def row_text(row) -> str:
    return " ".join(str(cell) for cell in row if cell is not None)


def test_guide_sheet_documents_each_field(client):
    rows = guide_rows(client)

    # Un renglón por cada columna de la primera hoja, nombrado en la primera celda.
    documented = {row[0]: row for row in rows[1:]}  # la fila 1 son los títulos
    assert set(documented) == set(EXPECTED_HEADERS)

    # Formato y valores válidos:
    assert "AAAA-MM-DD" in row_text(documented["fecha"])
    assert "forward" in row_text(documented["direccion"])
    assert "backward" in row_text(documented["direccion"])
    assert "GDAS1" in row_text(documented["dataset"])
    assert "GFS" in row_text(documented["dataset"])

    # Obligatoria: sí para las columnas requeridas, no para las alturas extra.
    assert documented["latitud"][-1] == "Sí"
    assert documented["altura_1"][-1] == "Sí"
    assert documented["altura_2"][-1] == "No"
    assert documented["altura_3"][-1] == "No"


@pytest.mark.django_db
def test_filled_template_is_accepted_by_batch_upload(
    client, mock_mode, enqueued, django_capture_on_commit_callbacks
):
    # El flujo del técnico: descargar la plantilla, llenar corridas debajo de
    # los encabezados que ya trae, guardar y cargarla por la vía de siempre.
    response = client.get(TEMPLATE_URL)
    workbook = openpyxl.load_workbook(io.BytesIO(response.content))
    sheet = workbook.active
    sheet.append(
        [4.6097, -74.0817, "2025-02-10", 18, "backward", 24, "GDAS1", 500, 1500, None]
    )
    sheet.append(
        [2.3, -76.4, "2025-02-11", 6, "forward", 48, "GDAS1", 500, None, None]
    )
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    buffer.name = "formato-corridas.xlsx"

    with django_capture_on_commit_callbacks(execute=True):
        upload = client.post(UPLOAD_URL, {"file": buffer}, format="multipart")

    assert upload.status_code == 202
    assert len(upload.json()["runs"]) == 2
    assert Run.objects.count() == 2
    assert enqueued.submit.call_count == 2


@pytest.mark.django_db
def test_filled_template_with_typed_text_is_accepted(
    client, mock_mode, enqueued, django_capture_on_commit_callbacks
):
    # Con formato Texto, Excel guarda lo escrito como cadenas (fechas, horas y
    # números incluidos): el cargador las acepta igual.
    response = client.get(TEMPLATE_URL)
    workbook = openpyxl.load_workbook(io.BytesIO(response.content))
    workbook.active.append(
        [
            "4.6097",
            "-74.0817",
            "2025-02-10",
            "18",
            "backward",
            "24",
            "GDAS1",
            "500",
            None,
            None,
        ]
    )
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    buffer.name = "formato-corridas.xlsx"

    with django_capture_on_commit_callbacks(execute=True):
        upload = client.post(UPLOAD_URL, {"file": buffer}, format="multipart")

    assert upload.status_code == 202
    assert Run.objects.count() == 1


def template_column(header) -> str:
    return get_column_letter(EXPECTED_HEADERS.index(header) + 1)


def test_dropdowns_limit_direction_and_dataset_values(client):
    sheet = downloaded_workbook(client).active

    rules = sheet.data_validations.dataValidation

    direction = next(rule for rule in rules if "forward" in rule.formula1)
    dataset = next(rule for rule in rules if "GDAS1" in rule.formula1)
    assert direction.formula1 == '"forward,backward"'
    assert dataset.formula1 == '"GDAS1,GFS,GFS0P25"'
    assert str(direction.sqref).startswith(f"{template_column('direccion')}2:")
    assert str(dataset.sqref).startswith(f"{template_column('dataset')}2:")


def test_data_cells_have_text_format(client):
    sheet = downloaded_workbook(client).active

    # Formato Texto (@) en el área de datos: lo que el técnico escribe queda
    # literal, sin que Excel lo convierta en fecha o número por su cuenta.
    assert sheet["A2"].number_format == "@"
    assert sheet["C5"].number_format == "@"
    last_column = template_column(EXPECTED_HEADERS[-1])
    assert sheet[f"{last_column}2"].number_format == "@"
    assert sheet[f"{last_column}1000"].number_format == "@"
    assert sheet["A1"].number_format != "@"  # los encabezados quedan normales


def test_fecha_column_is_wide_enough_for_iso_dates(client):
    # La celda guarda texto ("2025-02-10"): si la columna queda angosta, no se
    # ve completo y parece mal escrito.
    sheet = downloaded_workbook(client).active

    assert sheet.column_dimensions[template_column("fecha")].width >= 12
