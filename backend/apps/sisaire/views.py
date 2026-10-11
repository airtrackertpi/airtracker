from django.contrib.gis.geos import Polygon
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import geojson
from apps.core.geo import BBox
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
                    "department": station.department,
                    "status": station.status,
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
