from django.urls import path

from apps.boundaries.views import MunicipalityAtView, MunicipalitySearchView

urlpatterns = [
    path("municipalities/", MunicipalitySearchView.as_view(), name="municipality-search"),
    path("municipalities/at/", MunicipalityAtView.as_view(), name="municipality-at"),
]
