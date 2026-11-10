from django.contrib.gis.db import models


class SisaireStation(models.Model):
    """Estación de calidad del aire de SISAIRE.

    Si más adelante se obtienen mediciones, irán en un modelo aparte con llave
    foránea a esta tabla.
    """

    class Source(models.TextChoices):
        ARCGIS = "arcgis", "Capa de estaciones del IDEAM (ArcGIS)"
        FIXTURE = "fixture", "Datos de ejemplo"

    code = models.CharField("código", max_length=50, unique=True)
    name = models.CharField("nombre", max_length=200)
    municipality = models.CharField("municipio", max_length=120, blank=True)
    municipality_code = models.CharField("código DANE del municipio", max_length=5, blank=True)
    department = models.CharField("departamento", max_length=120, blank=True)
    status = models.CharField("estado", max_length=50, blank=True)
    station_type = models.CharField("tipo de estación", max_length=20, blank=True)
    variables = models.CharField("variables que mide", max_length=200, blank=True)
    network = models.CharField("sistema de vigilancia", max_length=200, blank=True)
    detail_url = models.URLField("ficha técnica en SISAIRE", max_length=300, blank=True)
    location = models.PointField("ubicación", srid=4326)
    last_updated = models.DateTimeField("última actualización en SISAIRE", null=True, blank=True)
    source = models.CharField("origen de los datos", max_length=20, choices=Source.choices)
    is_current = models.BooleanField(
        "en la última carga",
        default=True,
        help_text="Falso si la estación no apareció en la última sincronización.",
    )
    loaded_at = models.DateTimeField("cargada", auto_now=True)

    class Meta:
        verbose_name = "estación SISAIRE"
        verbose_name_plural = "estaciones SISAIRE"
        ordering = ["department", "municipality", "name"]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"


class SisaireMeasurement(models.Model):
    """Medición horaria de un contaminante en una estación SISAIRE.

    Se guardan las horas en UTC. SISAIRE las publica en hora local de Colombia
    (UTC−5, supuesto pendiente de confirmar con el IDEAM; ver
    docs/decisiones-tecnicas.md, sección 16).
    """

    class Source(models.TextChoices):
        OPEN_DATA = "open_data", "Datos abiertos (datos.gov.co)"
        PORTAL = "portal", "Portal SISAIRE"

    station = models.ForeignKey(
        SisaireStation,
        verbose_name="estación",
        on_delete=models.CASCADE,
        related_name="measurements",
    )
    pollutant = models.CharField("contaminante", max_length=20)
    start_time = models.DateTimeField("inicio (UTC)")
    end_time = models.DateTimeField("fin (UTC)", null=True, blank=True)
    value = models.FloatField("valor")
    unit = models.CharField("unidad", max_length=20)
    source = models.CharField("fuente", max_length=20, choices=Source.choices)
    fetched_at = models.DateTimeField("descargada", auto_now=True)

    class Meta:
        verbose_name = "medición SISAIRE"
        verbose_name_plural = "mediciones SISAIRE"
        ordering = ["station", "pollutant", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["station", "pollutant", "start_time"], name="unique_measurement_hour"
            ),
        ]
        indexes = [models.Index(fields=["station", "start_time"])]

    def __str__(self) -> str:
        return f"{self.station.code} · {self.pollutant} · {self.start_time:%Y-%m-%d %H:%M} UTC"


class MeasurementCoverage(models.Model):
    """Día (hora local) ya consultado para una estación, haya o no mediciones.

    Evita repetir consultas: un día sin datos también queda registrado.
    """

    station = models.ForeignKey(
        SisaireStation,
        verbose_name="estación",
        on_delete=models.CASCADE,
        related_name="measurement_coverage",
    )
    day = models.DateField("día (hora local de Colombia)")
    source = models.CharField("fuente", max_length=20, choices=SisaireMeasurement.Source.choices)
    fetched_at = models.DateTimeField("consultado")

    class Meta:
        verbose_name = "día de mediciones consultado"
        verbose_name_plural = "días de mediciones consultados"
        constraints = [
            models.UniqueConstraint(fields=["station", "day"], name="unique_coverage_day"),
        ]

    def __str__(self) -> str:
        return f"{self.station.code} · {self.day} ({self.get_source_display()})"
