from django.contrib.gis.db import models


class AdminDivision(models.Model):
    """Departamento o municipio oficial del DANE (la carga se implementa más adelante)."""

    class Level(models.TextChoices):
        DEPARTMENT = "department", "Departamento"
        MUNICIPALITY = "municipality", "Municipio"

    dane_code = models.CharField("código DANE", max_length=10, unique=True)
    name = models.CharField("nombre", max_length=150)
    level = models.CharField("nivel", max_length=20, choices=Level.choices)
    parent = models.ForeignKey(
        "self",
        verbose_name="departamento",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
    )
    geometry = models.MultiPolygonField("límite", srid=4326)

    class Meta:
        verbose_name = "división administrativa"
        verbose_name_plural = "divisiones administrativas"
        ordering = ["level", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.dane_code})"
