from django.contrib.gis.db import models


class AdminDivision(models.Model):
    """Departamento o división municipal oficial del DANE (Marco Geoestadístico Nacional)."""

    class Level(models.TextChoices):
        DEPARTMENT = "department", "Departamento"
        MUNICIPALITY = "municipality", "Municipio"

    dane_code = models.CharField("código DANE", max_length=10, unique=True)
    name = models.CharField("nombre", max_length=150)
    level = models.CharField("nivel", max_length=20, choices=Level.choices)
    # Para municipios, el DANE distingue MUNICIPIO, ÁREA NO MUNICIPALIZADA e ISLA.
    division_type = models.CharField("tipo", max_length=50, blank=True)
    parent = models.ForeignKey(
        "self",
        verbose_name="departamento",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
    )
    # Nombre sin tildes ni signos, con el departamento, para la búsqueda.
    search_name = models.CharField(
        "nombre normalizado", max_length=400, db_index=True, blank=True, default=""
    )
    geometry = models.MultiPolygonField("límite", srid=4326)
    # Centroide geométrico; si cae fuera del polígono, un punto interior.
    centroid = models.PointField("centroide", srid=4326, null=True, blank=True)
    source = models.CharField("fuente", max_length=50, blank=True)

    class Meta:
        verbose_name = "división administrativa"
        verbose_name_plural = "divisiones administrativas"
        ordering = ["level", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.dane_code})"
