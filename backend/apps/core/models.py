from django.db import models


class ApiLog(models.Model):
    """Registro de cada llamada a un servicio externo (trazabilidad y control de cuota)."""

    class Service(models.TextChoices):
        HYSPLIT = "hysplit", "HYSPLIT (NOAA)"
        FIRMS = "firms", "FIRMS (NASA)"
        SISAIRE = "sisaire", "SISAIRE (IDEAM)"

    service = models.CharField("servicio", max_length=20, choices=Service.choices)
    operation = models.CharField("operación", max_length=40)
    simulated = models.BooleanField(
        "simulada",
        default=False,
        help_text="Atendida por un cliente simulado o por datos de ejemplo.",
    )
    success = models.BooleanField("exitosa", default=True)
    http_status = models.PositiveSmallIntegerField("código HTTP", null=True, blank=True)
    duration_ms = models.PositiveIntegerField("duración (ms)", null=True, blank=True)
    run = models.ForeignKey(
        "hysplit.Run",
        verbose_name="corrida",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="api_logs",
    )
    request_params = models.JSONField("parámetros", default=dict, blank=True)
    detail = models.TextField("detalle", blank=True)
    reported_daily_calls = models.PositiveIntegerField(
        "llamadas del día según el servicio", null=True, blank=True
    )
    reported_daily_limit = models.PositiveIntegerField(
        "límite diario según el servicio", null=True, blank=True
    )
    created_at = models.DateTimeField("fecha", auto_now_add=True)

    class Meta:
        verbose_name = "registro de llamada externa"
        verbose_name_plural = "registros de llamadas externas"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["service", "simulated", "created_at"])]

    def __str__(self) -> str:
        when = f"{self.created_at:%Y-%m-%d %H:%M}"
        return f"{self.get_service_display()} · {self.operation} · {when}"
