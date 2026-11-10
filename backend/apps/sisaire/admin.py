from django.contrib.gis import admin

from apps.sisaire.models import MeasurementCoverage, SisaireMeasurement, SisaireStation


@admin.register(SisaireStation)
class SisaireStationAdmin(admin.GISModelAdmin):
    list_display = (
        "code",
        "name",
        "municipality",
        "department",
        "station_type",
        "source",
        "is_current",
    )
    list_filter = ("source", "is_current", "station_type", "department")
    search_fields = ("code", "name", "municipality", "network")


@admin.register(SisaireMeasurement)
class SisaireMeasurementAdmin(admin.ModelAdmin):
    list_display = ("station", "pollutant", "start_time", "value", "unit", "source")
    list_filter = ("source", "pollutant")
    search_fields = ("station__code", "station__name")
    raw_id_fields = ("station",)
    date_hierarchy = "start_time"


@admin.register(MeasurementCoverage)
class MeasurementCoverageAdmin(admin.ModelAdmin):
    list_display = ("station", "day", "source", "fetched_at")
    list_filter = ("source",)
    search_fields = ("station__code", "station__name")
    raw_id_fields = ("station",)
