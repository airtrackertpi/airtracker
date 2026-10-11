from django.contrib.gis import admin

from apps.boundaries.models import AdminDivision


@admin.register(AdminDivision)
class AdminDivisionAdmin(admin.GISModelAdmin):
    list_display = ("dane_code", "name", "level", "division_type", "parent", "source")
    list_filter = ("level", "division_type", "source")
    search_fields = ("dane_code", "name", "search_name")
    readonly_fields = ("search_name", "centroid")
