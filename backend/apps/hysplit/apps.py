from django.apps import AppConfig


class HysplitConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.hysplit"
    verbose_name = "Corridas HYSPLIT"

    def ready(self) -> None:
        from apps.hysplit import checks  # noqa: F401 - registra las verificaciones
