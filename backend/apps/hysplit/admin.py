from django.contrib.gis import admin

from apps.hysplit.models import Run, Trajectory


@admin.register(Run)
class RunAdmin(admin.GISModelAdmin):
    list_display = (
        "id",
        "status",
        "direction",
        "dataset",
        "start_time",
        "duration_hours",
        "heights_m",
        "simulated",
        "created_at",
        "expires_at",
    )
    list_filter = ("status", "direction", "dataset", "simulated")
    search_fields = ("cache_key", "noaa_uuid")
    date_hierarchy = "created_at"
    readonly_fields = (
        "cache_key",
        "noaa_status",
        "noaa_uuid",
        "simulated",
        "poll_count",
        "next_check_at",
        "created_at",
        "submitted_at",
        "completed_at",
        "tdump",
    )


@admin.register(Trajectory)
class TrajectoryAdmin(admin.GISModelAdmin):
    list_display = ("id", "run", "height_m")
    list_select_related = ("run",)
