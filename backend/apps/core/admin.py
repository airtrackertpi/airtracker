from django.contrib import admin

from apps.core.models import ApiLog


@admin.register(ApiLog)
class ApiLogAdmin(admin.ModelAdmin):
    """Auditoría de solo lectura: los registros no se crean ni editan a mano."""

    list_display = (
        "created_at",
        "service",
        "operation",
        "success",
        "simulated",
        "http_status",
        "duration_ms",
        "run",
    )
    list_filter = ("service", "operation", "success", "simulated")
    date_hierarchy = "created_at"
    search_fields = ("detail",)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
