from pathlib import Path

from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.buffers import buffer_from_request
from apps.exports.services import (
    CONTENT_TYPES,
    EXPORT_FORMATS,
    ExportError,
    combined_export_filename,
    export_filename,
    generate_combined_export,
    get_or_create_export,
)
from apps.hysplit.models import Run
from apps.sisaire.measurements.services import request_run_measurements


def _radii(request: Request) -> dict[str, float | None]:
    """Radios elegidos en la interfaz (?stations_km= y ?hotspots_km=); None: por defecto."""
    return {
        "stations_km": buffer_from_request(request, "stations_km"),
        "hotspots_km": buffer_from_request(request, "hotspots_km"),
    }


class RunExportView(APIView):
    """Descarga de una corrida completada en Shapefile (zip), KMZ o GeoJSON."""

    def get(self, request: Request, pk: int, fmt: str):
        if fmt not in EXPORT_FORMATS:
            return _unsupported_format()
        run = get_object_or_404(Run, pk=pk)
        if run.status != Run.Status.COMPLETED:
            return Response({"detail": "La corrida aún no tiene resultados."}, status=409)
        radii = _radii(request)
        # Si faltan mediciones, se encolan; el archivo incluye las disponibles y lo indica.
        request_run_measurements(run, radii["stations_km"])
        try:
            export = get_or_create_export(run, fmt, **radii)
        except ExportError as exc:
            return Response({"detail": f"No fue posible generar el archivo. {exc}"}, status=500)
        return FileResponse(
            open(Path(settings.EXPORTS_ROOT) / export.file_path, "rb"),  # noqa: SIM115
            as_attachment=True,
            filename=export_filename(run, fmt),
            content_type=CONTENT_TYPES[fmt],
        )


def _unsupported_format() -> Response:
    return Response(
        {"detail": f"Formato no soportado. Opciones: {', '.join(EXPORT_FORMATS)}."}, status=404
    )


class CombinedExportView(APIView):
    """Varias corridas completadas en un solo archivo: /api/runs/export/<fmt>/?ids=3,6,8."""

    def get(self, request: Request, fmt: str):
        if fmt not in EXPORT_FORMATS:
            return _unsupported_format()
        raw = request.query_params.get("ids", "")
        try:
            ids = list(dict.fromkeys(int(part) for part in raw.split(",") if part.strip()))
        except ValueError:
            return Response({"detail": "ids debe ser una lista de números de corrida."}, 400)
        if len(ids) < 2:
            return Response({"detail": "Elija al menos dos corridas."}, status=400)
        if len(ids) > settings.EXPORT_MAX_RUNS:
            return Response(
                {"detail": f"Se pueden combinar hasta {settings.EXPORT_MAX_RUNS} corridas."},
                status=400,
            )
        found = Run.objects.in_bulk(ids)
        missing = [i for i in ids if i not in found]
        if missing:
            return Response(
                {"detail": f"No existen las corridas: {', '.join(map(str, missing))}."},
                status=404,
            )
        runs = [found[i] for i in ids]
        pending = [run.pk for run in runs if run.status != Run.Status.COMPLETED]
        if pending:
            return Response(
                {"detail": f"Corridas aún sin resultados: {', '.join(map(str, pending))}."},
                status=409,
            )
        radii = _radii(request)
        for run in runs:
            request_run_measurements(run, radii["stations_km"])
        try:
            content = generate_combined_export(runs, fmt, **radii)
        except ExportError as exc:
            return Response({"detail": f"No fue posible generar el archivo. {exc}"}, status=500)
        filename = combined_export_filename(runs, fmt, timezone.now())
        response = HttpResponse(content, content_type=CONTENT_TYPES[fmt])
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
