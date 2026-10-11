from django.contrib.gis.db import models


class SisaireStation(models.Model):
    """Estación de calidad del aire de SISAIRE.

    Las mediciones, si el scraper las entrega, irán en un modelo aparte con
    llave foránea a esta tabla.
    """

    class Source(models.TextChoices):
        FIXTURE = "fixture", "Datos de ejemplo"
        SCRAPER = "scraper", "Scraper de SISAIRE"

    code = models.CharField("código", max_length=50, unique=True)
    name = models.CharField("nombre", max_length=200)
    municipality = models.CharField("municipio", max_length=120, blank=True)
    department = models.CharField("departamento", max_length=120, blank=True)
    status = models.CharField("estado", max_length=50, blank=True)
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
