from django.contrib.gis import admin

from apps.firms.models import FireHotspot


@admin.register(FireHotspot)
class FireHotspotAdmin(admin.GISModelAdmin):
    list_display = ("acquired_at", "source", "latitude", "longitude", "confidence", "frp")
    list_filter = ("source", "daynight")
    date_hierarchy = "acquired_at"
