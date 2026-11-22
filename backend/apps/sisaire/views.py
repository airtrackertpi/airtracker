from django.contrib.gis.geos import Polygon
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import geojson
from apps.core.buffers import buffer_from_request
from apps.core.geo import BBox
from apps.hysplit.models import Run
from apps.sisaire.measurements.services import (
    measurements_payload,
    request_run_measurements,
    run_measurements,
)
from apps.sisaire.models import SisaireStation
from apps.sisaire.services import last_successful_sync


class StationListView(APIView):
    """Estaciones SISAIRE de la última carga válida, en GeoJSON."""

    def get(self, request: Request) -> Response:
        stations = SisaireStation.objects.filter(is_current=True)
        bbox_param = request.query_params.get("bbox")
        if bbox_param:
            try:
                bbox = BBox.parse(bbox_param)
            except ValueError as exc:
                raise ValidationError({"bbox": [str(exc)]}) from exc
            area = Polygon.from_bbox(bbox.as_tuple())
            area.srid = 4326
            stations = stations.filter(location__intersects=area)

        features = [
            geojson.feature(
                geojson.point(station.location.x, station.location.y),
                {
                    "code": station.code,
                    "name": station.name,
                    "municipality": station.municipality,
                    "municipality_code": station.municipality_code,
                    "department": station.department,
                    "status": station.status,
                    "station_type": station.station_type,
                    "variables": station.variables,
                    "network": station.network,
                    "detail_url": station.detail_url,
                    "last_updated": geojson.utc_iso(station.last_updated),
                    "source": station.source,
                },
                feature_id=station.pk,
            )
            for station in stations
        ]
        is_example = any(f["properties"]["source"] == "fixture" for f in features)
        return Response(
            geojson.feature_collection(
                features,
                metadata={
                    "count": len(features),
                    "is_example_data": is_example,
                    "last_sync": geojson.utc_iso(last_successful_sync()),
                    "attribution": "SISAIRE – IDEAM",
                },
            )
        )


class RunStationsView(APIView):
    """Estaciones cercanas a una corrida con sus mediciones horarias del periodo.

    ?buffer_km= fija el radio (por defecto SISAIRE_STATION_BUFFER_KM). Si faltan
    mediciones, encola su descarga y responde con lo disponible y el
    estado ("loading"); el cliente vuelve a consultar hasta "complete" o "error".
    """

    def get(self, request: Request, pk: int) -> Response:
        run = get_object_or_404(Run, pk=pk)
        if run.status != Run.Status.COMPLETED:
            return Response({"detail": "La corrida aún no tiene resultados."}, status=409)
        buffer_km = buffer_from_request(request)
        request_run_measurements(run, buffer_km)
        return Response(measurements_payload(run_measurements(run, buffer_km=buffer_km)))
