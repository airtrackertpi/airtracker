from django.urls import path

from apps.firms.views import HotspotListView, RunHotspotsView

urlpatterns = [
    path("hotspots/", HotspotListView.as_view(), name="hotspot-list"),
    path("runs/<int:pk>/hotspots/", RunHotspotsView.as_view(), name="run-hotspots"),
]
