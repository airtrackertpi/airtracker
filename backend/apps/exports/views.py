from pathlib import Path

from django.conf import settings
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.exports.services import (
    CONTENT_TYPES,
    EXPORT_FORMATS,
    ExportError,
    export_filename,
    get_or_create_export,
)
from apps.hysplit.models import Run
from apps.sisaire.measurements.services import request_run_measurements


class RunExportView(APIView):
    """Descarga de una corrida completada en Shapefile (zip), KMZ o GeoJSON."""

    def get(self, request: Request, pk: int, fmt: str):
        if fmt not in EXPORT_FORMATS:
            return Response(
                {"detail": f"Formato no soportado. Opciones: {', '.join(EXPORT_FORMATS)}."},
                status=404,
            )
        run = get_object_or_404(Run, pk=pk)
        if run.status != Run.Status.COMPLETED:
            return Response({"detail": "La corrida aún no tiene resultados."}, status=409)
        # Si faltan mediciones, se encolan; el archivo incluye las disponibles y lo indica.
        request_run_measurements(run)
        try:
            export = get_or_create_export(run, fmt)
        except ExportError as exc:
            return Response({"detail": f"No fue posible generar el archivo. {exc}"}, status=500)
        return FileResponse(
            open(Path(settings.EXPORTS_ROOT) / export.file_path, "rb"),  # noqa: SIM115
            as_attachment=True,
            filename=export_filename(run, fmt),
            content_type=CONTENT_TYPES[fmt],
        )
