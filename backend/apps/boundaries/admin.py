from django.contrib.gis import admin

from apps.boundaries.models import AdminDivision


@admin.register(AdminDivision)
class AdminDivisionAdmin(admin.GISModelAdmin):
    list_display = ("dane_code", "name", "level", "parent")
    list_filter = ("level",)
    search_fields = ("dane_code", "name")
