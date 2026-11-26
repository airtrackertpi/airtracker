import unicodedata
from datetime import datetime, time
from typing import BinaryIO

import openpyxl
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import geojson
from apps.hysplit.history import RunHistoryPagination, filter_runs, with_origin_place
from apps.hysplit.models import Run
from apps.hysplit.params import meteorology_kind
from apps.hysplit.quota import get_quota_status
from apps.hysplit.serializers import RunCreateSerializer, RunSerializer
from apps.hysplit.services import QuotaExceededError, request_run
from apps.hysplit.summary import node_divisions, run_summary
from apps.hysplit.throttles import RunCreateRateThrottle

# Columnas del Excel de carga masiva (una fila por corrida).
ROW_FIELDS = {
    "latitud": "latitude",
    "longitud": "longitude",
    "fecha": "start_date",
    "hora": "start_hour",
    "direccion": "direction",
    "duracion": "duration_hours",
    "dataset": "dataset",
}
ROW_HEIGHT_COLUMNS = ("altura_1", "altura_2", "altura_3")
# altura_2 y altura_3 son opcionales.
REQUIRED_HEADERS = frozenset(ROW_FIELDS) | {"altura_1"}


class MissingColumnsError(ValueError):
    """El archivo no trae alguna de las columnas obligatorias."""

    def __init__(self, columns: list[str]) -> None:
        super().__init__(", ".join(columns))
        self.columns = columns


class InvalidFileError(ValueError):
    """El archivo no se puede abrir como un Excel (.xlsx)."""


def normalize_header(header: object) -> str:
    """Encabezado en minúsculas y sin tildes: 'Dirección' y 'direccion' valen igual."""
    text = str(header).strip().lower()
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def coerce_cell(header: str, value: object) -> object:
    """Celda del Excel a lo que espera el validador, sin cambiar su sentido.

    Excel guarda las fechas y horas como celdas nativas (datetime y time), y es
    habitual que queden espacios de más; la dirección y el dataset se llevan a
    la forma que normalize_trajectory_params ya acepta.
    """
    if isinstance(value, str):
        value = value.strip()
    if header == "fecha" and isinstance(value, datetime):
        return value.date()
    if header == "hora" and isinstance(value, time):
        return value.hour  # la API solo acepta horas enteras
    if header == "direccion" and isinstance(value, str):
        return value.lower()
    if header == "dataset" and isinstance(value, str):
        return value.upper()
    return value


def rows_from_excel(file: BinaryIO) -> list[tuple[int, dict]]:
    """Filas del primer libro como (número de fila en el Excel, campos de RunCreateSerializer)."""
    try:
        workbook = openpyxl.load_workbook(file, read_only=True, data_only=True)
    except Exception as exc:
        raise InvalidFileError() from exc
    try:
        rows = workbook.active.iter_rows(values_only=True)
        # Un libro sin filas no trae encabezados: faltan todas las columnas.
        first = next(rows, None)
        if first is None:
            raise MissingColumnsError(sorted(REQUIRED_HEADERS))
        headers = [normalize_header(header) for header in first]
        missing = sorted(REQUIRED_HEADERS - set(headers))
        if missing:
            raise MissingColumnsError(missing)
        payloads = []
        # La fila 1 son los encabezados; la primera corrida va en la fila 2.
        for number, values in enumerate(rows, start=2):
            if all(value is None for value in values):
                continue  # filas vacías (por ejemplo, al final del archivo) se ignoran
            cells = dict(zip(headers, values, strict=False))
            payload = {
                field: coerce_cell(header, cells[header])
                for header, field in ROW_FIELDS.items()
            }
            payload["heights_m"] = [
                cells[h] for h in ROW_HEIGHT_COLUMNS if cells.get(h) is not None
            ]
            payloads.append((number, payload))
        return payloads
    finally:
        # En modo read_only openpyxl mantiene el archivo abierto hasta cerrarlo.
        workbook.close()


class RunListCreateView(generics.ListAPIView):
    """GET: histórico de corridas. POST: solicita una corrida (caché primero).

    Filtros del GET: start_from, start_to (AAAA-MM-DD, UTC), direction y place
    (municipio o departamento de origen). page_size permite pedir más filas.
    """

    serializer_class = RunSerializer
    pagination_class = RunHistoryPagination

    def get_queryset(self):
        return filter_runs(
            with_origin_place(Run.objects.all()), self.request.query_params
        )

    def get_throttles(self):
        if self.request.method == "POST":
            return [RunCreateRateThrottle()]
        return super().get_throttles()

    def post(self, request: Request) -> Response:
        params = RunCreateSerializer(data=request.data)
        params.is_valid(raise_exception=True)
        try:
            result = request_run(params.validated_data["params"])
        except QuotaExceededError as exc:
            return Response({"detail": str(exc)}, status=429)
        return Response(
            {
                "outcome": result.outcome,
                "message": result.message,
                "run": RunSerializer(result.run).data,
            },
            status=200 if result.outcome == "cache_hit" else 202,
        )


