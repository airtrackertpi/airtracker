from django.db import models


class Export(models.Model):
    """Archivo generado para descarga (la generación se implementa más adelante)."""

    class Format(models.TextChoices):
        SHP = "shp", "Shapefile (.shp)"
        KMZ = "kmz", "Google Earth (.kmz)"
        TIF = "tif", "GeoTIFF (.tif)"

    run = models.ForeignKey(
        "hysplit.Run", verbose_name="corrida", on_delete=models.CASCADE, related_name="exports"
    )
    format = models.CharField("formato", max_length=5, choices=Format.choices)
    file_path = models.CharField("ruta del archivo", max_length=500)
    size_bytes = models.PositiveBigIntegerField("tamaño (bytes)", null=True, blank=True)
    created_at = models.DateTimeField("generado", auto_now_add=True)

    class Meta:
        verbose_name = "exportación"
        verbose_name_plural = "exportaciones"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Corrida #{self.run_id} · {self.get_format_display()}"
