from django.contrib.gis import admin

from apps.sisaire.models import SisaireStation


@admin.register(SisaireStation)
class SisaireStationAdmin(admin.GISModelAdmin):
    list_display = ("code", "name", "municipality", "department", "status", "source", "is_current")
    list_filter = ("source", "is_current", "department", "status")
    search_fields = ("code", "name", "municipality")