class RunBatchUploadView(APIView):
    """POST con un archivo de Excel (campo "file"): una corrida por fila.

    Todo o nada: valida todas las filas antes de crear la primera corrida; si
    alguna es inválida responde qué filas fallan y por qué, sin crear ninguna.
    Cada fila válida pasa por RunCreateSerializer y request_run (caché,
    deduplicación, cola), igual que una corrida individual.
    """

    def post(self, request: Request) -> Response:
        file = request.FILES.get("file")
        if file is None:
            return Response(
                {"detail": "Adjunta el archivo de Excel (.xlsx) en el campo file."},
                status=400,
            )
        try:
            rows = rows_from_excel(file)
        except MissingColumnsError as exc:
            return Response(
                {
                    "detail": f"Faltan las columnas obligatorias: {', '.join(exc.columns)}."
                },
                status=400,
            )
        except InvalidFileError:
            return Response(
                {
                    "detail": (
                        "El archivo no es un Excel (.xlsx) válido. Guarda las coordenadas "
                        "en ese formato y vuelve a cargarlo."
                    )
                },
                status=400,
            )
        max_rows = settings.HYSPLIT_BATCH_MAX_ROWS
        if len(rows) > max_rows:
            return Response(
                {
                    "detail": (
                        f"El archivo tiene {len(rows)} corridas y el máximo por carga es "
                        f"{max_rows}. Divide el archivo en varios más pequeños."
                    )
                },
                status=400,
            )
        if not rows:
            return Response(
                {
                    "detail": (
                        "El archivo no tiene corridas: agrega una fila por corrida "
                        "debajo de los encabezados."
                    )
                },
                status=400,
            )
        invalid = []
        valid = []
        for number, payload in rows:
            params = RunCreateSerializer(data=payload)
            if params.is_valid():
                valid.append(params.validated_data["params"])
            else:
                invalid.append({"row": number, "errors": params.errors})
        if invalid:
            return Response(
                {
                    "detail": "El archivo tiene filas inválidas; no se creó ninguna corrida.",
                    "rows": invalid,
                },
                status=400,
            )
        # Misma cuenta que una corrida individual: solo las llamadas fuera de la
        # reserva se pueden enviar hoy (criterio de can_submit en quota.py).
        quota = get_quota_status()
        available = max(0, quota.limit - quota.reserve - quota.used)
        if len(valid) > available:
            return Response(
                {
                    "detail": (
                        f"El archivo tiene {len(valid)} corridas y hoy caben {available} en "
                        f"la cuota diaria ({quota.used} de {quota.limit} usadas, con "
                        f"{quota.reserve} reservadas para corridas en curso). Sube un "
                        "archivo con menos filas o espera el reinicio de la cuota."
                    )
                },
                status=429,
            )
        # Una carrera puede agotar la cuota después de la pre-verificación (por
        # ejemplo, NOAA reporta más consumo del contado): se responde como el
        # endpoint individual. Las corridas ya creadas no se revierten.
        try:
            runs = [RunSerializer(request_run(params).run).data for params in valid]
        except QuotaExceededError as exc:
            return Response({"detail": str(exc)}, status=429)
        return Response({"runs": runs}, status=202)


class RunDetailView(generics.RetrieveAPIView):
    queryset = with_origin_place(Run.objects.all())
    serializer_class = RunSerializer


class RunTrajectoriesView(APIView):
    """Trayectorias (líneas) y nodos (puntos) de una corrida completada, en GeoJSON."""

    def get(self, request: Request, pk: int) -> Response:
        run = get_object_or_404(Run, pk=pk)
        if run.status != Run.Status.COMPLETED:
            return Response(
                {
                    "detail": "La corrida aún no tiene resultados.",
                    "status": run.status,
                    "status_display": run.get_status_display(),
                },
                status=409,
            )

        features = []
        divisions = node_divisions(run)
        for trajectory in run.trajectories.prefetch_related("points"):
            features.append(
                geojson.feature(
                    geojson.line_string(trajectory.path.coords),
                    {"kind": "trajectory", "height_m": trajectory.height_m},
                    feature_id=f"trajectory-{trajectory.pk}",
                )
            )
            features.extend(
                geojson.feature(
                    geojson.point(node.location.x, node.location.y),
                    {
                        "kind": "node",
                        "height_m": trajectory.height_m,
                        "sequence": node.sequence,
                        "timestamp": geojson.utc_iso(node.timestamp),
                        "age_hours": node.age_hours,
                        "altitude_m": round(node.altitude_m, 1),
                        "pressure_hpa": (
                            round(node.pressure_hpa, 1)
                            if node.pressure_hpa is not None
                            else None
                        ),
                        # Municipio y departamento del nodo (None fuera de Colombia).
                        "municipality": divisions.get(node.pk, {}).get("municipality"),
                        "department": divisions.get(node.pk, {}).get("department"),
                        "department_code": divisions.get(node.pk, {}).get(
                            "department_code"
                        ),
                    },
                    feature_id=f"node-{node.pk}",
                )
                for node in trajectory.points.all()
            )

        attribution = (
            "Trayectoria simulada (sin cálculo de HYSPLIT)"
            if run.simulated
            else "NOAA Air Resources Laboratory – HYSPLIT (READY)"
        )
        return Response(
            geojson.feature_collection(
                features,
                metadata={
                    "run_id": run.pk,
                    "dataset": run.dataset,
                    "meteorology": meteorology_kind(run.dataset),
                    "direction": run.direction,
                    "simulated": run.simulated,
                    "attribution": attribution,
                    "summary": run_summary(run),
                },
            )
        )


class QuotaView(APIView):
    """Consumo del día de la cuota de la READY Web API."""

    def get(self, request: Request) -> Response:
        now = timezone.now()
        quota = get_quota_status(now)
        return Response(
            {
                "limit": quota.limit,
                "used": quota.used,
                "remaining": quota.remaining,
                "reserve": quota.reserve,
                "reported_by_noaa": quota.reported_by_noaa,
                "can_submit": quota.can_submit,
                "simulated": quota.simulated,
                "day_start": geojson.utc_iso(quota.day_start),
                "resets_at": geojson.utc_iso(quota.resets_at),
            }
        )
