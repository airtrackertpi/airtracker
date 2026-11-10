from django.urls import path

from apps.exports.views import CombinedExportView, RunExportView

urlpatterns = [
    path("runs/<int:pk>/export/<str:fmt>/", RunExportView.as_view(), name="run-export"),
    path("runs/export/<str:fmt>/", CombinedExportView.as_view(), name="combined-export"),
]
