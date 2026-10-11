from django.urls import path

from apps.firms.views import HotspotListView

urlpatterns = [
    path("hotspots/", HotspotListView.as_view(), name="hotspot-list"),
]
