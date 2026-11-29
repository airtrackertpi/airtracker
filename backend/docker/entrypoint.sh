#!/bin/sh
# Punto de entrada de la imagen del backend.
# Uso: entrypoint.sh web | worker | beat | <cualquier otro comando>
set -e

case "$1" in
  web)
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput --verbosity 0
    # Carga inicial de estaciones; luego Celery Beat las actualiza periódicamente.
    python manage.py sync_stations --if-empty \
      || echo "Aviso: no se pudieron cargar las estaciones SISAIRE."
    # Instalación local y servidor: carga los límites del DANE en el primer
    # arranque si los shapefiles están en /data (ver data/README.md).
    if [ "${DANE_LOAD_ON_START:-false}" = "true" ]; then
      python manage.py load_dane_boundaries --if-empty \
        || echo "Aviso: no se pudieron cargar los límites del DANE."
    fi
    RELOAD=""
    if [ "${GUNICORN_RELOAD:-false}" = "true" ]; then
      RELOAD="--reload"
    fi
    exec gunicorn config.wsgi:application \
      --bind 0.0.0.0:8000 \
      --workers "${GUNICORN_WORKERS:-3}" \
      --timeout 120 \
      --access-logfile - \
      $RELOAD
    ;;
  worker)
    exec celery -A config worker --loglevel=INFO
    ;;
  beat)
    exec celery -A config beat --loglevel=INFO --schedule /tmp/celerybeat-schedule
    ;;
  *)
    exec "$@"
    ;;
esac
