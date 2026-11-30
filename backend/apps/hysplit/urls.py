from django.urls import path

from apps.hysplit.views import (
    QuotaView,
    RunBatchTemplateView,
    RunBatchUploadView,
    RunDetailView,
    RunListCreateView,
    RunTrajectoriesView,
)

urlpatterns = [
    path("runs/", RunListCreateView.as_view(), name="run-list"),
    path("runs/upload/", RunBatchUploadView.as_view(), name="run-upload"),
    path("runs/upload/template/", RunBatchTemplateView.as_view(), name="run-template"),
    path("runs/<int:pk>/", RunDetailView.as_view(), name="run-detail"),
    path("runs/<int:pk>/trajectories/", RunTrajectoriesView.as_view(), name="run-trajectories"),
    path("hysplit/quota/", QuotaView.as_view(), name="hysplit-quota"),
]
