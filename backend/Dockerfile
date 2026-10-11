FROM python:3.12-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_STATIC_ROOT=/var/www/static \
    EXPORTS_ROOT=/var/www/exports

# Librerías geoespaciales que requiere GeoDjango (GDAL, GEOS y PROJ).
RUN apt-get update \
    && apt-get install -y --no-install-recommends binutils gdal-bin libproj-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./
# Las dependencias de desarrollo (pytest, ruff) se omiten con INSTALL_DEV=false.
ARG INSTALL_DEV=true
RUN pip install -r requirements.txt \
    && if [ "$INSTALL_DEV" = "true" ]; then pip install -r requirements-dev.txt; fi

COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh \
    && chmod +x /usr/local/bin/entrypoint.sh

COPY . .

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /var/www/static /var/www/exports \
    && chown -R app:app /app /var/www/static /var/www/exports
USER app

EXPOSE 8000
ENTRYPOINT ["entrypoint.sh"]
CMD ["web"]
