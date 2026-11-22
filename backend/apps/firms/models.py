from django.contrib.gis.db import models


class FireHotspot(models.Model):
    """Detección de punto de calor obtenida de FIRMS (NASA)."""

    source = models.CharField("fuente", max_length=30)
    acquired_at = models.DateTimeField("adquisición (UTC)")
    # Latitud y longitud tal como las entrega FIRMS; identifican la detección.
    latitude = models.FloatField("latitud")
    longitude = models.FloatField("longitud")
    location = models.PointField("ubicación", srid=4326)
    satellite = models.CharField("satélite", max_length=20, blank=True)
    instrument = models.CharField("instrumento", max_length=20, blank=True)
    # VIIRS usa l/n/h (baja, nominal, alta) y MODIS un valor de 0 a 100.
    confidence = models.CharField("confianza", max_length=10, blank=True)
    brightness = models.FloatField("temperatura de brillo (K)", null=True, blank=True)
    frp = models.FloatField("potencia radiativa del fuego (MW)", null=True, blank=True)
    daynight = models.CharField("día/noche", max_length=1, blank=True)
    version = models.CharField("versión", max_length=20, blank=True)
    fetched_at = models.DateTimeField("consultado", auto_now=True)

    class Meta:
        verbose_name = "punto de calor"
        verbose_name_plural = "puntos de calor"
        ordering = ["-acquired_at"]
        indexes = [models.Index(fields=["acquired_at", "source"])]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "acquired_at", "latitude", "longitude"],
                name="unique_fire_hotspot_detection",
            ),
        ]

    def __str__(self) -> str:
        when = f"{self.acquired_at:%Y-%m-%d %H:%M}"
        return f"{self.source} {when} ({self.latitude}, {self.longitude})"
