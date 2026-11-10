from django.contrib.gis.db import models
from django.contrib.postgres.fields import ArrayField


class Run(models.Model):
    """Solicitud única a HYSPLIT, identificada por la llave de caché de sus parámetros."""

    class RunType(models.TextChoices):
        TRAJECTORY = "trajectory", "Trayectoria"
        DISPERSION = "dispersion", "Dispersión"

    class Direction(models.TextChoices):
        FORWARD = "forward", "Hacia adelante (forward)"
        BACKWARD = "backward", "Retrotrayectoria (backward)"

    class Dataset(models.TextChoices):
        GDAS1 = "GDAS1", "GDAS1 (archivo, 1°)"
        GFS = "GFS", "GFS (pronóstico, 1°)"
        GFS0P25 = "GFS0P25", "GFS 0,25° (pronóstico)"

    class Status(models.TextChoices):
        QUEUED = "queued", "En cola"
        RUNNING = "running", "Calculando"
        COMPLETED = "completed", "Completada"
        FAILED = "failed", "Error"

    PENDING_STATUSES = (Status.QUEUED, Status.RUNNING)

    cache_key = models.CharField("llave de caché", max_length=64)
    run_type = models.CharField(
        "tipo", max_length=20, choices=RunType.choices, default=RunType.TRAJECTORY
    )
    location = models.PointField("origen", srid=4326)
    start_time = models.DateTimeField("inicio (UTC)")
    direction = models.CharField("dirección", max_length=10, choices=Direction.choices)
    duration_hours = models.PositiveSmallIntegerField("duración (h)")
    heights_m = ArrayField(
        models.PositiveIntegerField(),
        size=3,
        verbose_name="alturas iniciales (m sobre el terreno)",
    )
    dataset = models.CharField("dataset meteorológico", max_length=10, choices=Dataset.choices)
    vertical_motion = models.CharField("movimiento vertical", max_length=20, default="actual")
    endpoint_interval_minutes = models.PositiveSmallIntegerField(
        "intervalo entre nodos (min)", default=60
    )

    status = models.CharField(
        "estado", max_length=10, choices=Status.choices, default=Status.QUEUED
    )
    noaa_status = models.CharField("estado reportado por NOAA", max_length=30, blank=True)
    noaa_uuid = models.CharField("UUID de NOAA", max_length=64, blank=True)
    simulated = models.BooleanField("simulada", default=False)
    error_message = models.TextField("mensaje de error", blank=True)
    tdump = models.TextField("salida tdump de HYSPLIT", blank=True)
    poll_count = models.PositiveSmallIntegerField("consultas de estado", default=0)
    next_check_at = models.DateTimeField("próxima revisión", null=True, blank=True)

    created_at = models.DateTimeField("creada", auto_now_add=True)
    submitted_at = models.DateTimeField("enviada a NOAA", null=True, blank=True)
    completed_at = models.DateTimeField("completada", null=True, blank=True)
    expires_at = models.DateTimeField(
        "vence",
        null=True,
        blank=True,
        help_text="Vacío: no vence (datos de archivo sobre fechas pasadas).",
    )

    class Meta:
        verbose_name = "corrida"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["cache_key", "status"])]
        constraints = [
            # Solo puede haber una corrida en curso por llave: dos solicitudes
            # idénticas simultáneas no pueden generar dos llamadas a NOAA.
            models.UniqueConstraint(
                fields=["cache_key", "simulated"],
                condition=models.Q(status__in=["queued", "running"]),
                name="unique_pending_run_per_cache_key",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"#{self.pk} {self.get_direction_display()} {self.dataset} "
            f"{self.start_time:%Y-%m-%d %H} UTC ({self.get_status_display()})"
        )

    @property
    def latitude(self) -> float:
        return self.location.y

    @property
    def longitude(self) -> float:
        return self.location.x

    @property
    def is_pending(self) -> bool:
        return self.status in self.PENDING_STATUSES


class Trajectory(models.Model):
    """Línea resultante para una de las alturas iniciales de la corrida."""

    run = models.ForeignKey(
        Run, verbose_name="corrida", on_delete=models.CASCADE, related_name="trajectories"
    )
    height_m = models.PositiveIntegerField("altura inicial (m sobre el terreno)")
    path = models.LineStringField("trayectoria", srid=4326)

    class Meta:
        verbose_name = "trayectoria"
        ordering = ["run", "height_m"]
        constraints = [
            models.UniqueConstraint(fields=["run", "height_m"], name="unique_trajectory_height"),
        ]

    def __str__(self) -> str:
        return f"Corrida #{self.run_id} · {self.height_m} m"


class TrajectoryPoint(models.Model):
    """Nodo de una trayectoria en un instante dado."""

    trajectory = models.ForeignKey(
        Trajectory, verbose_name="trayectoria", on_delete=models.CASCADE, related_name="points"
    )
    sequence = models.PositiveIntegerField("orden")
    timestamp = models.DateTimeField("fecha y hora (UTC)")
    age_hours = models.FloatField("horas desde el inicio")
    location = models.PointField("posición", srid=4326)
    altitude_m = models.FloatField("altitud (m sobre el terreno)")
    pressure_hpa = models.FloatField("presión (hPa)", null=True, blank=True)

    class Meta:
        verbose_name = "punto de trayectoria"
        verbose_name_plural = "puntos de trayectoria"
        ordering = ["trajectory", "sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["trajectory", "sequence"], name="unique_trajectory_point_sequence"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.trajectory} · {self.timestamp:%Y-%m-%d %H:%M}"
