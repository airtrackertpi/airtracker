# Air Tracker

Geovisor que reúne en un mismo mapa las trayectorias y retrotrayectorias del modelo HYSPLIT (NOAA), los focos de calor de FIRMS (NASA) y las estaciones de calidad del aire de SISAIRE (IDEAM). Se desarrolla para la Subdirección de Estudios Ambientales del IDEAM en el Taller de Proyectos Interdisciplinarios de la Universidad Nacional de Colombia (equipo 77).

> **Herramienta informativa.** Air Tracker superpone y presenta información de distintas fuentes. No constituye un pronunciamiento oficial del IDEAM ni hace análisis estadístico, correlación o atribución causal; la interpretación corresponde al usuario experto.

## Estado actual

| Componente | Estado |
| --- | --- |
| Mapa (tema oscuro), control de capas y origen por clic, municipio o coordenadas | Implementado |
| Focos de calor FIRMS | Cliente real (requiere `FIRMS_MAP_KEY`) |
| Estaciones SISAIRE | Datos de ejemplo (`SISAIRE_MODE=fixture`); el scraper está pendiente |
| Corridas HYSPLIT, caché y control de cuota | Implementado con cliente simulado (`HYSPLIT_MODE=mock`); faltan las credenciales de NOAA |
| Límites DANE (MGN 2021): búsqueda de municipios y divisiones atravesadas | Implementado (requiere cargar el shapefile, ver abajo) |
| Panel de atributos de entrada y salida de cada corrida | Implementado |
| Exportación a Shapefile, KMZ y GeoJSON | Implementado |
| Exportación a .tif | Pendiente (requiere corridas de dispersión) |

## Arranque rápido

Requisitos: Docker Desktop (Windows o macOS) o Docker Engine (Linux). Si nunca ha usado Docker, siga primero la [guía de instalación y uso](docs/guia-docker.md).

```powershell
Copy-Item .env.example .env      # en Linux o macOS: cp .env.example .env
# Edite .env y escriba su clave de FIRMS en FIRMS_MAP_KEY
docker compose up --build
```

Para buscar municipios y listar las divisiones que atraviesa cada trayectoria, cargue una vez los límites del DANE siguiendo [data/README.md](data/README.md):

```powershell
docker compose exec backend python manage.py load_dane_boundaries
```

Luego abra:

- Aplicación: <http://localhost:8080>
- Estado del sistema: <http://localhost:8080/api/health/>
- Administración: <http://localhost:8080/admin/>. Antes, cree un usuario con `docker compose exec backend python manage.py createsuperuser`.

## Arquitectura

```text
Navegador ──► Nginx ──┬──► frontend (React + Leaflet, Vite)
                      └──► backend (Django + DRF + GeoDjango, Gunicorn) ──► PostgreSQL + PostGIS
                                     │                                  └─► Redis (caché)
                                     └─► Celery worker / beat (Redis) ──► NOAA (READY API)
                                                                       └─► SISAIRE (scraper)
```

Cada fuente externa se usa a través de una interfaz con implementación real y simulada, elegida por variable de entorno (`HYSPLIT_MODE`, `SISAIRE_MODE`). La lógica de negocio solo conoce las interfaces.

## Estructura del repositorio

```text
air-tracker/
├── docker-compose.yml       Servicios de desarrollo
├── .env.example             Todas las variables de configuración, comentadas
├── docs/                    Especificaciones, decisiones técnicas, guías
├── data/                    Datos grandes fuera de git (límites DANE); ver data/README.md
├── nginx/                   default.conf (desarrollo) y production.conf (HTTPS)
├── backend/
│   ├── config/              Settings (variables de entorno), URLs, Celery
│   └── apps/
│       ├── core/            Salud, configuración, auditoría (ApiLog), utilidades GeoJSON
│       ├── hysplit/         Corridas: parámetros y caché, clientes (mock y real), tdump,
│       │                    cuota, tareas de Celery y endpoints
│       ├── firms/           Cliente FIRMS, almacenamiento y endpoint de focos de calor
│       ├── sisaire/         Proveedores de estaciones, sincronización y endpoint
│       ├── boundaries/      Límites DANE: carga del MGN, búsqueda de municipios
│       └── exports/         Exportación a Shapefile, KMZ y GeoJSON
└── frontend/src/
    ├── api/                 Cliente HTTP y tipos de la API
    ├── components/          Paneles, formulario, mapa
    ├── layers/              Capas de Leaflet (focos, estaciones, trayectorias)
    └── hooks/               Carga de datos y seguimiento de corridas
```

## API

