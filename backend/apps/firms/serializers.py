from django.conf import settings
from rest_framework import serializers

from apps.core.geo import BBox
from apps.firms.client import FIRMS_SOURCES
from apps.firms.services import utc_today


class HotspotQuerySerializer(serializers.Serializer):
    """Parámetros de GET /api/hotspots/."""

    bbox = serializers.CharField(help_text="oeste,sur,este,norte en grados (WGS 84).")
    start = serializers.DateField(help_text="Primer día (UTC), AAAA-MM-DD.")
    end = serializers.DateField(help_text="Último día (UTC), AAAA-MM-DD.")
    sources = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Fuentes FIRMS separadas por comas. Vacío: fuentes por defecto.",
    )

    def validate_bbox(self, value: str) -> BBox:
        try:
            bbox = BBox.parse(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        if bbox.area_deg2 > settings.FIRMS_MAX_AREA_DEG2:
            raise serializers.ValidationError(
                f"El área consultada ({bbox.area_deg2:.0f} grados²) supera el máximo "
                f"permitido ({settings.FIRMS_MAX_AREA_DEG2:.0f} grados²). "
                "Acerque el mapa o reduzca el área."
            )
        return bbox

    def validate_sources(self, value: str) -> list[str]:
        sources = [item.strip().upper() for item in value.split(",") if item.strip()]
        unknown = [source for source in sources if source not in FIRMS_SOURCES]
        if unknown:
            raise serializers.ValidationError(
                f"Fuentes no soportadas: {', '.join(unknown)}. "
                f"Opciones: {', '.join(FIRMS_SOURCES)}."
            )
        return sources

    def validate(self, attrs: dict) -> dict:
        start, end = attrs["start"], attrs["end"]
        if start > end:
            raise serializers.ValidationError(
                {"end": "La fecha final debe ser igual o posterior a la inicial."}
            )
        if end > utc_today():
            raise serializers.ValidationError(
                {"end": "La fecha final no puede ser posterior a hoy (UTC)."}
            )
        days = (end - start).days + 1
        if days > settings.FIRMS_MAX_DAYS:
            raise serializers.ValidationError(
                {"end": f"El rango máximo es de {settings.FIRMS_MAX_DAYS} días ({days} pedidos)."}
            )
        attrs["sources"] = attrs.get("sources") or list(settings.FIRMS_DEFAULT_SOURCES)
        return attrs
