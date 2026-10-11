from django.urls import path

from apps.exports.views import RunExportView

urlpatterns = [
    path("runs/<int:pk>/export/<str:fmt>/", RunExportView.as_view(), name="run-export"),
]
