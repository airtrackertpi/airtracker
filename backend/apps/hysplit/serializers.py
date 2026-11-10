from datetime import UTC, datetime, time

from django.conf import settings
from rest_framework import serializers

from apps.hysplit.models import Run
from apps.hysplit.params import (
    DATASETS,
    DIRECTIONS,
    MAX_DURATION_HOURS,
    MAX_HEIGHT_M,
    MAX_HEIGHTS,
    InvalidParamsError,
    meteorology_kind,
    normalize_trajectory_params,
)
from apps.hysplit.services import params_from_run


class RunCreateSerializer(serializers.Serializer):
    """Parámetros de POST /api/runs/. Fecha y hora en UTC."""

    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    start_date = serializers.DateField()
    start_hour = serializers.IntegerField(min_value=0, max_value=23)
    direction = serializers.ChoiceField(choices=DIRECTIONS)
    duration_hours = serializers.IntegerField(min_value=1, max_value=MAX_DURATION_HOURS)
    heights_m = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=MAX_HEIGHT_M),
        min_length=1,
        max_length=MAX_HEIGHTS,
    )
    dataset = serializers.ChoiceField(choices=DATASETS)

    def validate(self, attrs: dict) -> dict:
        start = datetime.combine(attrs["start_date"], time(attrs["start_hour"]), tzinfo=UTC)
        try:
            attrs["params"] = normalize_trajectory_params(
                latitude=attrs["latitude"],
                longitude=attrs["longitude"],
                start_time=start,
                direction=attrs["direction"],
                duration_hours=attrs["duration_hours"],
                heights_m=attrs["heights_m"],
                dataset=attrs["dataset"],
                coord_decimals=settings.HYSPLIT_COORD_DECIMALS,
            )
        except InvalidParamsError as exc:
            # start_time se informa en el campo de fecha que ve el usuario.
            errors = dict(exc.errors)
            if "start_time" in errors:
                errors["start_date"] = errors.pop("start_time")
            raise serializers.ValidationError(errors) from exc
        return attrs


class RunSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    direction_display = serializers.CharField(source="get_direction_display", read_only=True)
    dataset_display = serializers.CharField(source="get_dataset_display", read_only=True)
    latitude = serializers.FloatField(read_only=True)
    longitude = serializers.FloatField(read_only=True)
    is_pending = serializers.BooleanField(read_only=True)
    period_start = serializers.SerializerMethodField()
    period_end = serializers.SerializerMethodField()
    meteorology = serializers.SerializerMethodField()
    origin_place = serializers.SerializerMethodField()

    class Meta:
        model = Run
        fields = [
            "id",
            "origin_place",
            "status",
            "status_display",
            "is_pending",
            "noaa_status",
            "error_message",
            "simulated",
            "latitude",
            "longitude",
            "start_time",
            "direction",
            "direction_display",
            "duration_hours",
            "heights_m",
            "dataset",
            "dataset_display",
            "meteorology",
            "run_type",
            "period_start",
            "period_end",
            "cache_key",
            "created_at",
            "submitted_at",
            "completed_at",
            "expires_at",
        ]
        read_only_fields = fields

    def get_period_start(self, run: Run) -> str:
        return serializers.DateTimeField().to_representation(params_from_run(run).period[0])

    def get_origin_place(self, run: Run) -> str | None:
        """Municipio (y departamento) del origen, si la consulta lo anotó (histórico)."""
        municipality = getattr(run, "origin_municipality", None)
        if not municipality:
            return None
        department = getattr(run, "origin_department", None)
        if department and department != municipality:
            return f"{municipality} ({department})"
        return municipality

    def get_meteorology(self, run: Run) -> str:
        return meteorology_kind(run.dataset)

    def get_period_end(self, run: Run) -> str:
        return serializers.DateTimeField().to_representation(params_from_run(run).period[1])
