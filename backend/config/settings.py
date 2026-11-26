"""Configuración de Django para Air Tracker.

Todo se lee de variables de entorno; los valores y su explicación están en
.env.example en la raíz del repositorio.
"""

from datetime import timedelta
from pathlib import Path

from config.env import env_bool, env_float, env_int, env_list, env_str

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Django ------------------------------------------------------------------

SECRET_KEY = env_str("DJANGO_SECRET_KEY", "solo-para-desarrollo-local")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])
# Nginx termina HTTPS e informa el esquema original.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django.contrib.postgres",
    "rest_framework",
    "apps.core",
    "apps.hysplit",
    "apps.firms",
    "apps.sisaire",
    "apps.boundaries",
    "apps.exports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": env_str("POSTGRES_DB", "air_tracker"),
        "USER": env_str("POSTGRES_USER", "air_tracker"),
        "PASSWORD": env_str("POSTGRES_PASSWORD"),
        "HOST": env_str("POSTGRES_HOST", "localhost"),
        "PORT": env_str("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

# En los contenedores GDAL y GEOS se encuentran automáticamente; fuera de
# ellos (por ejemplo, en Windows) puede indicarse la ruta de las librerías.
GDAL_LIBRARY_PATH = env_str("GDAL_LIBRARY_PATH") or None
GEOS_LIBRARY_PATH = env_str("GEOS_LIBRARY_PATH") or None

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es"
# Todo se almacena en UTC, igual que HYSPLIT y FIRMS.
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/django-static/"
STATIC_ROOT = env_str("DJANGO_STATIC_ROOT", str(BASE_DIR / "staticfiles"))

REDIS_URL = env_str("REDIS_URL", "redis://localhost:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "air-tracker",
    }
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}

# --- Django REST Framework -----------------------------------------------------

REST_FRAMEWORK = {
    # Acceso abierto mientras el IDEAM define la autenticación. El panel de
    # administración sí exige usuario y contraseña.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_RATES": {
        "runs_create": env_str("HYSPLIT_RUNS_THROTTLE_RATE", "30/hour"),
    },
    # Nginx es el único proxy: la IP real del cliente es la que él agrega.
    "NUM_PROXIES": 1,
}

# --- Celery --------------------------------------------------------------------

CELERY_BROKER_URL = env_str("CELERY_BROKER_URL", REDIS_URL)
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULE: dict[str, dict] = {}

# --- HYSPLIT (READY Web API, NOAA) ---------------------------------------------

HYSPLIT_MODE = env_str("HYSPLIT_MODE", "mock").lower()
_hysplit_mock = HYSPLIT_MODE == "mock"

HYSPLIT_API_BASE_URL = env_str(
    "HYSPLIT_API_BASE_URL", "https://apps.arl.noaa.gov/ready2"
)
HYSPLIT_API_KEY = env_str("HYSPLIT_API_KEY")
HYSPLIT_API_TIMEOUT_SECONDS = env_int("HYSPLIT_API_TIMEOUT_SECONDS", 60)

# Decimales de latitud y longitud en la llave de caché (2 ≈ 1,1 km). Ver
# docs/decisiones-tecnicas.md: se redondea para aprovechar mejor la caché.
HYSPLIT_COORD_DECIMALS = env_int("HYSPLIT_COORD_DECIMALS", 2)
HYSPLIT_FORECAST_TTL_HOURS = env_int("HYSPLIT_FORECAST_TTL_HOURS", 6)

HYSPLIT_DAILY_LIMIT = env_int("HYSPLIT_DAILY_LIMIT", 250)
HYSPLIT_DAILY_RESERVE = env_int("HYSPLIT_DAILY_RESERVE", 30)

# Máximo de filas (corridas) por archivo de la carga masiva: evita que un
# archivo gigante accidental agote la cuota de golpe.
HYSPLIT_BATCH_MAX_ROWS = env_int("HYSPLIT_BATCH_MAX_ROWS", 16)

# Esperas (segundos) antes de cada consulta de estado; la última se repite. Cada
# consulta consume cuota. En live se usa lo que recomienda NOAA: 3 min, 2 min y
# después 1 min (una trayectoria suele tardar unos minutos).
HYSPLIT_POLL_SCHEDULE_SECONDS = tuple(
    int(part)
    for part in env_str(
        "HYSPLIT_POLL_SCHEDULE_SECONDS", "3,6,10" if _hysplit_mock else "180,120,60"
    ).split(",")
    if part.strip()
)
HYSPLIT_POLL_MAX_ATTEMPTS = env_int("HYSPLIT_POLL_MAX_ATTEMPTS", 20)

HYSPLIT_MOCK_QUEUED_SECONDS = env_int("HYSPLIT_MOCK_QUEUED_SECONDS", 4)
HYSPLIT_MOCK_RUNNING_SECONDS = env_int("HYSPLIT_MOCK_RUNNING_SECONDS", 10)
HYSPLIT_MOCK_FAILURE_RATE = env_float("HYSPLIT_MOCK_FAILURE_RATE", 0.0)

# Reanuda corridas en curso que hayan quedado sin seguimiento (p. ej., tras
# reiniciar el worker).
CELERY_BEAT_SCHEDULE["hysplit-resume-stalled-runs"] = {
    "task": "apps.hysplit.tasks.resume_stalled_runs_task",
    "schedule": timedelta(minutes=5),
}

# --- FIRMS (NASA) --------------------------------------------------------------

