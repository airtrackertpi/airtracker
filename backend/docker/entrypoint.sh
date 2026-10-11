#!/bin/sh
# Punto de entrada de la imagen del backend.
# Uso: entrypoint.sh web | worker | beat | <cualquier otro comando>
set -e

case "$1" in
  web)
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput --verbosity 0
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
