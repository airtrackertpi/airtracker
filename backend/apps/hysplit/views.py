from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import geojson
from apps.hysplit.history import RunHistoryPagination, filter_runs, with_origin_place
from apps.hysplit.models import Run
from apps.hysplit.params import meteorology_kind
from apps.hysplit.quota import get_quota_status
from apps.hysplit.serializers import RunCreateSerializer, RunSerializer
from apps.hysplit.services import QuotaExceededError, request_run
from apps.hysplit.summary import node_divisions, run_summary
from apps.hysplit.throttles import RunCreateRateThrottle


class RunListCreateView(generics.ListAPIView):
    """GET: histórico de corridas. POST: solicita una corrida (caché primero).

    Filtros del GET: start_from, start_to (AAAA-MM-DD, UTC), direction y place
    (municipio o departamento de origen). page_size permite pedir más filas.
    """

    serializer_class = RunSerializer
    pagination_class = RunHistoryPagination

    def get_queryset(self):
        return filter_runs(with_origin_place(Run.objects.all()), self.request.query_params)

    def get_throttles(self):
        if self.request.method == "POST":
            return [RunCreateRateThrottle()]
        return super().get_throttles()

    def post(self, request: Request) -> Response:
        params = RunCreateSerializer(data=request.data)
        params.is_valid(raise_exception=True)
        try:
            result = request_run(params.validated_data["params"])
        except QuotaExceededError as exc:
            return Response({"detail": str(exc)}, status=429)
        return Response(
            {
                "outcome": result.outcome,
                "message": result.message,
                "run": RunSerializer(result.run).data,
            },
            status=200 if result.outcome == "cache_hit" else 202,
        )


class RunDetailView(generics.RetrieveAPIView):
    queryset = with_origin_place(Run.objects.all())
    serializer_class = RunSerializer


class RunTrajectoriesView(APIView):
    """Trayectorias (líneas) y nodos (puntos) de una corrida completada, en GeoJSON."""

    def get(self, request: Request, pk: int) -> Response:
        run = get_object_or_404(Run, pk=pk)
        if run.status != Run.Status.COMPLETED:
            return Response(
                {
                    "detail": "La corrida aún no tiene resultados.",
                    "status": run.status,
                    "status_display": run.get_status_display(),
                },
                status=409,
            )

        features = []
        divisions = node_divisions(run)
        for trajectory in run.trajectories.prefetch_related("points"):
            features.append(
                geojson.feature(
                    geojson.line_string(trajectory.path.coords),
                    {"kind": "trajectory", "height_m": trajectory.height_m},
                    feature_id=f"trajectory-{trajectory.pk}",
                )
            )
            features.extend(
                geojson.feature(
                    geojson.point(node.location.x, node.location.y),
                    {
                        "kind": "node",
                        "height_m": trajectory.height_m,
                        "sequence": node.sequence,
                        "timestamp": geojson.utc_iso(node.timestamp),
                        "age_hours": node.age_hours,
                        "altitude_m": round(node.altitude_m, 1),
                        "pressure_hpa": (
                            round(node.pressure_hpa, 1) if node.pressure_hpa is not None else None
                        ),
                        # Municipio y departamento del nodo (None fuera de Colombia).
                        "municipality": divisions.get(node.pk, {}).get("municipality"),
                        "department": divisions.get(node.pk, {}).get("department"),
                        "department_code": divisions.get(node.pk, {}).get("department_code"),
                    },
                    feature_id=f"node-{node.pk}",
                )
                for node in trajectory.points.all()
            )

        attribution = (
            "Trayectoria simulada (sin cálculo de HYSPLIT)"
            if run.simulated
            else "NOAA Air Resources Laboratory – HYSPLIT (READY)"
        )
        return Response(
            geojson.feature_collection(
                features,
                metadata={
                    "run_id": run.pk,
                    "dataset": run.dataset,
                    "meteorology": meteorology_kind(run.dataset),
                    "direction": run.direction,
                    "simulated": run.simulated,
                    "attribution": attribution,
                    "summary": run_summary(run),
                },
            )
        )


class QuotaView(APIView):
    """Consumo del día de la cuota de la READY Web API."""

    def get(self, request: Request) -> Response:
        now = timezone.now()
        quota = get_quota_status(now)
        return Response(
            {
                "limit": quota.limit,
                "used": quota.used,
                "remaining": quota.remaining,
                "reserve": quota.reserve,
                "reported_by_noaa": quota.reported_by_noaa,
                "can_submit": quota.can_submit,
                "simulated": quota.simulated,
                "day_start": geojson.utc_iso(quota.day_start),
                "resets_at": geojson.utc_iso(quota.resets_at),
            }
        )