| Método y ruta | Descripción |
| --- | --- |
| `GET /api/health/` | Estado de la base de datos y Redis, y modos activos. |
| `GET /api/config/` | Opciones y límites para la interfaz (datasets, fuentes FIRMS, precisión de la caché). |
| `GET /api/hotspots/?bbox=O,S,E,N&start=AAAA-MM-DD&end=AAAA-MM-DD&sources=...` | Focos de calor FIRMS en GeoJSON. |
| `GET /api/stations/[?bbox=O,S,E,N]` | Estaciones SISAIRE de la última carga válida en GeoJSON. |
| `POST /api/runs/` | Solicita una corrida. Responde 200 si viene de la caché y 202 si queda en cola o en curso. |
| `GET /api/runs/` | Histórico de corridas (paginado). |
| `GET /api/runs/{id}/` | Estado y parámetros de una corrida. |
| `GET /api/runs/{id}/trajectories/` | Trayectorias (líneas) y nodos en GeoJSON, con el resumen de salida en `metadata.summary` (distancia, altitudes, punto final, divisiones atravesadas). Responde 409 si la corrida no ha terminado. |
| `GET /api/runs/{id}/export/{shp\|kmz\|geojson}/` | Descarga de una corrida completada. |
| `GET /api/municipalities/?q=...` | Búsqueda de municipios del DANE sin distinguir tildes; devuelve su centroide. |
| `GET /api/municipalities/at/?lat=...&lon=...` | Municipio que contiene un punto. |
| `GET /api/hysplit/quota/` | Consumo del día de la cuota de NOAA. |

Ejemplo de solicitud de corrida (fecha y hora en UTC):

```json
{
  "latitude": 4.61, "longitude": -74.08,
  "start_date": "2025-02-10", "start_hour": 18,
  "direction": "backward", "duration_hours": 48,
  "heights_m": [500, 1000, 1500], "dataset": "GDAS1"
}
```

## Caché de corridas

Cada corrida se identifica por una llave calculada con sus parámetros normalizados. Si la llave ya tiene un resultado vigente, se sirve desde la base de datos sin llamar a NOAA; si hay una corrida idéntica en curso, la solicitud se asocia a ella.

**Las coordenadas se redondean a 2 decimales (≈ 1,1 km) antes de calcular la llave, para mejorar el aprovechamiento de la caché.** Se cambia con `HYSPLIT_COORD_DECIMALS` en `.env`. La justificación y el efecto de cambiarlo están en [docs/decisiones-tecnicas.md](docs/decisiones-tecnicas.md#1-redondeo-de-coordenadas-en-la-llave-de-caché).

## Configuración

Toda la configuración está en `.env` (copia de [.env.example](.env.example), donde cada variable está explicada). Las más importantes son:

| Variable | Valor por defecto | Uso |
| --- | --- | --- |
| `HYSPLIT_MODE` | `mock` | `mock` (simulado) o `live` (READY API, pendiente de credenciales). |
| `HYSPLIT_COORD_DECIMALS` | `2` | Precisión de las coordenadas en la llave de caché. |
| `HYSPLIT_FORECAST_TTL_HOURS` | `6` | Vigencia de corridas con pronóstico (GFS). |
| `HYSPLIT_DAILY_LIMIT` / `HYSPLIT_DAILY_RESERVE` | `250` / `30` | Cuota diaria de NOAA y reserva para corridas en curso. |
| `FIRMS_MAP_KEY` | vacío | Clave de FIRMS (obligatoria para ver focos de calor). |
| `SISAIRE_MODE` | `fixture` | `fixture` (ejemplo) o `scraper` (pendiente). |
| `HTTP_PORT` | `8080` | Puerto donde se publica la aplicación. |

Las claves nunca se suben al repositorio: `.env` está excluido en `.gitignore`.

## Pruebas y calidad

```powershell
docker compose exec backend pytest                 # pruebas del backend
docker compose exec backend ruff check .           # estilo y errores comunes (PEP 8)
docker compose exec frontend npm run typecheck     # TypeScript estricto
docker compose exec frontend npm run lint          # linter del frontend
```

## Pasar de datos simulados a reales

**HYSPLIT (cuando el IDEAM tenga la API key de NOAA):**

1. Leer el documento de autenticación que entrega NOAA y completar el envío de la key en `RealHysplitClient` (`backend/apps/hysplit/clients/live.py`) y en `get_hysplit_client`.
2. Retirar la verificación `hysplit.E003` (`backend/apps/hysplit/checks.py`).
3. En `.env`: `HYSPLIT_MODE=live` y `HYSPLIT_API_KEY=...`, y reiniciar backend y worker.

El resto del flujo (caché, seguimiento, lectura del `tdump`, almacenamiento y visualización) no cambia.

**SISAIRE (cuando se integre el scraper):**

1. Implementar `ScraperSisaireProvider.fetch_stations` (`backend/apps/sisaire/providers/scraper.py`) para que convierta la salida del scraper en `StationRecord`.
2. En `.env`: `SISAIRE_MODE=scraper`. La validación, la conservación de la última carga válida y la ejecución programada ya están resueltas.

## Documentación

- [Guía de instalación y uso de Docker](docs/guia-docker.md)
- [Decisiones técnicas](docs/decisiones-tecnicas.md)
- [Especificaciones de diseño](docs/especificaciones-de-diseno.md)
- [Guía oficial de la READY Web API (NOAA)](docs/READY_Web_API_User_Guide_v0.7.0.pdf)

## Licencia

El software será de código abierto; la licencia está por definir con el IDEAM.
