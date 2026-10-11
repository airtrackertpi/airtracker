from django.apps import AppConfig


class SisaireConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sisaire"
    verbose_name = "Estaciones SISAIRE"

    def ready(self) -> None:
        from apps.sisaire import checks  # noqa: F401 - registra las verificaciones
