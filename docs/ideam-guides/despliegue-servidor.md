# Despliegue de Air Tracker en un servidor

Guía para el área de infraestructura del IDEAM: cómo poner Air Tracker en un servidor o máquina virtual propia, con HTTPS, usando las imágenes ya compiladas que publica el repositorio. No hace falta compilar nada ni instalar Python o Node en el servidor.

Usa los mismos contenedores que la [instalación local en Windows](instalacion-local.md); solo cambian el acceso (dominio y HTTPS) y la forma de configurar.

## Requisitos del servidor

| Requisito | Detalle |
| --- | --- |
| Sistema | Linux de 64 bits (por ejemplo Ubuntu 22.04 o superior, o RHEL 9). |
| Docker | Docker Engine con el plugin Compose **2.24 o superior** (`docker compose version`). |
| Recursos | 4 vCPU, 8 GB de RAM y 20 GB de disco como punto de partida; crece con el histórico de corridas. |
| Red de entrada | Puertos 80 y 443. Dominio o subdominio y certificado SSL. |
| Red de salida | `apps.arl.noaa.gov`, `firms.modaps.eosdis.nasa.gov`, `gis.ideam.gov.co`, `sisaire.ideam.gov.co`, `www.datos.gov.co`, `ghcr.io` y `tile.openstreetmap.org` (este último lo usan los navegadores de los usuarios; se puede cambiar con `VITE_TILE_URL`). |
| Claves | Key de la READY Web API de NOAA a nombre del IDEAM y MAP_KEY de FIRMS. |

## 1. Obtener los archivos

```bash
git clone https://github.com/airtrackertpi/airtracker.git
cd airtracker/deploy
```

Solo se usan la carpeta `deploy/` y `nginx/production.conf`. Las imágenes se descargan de `ghcr.io/airtrackertpi/`.

## 2. Configurar `.env`

```bash
cp env.template .env
chmod 600 .env
```

Edite `.env`:

| Variable | Valor |
| --- | --- |
| `HYSPLIT_API_KEY` | Key de la READY Web API (obligatoria). |
| `FIRMS_MAP_KEY` | MAP_KEY de FIRMS. |
| `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` | Valores aleatorios largos, por ejemplo `openssl rand -base64 48 \| tr -d '/+='`. La contraseña de la base de datos no se puede cambiar después sin migrar los datos. |
| `DJANGO_ALLOWED_HOSTS` | El dominio y `backend`, por ejemplo `airtracker.ideam.gov.co,backend`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Agregar esta línea con el dominio, por ejemplo `https://airtracker.ideam.gov.co`. |
| `AIR_TRACKER_VERSION` | Agregar esta línea con la versión publicada que se va a usar, por ejemplo `1.0.0` (ver [Releases](https://github.com/airtrackertpi/airtracker/releases)). Sin ella se usa `latest`, que cambia con cada versión. |
| `GUNICORN_WORKERS` | 3 o más, según los usuarios simultáneos. |

Las demás variables (cuota, radios, tiempos) tienen valores por defecto; están explicadas en [.env.example](../../.env.example).

## 3. Límites del DANE

Copie los shapefiles del MGN 2021 en `deploy/data/dane/MGN2021/`: los archivos `.shp`, `.shx`, `.dbf`, `.prj` y `.cpg` de `MGN_DPTO_POLITICO` y `MGN_MPIO_POLITICO`. Hay dos fuentes:

- el archivo `dane-mgn2021.zip` de la versión [datos-dane](https://github.com/airtrackertpi/airtracker/releases/tag/datos-dane);
- el geoportal del DANE ([data/README.md](../../data/README.md)).

Con `DANE_LOAD_ON_START=true`, se cargan solos en el primer arranque (menos de un minuto).

## 4. Certificado y dominio

- Copie el certificado y su llave en `deploy/certs/fullchain.pem` y `deploy/certs/privkey.pem`.
- Si lo desea, cambie `server_name _;` por el dominio en `nginx/production.conf`.

## 5. Arrancar

```bash
docker compose -f compose.yml -f compose.server.yml up -d
docker compose -f compose.yml -f compose.server.yml ps
```

- `backend`, `db` y `redis` deben quedar *healthy*.
- `https://<dominio>/api/health/` debe responder `"status": "ok"`.

Cree un usuario para el panel de administración (`/admin/`, con la auditoría de llamadas y las corridas):

```bash
docker compose -f compose.yml -f compose.server.yml exec backend python manage.py createsuperuser
```

Para no repetir los `-f`, puede definir `export COMPOSE_FILE=compose.yml:compose.server.yml` en la sesión.

## Operación

| Tarea | Comando (con `COMPOSE_FILE` definido) |
| --- | --- |
| Ver estado | `docker compose ps` |
| Ver registros | `docker compose logs -f backend worker` |
| Reiniciar tras cambiar `.env` | `docker compose up -d` (recrea lo que cambió) |
| Actualizar de versión | Cambiar `AIR_TRACKER_VERSION` en `.env`, luego `docker compose pull` y `docker compose up -d`. Las migraciones se aplican solas al arrancar. |
| Respaldo de la base de datos | `docker compose exec db pg_dump -U air_tracker -Fc air_tracker > airtracker-$(date +%F).dump` |
| Restaurar un respaldo | `docker compose exec -T db pg_restore -U air_tracker -d air_tracker --clean < archivo.dump` |
| Detener | `docker compose stop` |

Los datos viven en volúmenes de Docker del proyecto `air-tracker-app`:

- `pgdata`: base de datos;
- `exports`: archivos exportados;
- `static`: archivos del panel de administración.

## Sin HTTPS (solo para pruebas en la intranet)

Sin `compose.server.yml`, la aplicación se publica por HTTP. Agregue a `.env` `AIR_TRACKER_BIND=0.0.0.0` y `HTTP_PORT=80`, y arranque con `docker compose up -d`. No se recomienda fuera de una red interna.

## Consideraciones de operación

- **Acceso:** la aplicación no maneja cuentas de usuario. Publíquela en la red interna del IDEAM. El panel de administración (`/admin/`) sí pide usuario y contraseña.
- **Key de NOAA:** el servidor usa una sola key de la READY Web API, así que **todos los usuarios comparten la cuota de 250 llamadas diarias**. La caché evita repetir corridas, y el indicador de cuota muestra el consumo del día ([decisiones-tecnicas.md, sección 19](../decisiones-tecnicas.md)).
- **Almacenamiento:** las exportaciones se guardan en el volumen `exports` del servidor; inclúyalo en los respaldos junto con la base de datos.

Detalle de las decisiones de esta forma de despliegue: [decisiones-tecnicas.md, sección 24](../decisiones-tecnicas.md#24-instalador-local-para-windows).
