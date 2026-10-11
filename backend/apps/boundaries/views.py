from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.boundaries.services import (
    MIN_QUERY_LENGTH,
    division_payload,
    municipality_at,
    search_municipalities,
)


class MunicipalitySearchView(APIView):
    """Búsqueda de municipios por nombre; devuelve su centroide."""

    def get(self, request: Request) -> Response:
        query = request.query_params.get("q", "").strip()
        if len(query) < MIN_QUERY_LENGTH:
            raise serializers.ValidationError(
                {"q": [f"Escriba al menos {MIN_QUERY_LENGTH} caracteres."]}
            )
        return Response(
            {"results": [division_payload(item) for item in search_municipalities(query)]}
        )


class PointQuerySerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class MunicipalityAtView(APIView):
    """Municipio que contiene un punto (null si está fuera de Colombia)."""

    def get(self, request: Request) -> Response:
        params = PointQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        found = municipality_at(params.validated_data["lat"], params.validated_data["lon"])
        return Response({"municipality": division_payload(found) if found else None})
