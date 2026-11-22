from django.shortcuts import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import geojson
from apps.core.buffers import buffer_from_request
from apps.firms.client import FirmsError, FirmsNotConfiguredError
from apps.firms.runs import run_hotspots, run_hotspots_payload
from apps.firms.serializers import HotspotQuerySerializer
from apps.firms.services import HotspotQuery, ensure_hotspots, query_hotspots
from apps.hysplit.models import Run


class HotspotListView(APIView):
    """Puntos de calor FIRMS de un área y un rango de fechas, en GeoJSON."""

    def get(self, request: Request) -> Response:
        params = HotspotQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        query = HotspotQuery(**params.validated_data)

        try:
            summary = ensure_hotspots(query)
        except FirmsNotConfiguredError:
            return Response(
                {"detail": "FIRMS no está configurado: falta FIRMS_MAP_KEY en el archivo .env."},
                status=503,
            )
        except FirmsError as exc:
            return Response({"detail": f"No fue posible consultar FIRMS. {exc}"}, status=502)

        features, truncated = query_hotspots(query)
        return Response(
            geojson.feature_collection(
                features,
                metadata={
                    "bbox": str(query.bbox),
                    "start": query.start.isoformat(),
                    "end": query.end.isoformat(),
                    "sources": query.sources,
                    "count": len(features),
                    "truncated": truncated,
                    "downloaded_blocks": summary.downloaded_blocks,
                    "cached_blocks": summary.cached_blocks,
                    "warnings": summary.failed_blocks,
                    "attribution": "NASA FIRMS (Fire Information for Resource Management System)",
                },
            )
        )


class RunHotspotsView(APIView):
    """Puntos de calor FIRMS cercanos a una corrida, en sus horas.

    ?buffer_km= fija el radio (por defecto FIRMS_RUN_BUFFER_KM). Si FIRMS falla,
    responde 200 con las detecciones disponibles y el error en metadata.error, como
    la exportación.
    """

    def get(self, request: Request, pk: int) -> Response:
        run = get_object_or_404(Run, pk=pk)
        if run.status != Run.Status.COMPLETED:
            return Response({"detail": "La corrida aún no tiene resultados."}, status=409)
        buffer_km = buffer_from_request(request)
        return Response(run_hotspots_payload(run, run_hotspots(run, buffer_km=buffer_km)))
