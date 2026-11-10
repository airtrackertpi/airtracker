from django.db import models


class Export(models.Model):
    """Archivo generado para descarga (se reutiliza si se vuelve a pedir)."""

    class Format(models.TextChoices):
        SHP = "shp", "Shapefile (.shp)"
        KMZ = "kmz", "Google Earth (.kmz)"
        GEOJSON = "geojson", "GeoJSON (.geojson)"
        TIF = "tif", "GeoTIFF (.tif)"

    run = models.ForeignKey(
        "hysplit.Run", verbose_name="corrida", on_delete=models.CASCADE, related_name="exports"
    )
    format = models.CharField("formato", max_length=10, choices=Format.choices)
    # Ruta relativa a EXPORTS_ROOT.
    file_path = models.CharField("ruta del archivo", max_length=500)
    size_bytes = models.PositiveBigIntegerField("tamaño (bytes)", null=True, blank=True)
    # Resume las mediciones SISAIRE incluidas; si cambia, el archivo se regenera.
    content_signature = models.CharField("firma del contenido", max_length=500, blank=True)
    created_at = models.DateTimeField("generado", auto_now_add=True)

    class Meta:
        verbose_name = "exportación"
        verbose_name_plural = "exportaciones"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["run", "format"], name="unique_export_per_format"),
        ]

    def __str__(self) -> str:
        return f"Corrida #{self.run_id} · {self.get_format_display()}"