FIRMS_MAP_KEY = env_str("FIRMS_MAP_KEY")
FIRMS_BASE_URL = env_str("FIRMS_BASE_URL", "https://firms.modaps.eosdis.nasa.gov")
FIRMS_DEFAULT_SOURCES = env_list(
    "FIRMS_DEFAULT_SOURCES", ["VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "MODIS_NRT"]
)
FIRMS_MAX_DAYS = env_int("FIRMS_MAX_DAYS", 31)
FIRMS_MAX_AREA_DEG2 = env_float("FIRMS_MAX_AREA_DEG2", 900.0)
FIRMS_MAX_FEATURES = env_int("FIRMS_MAX_FEATURES", 20000)
FIRMS_RECENT_CACHE_SECONDS = env_int("FIRMS_RECENT_CACHE_SECONDS", 900)
FIRMS_PAST_CACHE_SECONDS = env_int("FIRMS_PAST_CACHE_SECONDS", 86400)
FIRMS_TIMEOUT_SECONDS = env_int("FIRMS_TIMEOUT_SECONDS", 60)
# Focos que se exportan con cada corrida: a menos de esta distancia (km) de alguna
# trayectoria, en las horas de la corrida. Criterio espacial, no causal.
FIRMS_RUN_BUFFER_KM = env_float("FIRMS_RUN_BUFFER_KM", 25.0)
# Radio máximo (km) que el usuario puede elegir en la interfaz para los puntos de calor
# y las estaciones cercanas a una corrida. Más radio implica más descargas de FIRMS y
# del portal SISAIRE (una a la vez); ver decisiones-tecnicas.md, sección 22.
RUN_BUFFER_MAX_KM = env_float("RUN_BUFFER_MAX_KM", 100.0)

# --- SISAIRE (IDEAM) -----------------------------------------------------------

# arcgis: capa oficial de estaciones del IDEAM. fixture: estaciones de ejemplo.
SISAIRE_MODE = env_str("SISAIRE_MODE", "arcgis").lower()
SISAIRE_ARCGIS_LAYER_URL = env_str(
    "SISAIRE_ARCGIS_LAYER_URL",
    "https://gis.ideam.gov.co/gis/rest/services/aplicaciones/Capas_Ideam_Consulta/FeatureServer/0",
)
SISAIRE_TIMEOUT_SECONDS = env_int("SISAIRE_TIMEOUT_SECONDS", 60)
SISAIRE_SYNC_INTERVAL = timedelta(hours=env_int("SISAIRE_SYNC_INTERVAL_HOURS", 24))

# Mediciones de las estaciones cercanas a cada corrida (ver decisiones-tecnicas.md, 16).
SISAIRE_STATION_BUFFER_KM = env_float("SISAIRE_STATION_BUFFER_KM", 25.0)
SISAIRE_POLLUTANTS = tuple(
    item.strip()
    for item in env_str("SISAIRE_POLLUTANTS", "PM10,PM2.5,O3,NO2,SO2,CO").split(",")
    if item.strip()
)
# Años cerrados: conjunto "Calidad del Aire en Colombia" del IDEAM en datos.gov.co.
SISAIRE_OPEN_DATA_URL = env_str(
    "SISAIRE_OPEN_DATA_URL", "https://www.datos.gov.co/resource/g4t8-zkc3.json"
)
# Año en curso: formulario de consultas del portal SISAIRE (sin API).
SISAIRE_PORTAL_URL = env_str("SISAIRE_PORTAL_URL", "https://sisaire.ideam.gov.co")
SISAIRE_PORTAL_PAUSE_SECONDS = env_float("SISAIRE_PORTAL_PAUSE_SECONDS", 1.0)
SISAIRE_PORTAL_BATCH_SIZE = env_int("SISAIRE_PORTAL_BATCH_SIZE", 15)
SISAIRE_PORTAL_LOCK_SECONDS = env_int("SISAIRE_PORTAL_LOCK_SECONDS", 900)
# Los días recientes del portal se vuelven a consultar (pueden llegar datos tardíos).
SISAIRE_RECENT_DAYS = env_int("SISAIRE_RECENT_DAYS", 3)
SISAIRE_RECENT_CACHE_HOURS = env_int("SISAIRE_RECENT_CACHE_HOURS", 6)
SISAIRE_RUN_LOCK_SECONDS = env_int("SISAIRE_RUN_LOCK_SECONDS", 1800)
SISAIRE_ERROR_TTL_SECONDS = env_int("SISAIRE_ERROR_TTL_SECONDS", 600)

CELERY_BEAT_SCHEDULE["sisaire-sync-stations"] = {
    "task": "apps.sisaire.tasks.sync_stations_task",
    "schedule": SISAIRE_SYNC_INTERVAL,
}

# --- Exportaciones --------------------------------------------------------------

# Carpeta donde se guardan los archivos generados (volumen "exports" en Docker).
EXPORTS_ROOT = env_str("EXPORTS_ROOT", str(BASE_DIR / "exports"))
# Máximo de corridas en una exportación combinada (el archivo se arma a pedido).
EXPORT_MAX_RUNS = env_int("EXPORT_MAX_RUNS", 20)

# --- Límites administrativos (DANE) --------------------------------------------

# Carpeta con las capas del MGN montada en el contenedor (ver data/README.md).
DANE_BOUNDARIES_DIR = env_str("DANE_BOUNDARIES_DIR", "/data/dane/MGN2021")
