from django.urls import path

from apps.sisaire.views import RunStationsView, StationListView

urlpatterns = [
    path("stations/", StationListView.as_view(), name="station-list"),
    path("runs/<int:pk>/stations/", RunStationsView.as_view(), name="run-stations"),
]
