# Air Tracker

Geovisor web que reúne en un mismo mapa las **trayectorias y retrotrayectorias del modelo HYSPLIT** (NOAA), los **puntos de calor de FIRMS** (NASA) y las **estaciones de calidad del aire de SISAIRE** (IDEAM). También identifica los departamentos y municipios del DANE que atraviesa cada trayectoria y exporta los resultados a formatos SIG.

Se desarrolla para la Subdirección de Estudios Ambientales del IDEAM en el Taller de Proyectos Interdisciplinarios (TPI) de la Universidad Nacional de Colombia, equipo 77. Está dirigido a personal técnico con conocimiento en calidad del aire.

> **Herramienta informativa.** Air Tracker superpone y presenta información de distintas fuentes. No constituye un pronunciamiento oficial del IDEAM ni hace análisis estadístico, correlación, puntuaciones ni atribución causal; la interpretación corresponde al usuario experto.

## Contenido

1. [Qué hace](#qué-hace)
2. [Estado actual](#estado-actual)
3. [Instalación](#instalación) ([en Windows con el instalador](#en-windows-con-el-instalador), [en un servidor](#en-un-servidor), [para desarrollo](#instalación-local-paso-a-paso))
4. [Uso de la aplicación](#uso-de-la-aplicación)
5. [Arquitectura](#arquitectura)
6. [Estructura del repositorio](#estructura-del-repositorio)
7. [API REST](#api-rest)
8. [Configuración](#configuración)
9. [Desarrollo](#desarrollo)
10. [Pasar de datos simulados a reales](#pasar-de-datos-simulados-a-reales)
11. [Solución de problemas](#solución-de-problemas)
12. [Documentación](#documentación)

## Qué hace

- **Origen de la trayectoria de tres formas:** clic en el mapa, búsqueda de un municipio del DANE o coordenadas escritas.
- **Corridas HYSPLIT**: trayectorias (forward) y retrotrayectorias (backward):
  - hasta 3 alturas iniciales, entre 1 y 120 horas;
  - datasets GDAS1 (archivo histórico), GFS y GFS 0,25° (pronóstico).
- **Estado de cada solicitud** en tiempo real: en cola, calculando, completada o error.
- **Caché de corridas:**
  - una consulta repetida se responde desde la base de datos sin gastar la cuota diaria de NOAA (250 llamadas);
  - dos solicitudes idénticas simultáneas comparten la misma corrida.
- **Tabla de atributos** de cada corrida:
  - parámetros de entrada;
  - por altura: distancia recorrida, altitudes, punto final, y departamentos y municipios atravesados;
  - todos los nodos de la trayectoria.
- **Capas independientes:** puntos de calor FIRMS del área visible y del rango de fechas elegido, y estaciones SISAIRE.
- **Exportación** a Shapefile, KMZ (Google Earth) y GeoJSON, en WGS 84 y con diccionario de campos.
- **Histórico** para reabrir corridas anteriores, e **indicador de la cuota** diaria de NOAA.
- **Auditoría** de cada llamada a servicios externos.

## Estado actual

| Componente | Estado |
| --- | --- |
| Mapa, capas, origen por clic, municipio o coordenadas, tabla de atributos | Funcional |
| Flechas de dirección, perfil vertical ligado al mapa y marca de pronóstico (GFS) | Funcional |
| Coordenadas en grados, minutos y segundos; filtros por trayectoria, departamento y horas | Funcional |
| Exportación de varias corridas en un archivo, con nombre legible y municipio por nodo | Funcional |
| Puntos de calor FIRMS | **Datos reales** (requiere una clave gratuita, `FIRMS_MAP_KEY`) |
| Límites DANE (MGN 2021): búsqueda de municipios y divisiones atravesadas | Funcional (requiere descargar y cargar el shapefile; paso 3 de la instalación) |
| Corridas HYSPLIT, caché, estados y cuota | Funcional con la **READY Web API real** (`HYSPLIT_MODE=live`, key de NOAA en `.env`) o con el **cliente simulado** (`HYSPLIT_MODE=mock`) para pruebas sin consumir cuota. |
| Varias corridas abiertas a la vez y carga de corridas en lote desde Excel | Funcional |
| Instalador de Windows y despliegue en servidor con imágenes publicadas | Funcional ([instalación local](docs/ideam-guides/instalacion-local.md), [servidor](docs/ideam-guides/despliegue-servidor.md)) |
| Estaciones SISAIRE | **Datos reales** de la capa pública de estaciones del IDEAM (`SISAIRE_MODE=arcgis`), actualizados una vez al día. |
| Mediciones SISAIRE de las estaciones cercanas a cada corrida | **Datos reales**: datos.gov.co para los años cerrados y portal SISAIRE para el año en curso. Se muestran en el panel inferior y se incluyen en las exportaciones. |
| Exportación a Shapefile, KMZ y GeoJSON | Funcional: trayectorias, nodos, estaciones SISAIRE con sus mediciones y puntos de calor FIRMS cercanos |

**En modo simulado (`HYSPLIT_MODE=mock`), las trayectorias no tienen valor meteorológico.** Las genera Air Tracker para probar el sistema de punta a punta. La interfaz, la base de datos y los archivos exportados las marcan siempre como *simuladas*.

## Instalación

Hay tres formas de instalar Air Tracker. Las tres usan contenedores Docker.

### En Windows con el instalador

Es para usar Air Tracker en un computador con Windows, sin código ni terminal.

1. Instale Docker Desktop u otro compatible. Es un requisito: el instalador no lo incluye.
2. Descargue `AirTracker-Setup-X.Y.Z.exe` de [Releases](https://github.com/airtrackertpi/airtracker/releases) y ejecútelo.
3. Escriba la key de HYSPLIT (NOAA) y la MAP_KEY de FIRMS en la ventana que aparece al final.

Guía completa: [docs/ideam-guides/instalacion-local.md](docs/ideam-guides/instalacion-local.md). Cómo se genera cada versión: [docs/publicar-version.md](docs/publicar-version.md).

### En un servidor

Usa las mismas imágenes publicadas, con HTTPS ([deploy/compose.yml](deploy/compose.yml) y [deploy/compose.server.yml](deploy/compose.server.yml)). Guía para el área de infraestructura: [docs/ideam-guides/despliegue-servidor.md](docs/ideam-guides/despliegue-servidor.md).

## Instalación local paso a paso

Esta es la instalación **para desarrollo**: compila desde el código y recarga los cambios en caliente. Todo el sistema corre en contenedores Docker: no hace falta instalar Python, Node, PostgreSQL ni GDAL en el equipo.

### Requisitos

| Requisito | Detalle |
| --- | --- |
| Docker | Docker Desktop (Windows o macOS) o Docker Engine con el plugin Compose (Linux). **Si nunca lo ha instalado, siga la [guía de Docker](docs/guia-docker.md).** |
| Git | Para clonar el repositorio. |
| Equipo | 8 GB de RAM como mínimo (16 GB recomendados) y unos 10 GB libres en disco. |
| Red | Internet para descargar las imágenes la primera vez y consultar FIRMS y los mapas base. |
| Puerto | El 8080 libre (se puede cambiar con `HTTP_PORT` en `.env`). |

### 1. Clonar el repositorio

```powershell
git clone https://github.com/airtrackertpi/airtracker.git
cd airtracker
```

### 2. Crear el archivo de configuración `.env`

```powershell
Copy-Item .env.example .env      # en Linux o macOS: cp .env.example .env
```

Abra `.env` con un editor y ajuste:

1. **`FIRMS_MAP_KEY`:** su clave gratuita de FIRMS. Se solicita en <https://firms.modaps.eosdis.nasa.gov/api/map_key/> con un correo electrónico y llega en minutos. Sin ella, la capa de puntos de calor muestra un aviso y el resto funciona.
2. **`POSTGRES_PASSWORD`** y **`DJANGO_SECRET_KEY`:** cámbielas por valores propios. En un equipo de desarrollo los de ejemplo sirven, pero nunca en un servidor.

Las demás variables tienen valores por defecto adecuados para desarrollo y están explicadas en el mismo archivo. **`.env` contiene claves: no lo suba al repositorio** (ya está excluido en `.gitignore`).

### 3. Descargar los límites del DANE (recomendado)

Los límites de departamentos y municipios se usan para buscar municipios y para listar las divisiones que atraviesa cada trayectoria. Pesan demasiado para el repositorio, así que se descargan aparte:

1. En <https://www.dane.gov.co/files/geoportal-provisional/>, descargue **"Marco geoestadístico nacional MGN2021"** (ShapeFile, unos 2,9 GB) y descomprímalo.
2. Cree la carpeta `data/dane/MGN2021/` dentro del proyecto.
3. De la carpeta `ADMINISTRATIVO/` de la descarga, copie a `data/dane/MGN2021/` los archivos `.shp`, `.shx`, `.dbf`, `.prj` y `.cpg` de **`MGN_DPTO_POLITICO`** y **`MGN_MPIO_POLITICO`** (10 archivos, unos 110 MB). El resto de la descarga no se usa.

Puede omitir este paso. En ese caso, la búsqueda por municipio queda deshabilitada y no se listan las divisiones atravesadas. Detalles en [data/README.md](data/README.md).

### 4. Construir y arrancar

```powershell
docker compose up --build -d
```

La primera vez tarda varios minutos: descarga las imágenes base e instala las dependencias. Al arrancar, el backend aplica las migraciones de la base de datos y carga las estaciones de ejemplo.

Compruebe que los siete servicios estén arriba (`backend`, `db` y `redis` deben decir *healthy*):

```powershell
docker compose ps
```

### 5. Cargar los límites del DANE en la base de datos

Si hizo el paso 3, ejecute esto una sola vez (tarda unos segundos):

```powershell
docker compose exec backend python manage.py load_dane_boundaries
```

Debe responder: `33 departamentos y 1121 municipios cargados`.

### 6. Crear un usuario administrador

Este usuario sirve para el panel de administración (auditoría de llamadas, corridas, estaciones):

```powershell
docker compose exec backend python manage.py createsuperuser
```

### 7. Abrir la aplicación

| Dirección | Qué es |
| --- | --- |
| <http://localhost:8080> | La aplicación |
| <http://localhost:8080/api/health/> | Estado del sistema. Debe responder `"status": "ok"`. |
| <http://localhost:8080/admin/> | Panel de administración |

### Comandos del día a día

| Tarea | Comando |
| --- | --- |
| Arrancar | `docker compose up -d` |
| Detener (sin borrar datos) | `docker compose stop` |
| Ver registros | `docker compose logs -f backend worker` |
| Actualizar tras un `git pull` | `docker compose up -d --build` |
| Borrar todo, **incluida la base de datos** | `docker compose down -v` |

La [guía de Docker](docs/guia-docker.md) explica estos y otros comandos, y cuándo reiniciar o reconstruir cada servicio.

## Uso de la aplicación

El manual completo para usuarios está en [docs/ideam-guides/manual-de-usuario.md](docs/ideam-guides/manual-de-usuario.md). Este es un resumen:

1. **Origen.** En el panel izquierdo, elija una pestaña:
   - **Clic en mapa:** haga clic en el punto deseado.
   - **Municipio:** escriba el nombre. No importan las tildes, y puede agregar el departamento para distinguir homónimos, por ejemplo "rionegro antioquia". El origen queda en el centroide del municipio.
   - **Lat / Lon:** escriba las coordenadas en grados decimales. Acepta coma o punto.

   El mapa se centra en el origen y se muestra a qué municipio pertenece.
2. **Parámetros de la corrida:**
   - fecha y hora de inicio en **UTC**; se muestra su equivalente en hora de Colombia;
   - dirección, duración, hasta 3 alturas y dataset.

   Cada opción tiene un ícono **?** con su explicación.
3. **Calcular trayectoria.** El panel de estado muestra *en cola → calculando → completada*. Si la consulta ya se había resuelto, se responde al instante desde la caché.
4. **Resultados:**
   - En el mapa, una línea por altura: roja, azul y verde, como en los gráficos de HYSPLIT.
   - Al hacer clic en un nodo, se ven su fecha, hora, altitud y presión.
   - Abajo se abre la **tabla de atributos**, con la entrada, la salida por altura y todos los puntos. Su altura se cambia arrastrando el borde superior.
5. **Puntos de calor.** Sin corrida abierta se ven los de hoy y ayer en el área visible. Al abrir una corrida, la capa pasa sola a las fechas de la corrida (con las fuentes SP o NRT que correspondan), y los puntos de calor a menos del radio elegido de la trayectoria se resaltan con borde oscuro.
   - **Radio de búsqueda:** en el panel de estado de la corrida se ajusta, por separado, la distancia a la trayectoria de los puntos de calor y de las estaciones SISAIRE (25 km por defecto, hasta `RUN_BUFFER_MAX_KM`). El mapa, el resumen, la tabla de estaciones y las exportaciones se actualizan con el radio elegido.
   - Las estaciones dentro del radio se resaltan en el mapa con borde oscuro; su ventana trae la distancia, el número de mediciones y el botón **Ver valores en la tabla**.
6. **Exportar.** Use los botones **Shapefile, KMZ y GeoJSON** en la barra de la tabla de atributos.
7. **Histórico.** Las corridas guardadas se reabren con **Abrir** y se filtran por fecha de inicio, dirección y municipio de origen; **Cargar más** trae las anteriores. **Cerrar corrida**, en el panel de estado, deja la vista como al entrar. El indicador de cuota muestra las llamadas a NOAA del día.

El control de capas (esquina superior derecha del mapa) activa o desactiva puntos de calor, estaciones y trayectorias.

## Arquitectura

```text
Navegador ──► Nginx ──┬──► frontend (React + Leaflet, TypeScript, Vite)
                      └──► backend (Django + DRF + GeoDjango, Gunicorn)
                                │       ├──► PostgreSQL + PostGIS (corridas, puntos de calor, estaciones, límites DANE)
                                │       ├──► Redis (caché)
                                │       ├──► FIRMS (NASA)
                                │       └──► Capa de estaciones SISAIRE (ArcGIS del IDEAM)
                                └──► Celery worker y beat (cola en Redis)
                                        ├──► READY Web API de NOAA (HYSPLIT)
                                        └──► Capa de estaciones SISAIRE (sincronización diaria)
```

| Servicio | Función |
| --- | --- |
| `nginx` | Punto de entrada (puerto 8080). Sirve el frontend y envía `/api` y `/admin` al backend. |
| `frontend` | Interfaz React con Leaflet (servidor de desarrollo de Vite). |
| `backend` | API REST, lógica de negocio, caché y exportaciones. |
| `worker` | Tareas asíncronas: envío y seguimiento de corridas HYSPLIT. |
| `beat` | Tareas programadas: sincronización de estaciones y reanudación de corridas detenidas. |
| `db` | PostgreSQL con PostGIS. |
| `redis` | Caché y cola de tareas. |

**Adaptadores.** Cada fuente externa se usa a través de una interfaz con una implementación real y otra simulada, elegida con variables de entorno (`HYSPLIT_MODE=mock|live`, `SISAIRE_MODE=arcgis|fixture`). La lógica de negocio solo conoce las interfaces, así que pasar a los servicios reales es cuestión de configuración.

**Caché de corridas.** Cada corrida se identifica con una llave calculada a partir de sus parámetros normalizados. Las coordenadas se redondean a 2 decimales (≈ 1,1 km) para aprovechar mejor la caché; se configura con `HYSPLIT_COORD_DECIMALS`. Las corridas con datos de archivo (GDAS1) sobre fechas pasadas no vencen; las de pronóstico (GFS) vencen según `HYSPLIT_FORECAST_TTL_HOURS`. La justificación de estas y otras decisiones está en [docs/decisiones-tecnicas.md](docs/decisiones-tecnicas.md).

## Estructura del repositorio

```text
airtracker/
├── README.md                Este archivo
├── CLAUDE.md                Contexto del proyecto para asistentes de código
├── docker-compose.yml       Servicios de desarrollo
├── deploy/                  Imágenes publicadas: compose de instalación local y servidor,
│                            imagen web, plantilla .env e instalador de Windows (windows/)
├── .github/workflows/       Publicación de versiones (imágenes e instalador)
├── .env.example             Todas las variables de configuración, explicadas
├── docs/                    Especificaciones, decisiones técnicas, guía de Docker, guía de la READY API
├── data/                    Datos grandes fuera de git (límites DANE); ver data/README.md
├── nginx/                   default.conf (desarrollo), app.conf (imagen web) y production.conf (HTTPS)
├── backend/                 Django
│   ├── config/              Settings (desde variables de entorno), URLs, Celery
│   └── apps/
│       ├── core/            Salud, configuración, auditoría (ApiLog), utilidades GeoJSON
│       ├── hysplit/         Corridas: parámetros y caché, clientes (simulado y real), lectura
│       │                    del tdump, cuota, resumen de salida, tareas y endpoints
│       ├── firms/           Cliente FIRMS, almacenamiento y endpoint de puntos de calor
│       ├── sisaire/         Proveedores de estaciones, sincronización y endpoint
│       ├── boundaries/      Límites DANE: carga del MGN y búsqueda de municipios
│       └── exports/         Exportación a Shapefile, KMZ y GeoJSON
└── frontend/src/            React + TypeScript
    ├── api/                 Cliente HTTP y tipos de la API
    ├── components/          Paneles, formularios, mapa, tabla de atributos
    ├── layers/              Capas de Leaflet (puntos de calor, estaciones, trayectorias)
    ├── hooks/               Carga de datos y seguimiento de corridas
    └── help.ts              Textos de los íconos de ayuda "?"
```

## API REST

| Método y ruta | Descripción |
| --- | --- |
| `GET /api/health/` | Estado de la base de datos y Redis, y modos activos. |
| `GET /api/config/` | Opciones y límites para la interfaz (datasets, fuentes FIRMS, precisión de la caché, límites DANE cargados). |
| `GET /api/hotspots/?bbox=O,S,E,N&start=AAAA-MM-DD&end=AAAA-MM-DD&sources=...` | Puntos de calor FIRMS en GeoJSON. |
| `GET /api/stations/[?bbox=O,S,E,N]` | Estaciones SISAIRE de la última carga válida, en GeoJSON. |
| `GET /api/municipalities/?q=...` | Búsqueda de municipios del DANE (sin distinguir tildes); devuelve su centroide. |
| `GET /api/municipalities/at/?lat=...&lon=...` | Municipio que contiene un punto. |
| `POST /api/runs/` | Solicita una corrida. Responde 200 si viene de la caché y 202 si queda en cola o en curso. |
| `GET /api/runs/` | Histórico de corridas (paginado). |
| `GET /api/runs/{id}/` | Estado y parámetros de una corrida. |
| `GET /api/runs/{id}/trajectories/` | Trayectorias y nodos en GeoJSON, con el resumen de salida (incluido el archivo meteorológico usado) en `metadata.summary`. Responde 409 si la corrida no ha terminado. |
| `GET /api/runs/{id}/hotspots/[?buffer_km=25]` | Puntos de calor FIRMS cercanos a la corrida, en sus horas. |
| `GET /api/runs/{id}/stations/[?buffer_km=25]` | Estaciones SISAIRE cercanas a la corrida con sus mediciones horarias. |
| `GET /api/runs/{id}/export/{shp\|kmz\|geojson}/[?hotspots_km=25&stations_km=25]` | Descarga de una corrida completada, con los radios elegidos. |
| `GET /api/runs/export/{shp\|kmz\|geojson}/?ids=3,6,8[&hotspots_km=…&stations_km=…]` | Varias corridas completadas en un solo archivo (hasta `EXPORT_MAX_RUNS`). |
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

## Configuración

Toda la configuración se hace con variables de entorno en `.env`. En [.env.example](.env.example) cada variable está explicada. Las principales:

| Variable | Por defecto | Uso |
| --- | --- | --- |
| `FIRMS_MAP_KEY` | vacío | Clave de FIRMS; sin ella no se muestran puntos de calor. |
| `HYSPLIT_MODE` | `mock` | `mock` (simulado) o `live` (READY Web API; requiere `HYSPLIT_API_KEY`). |
| `HYSPLIT_COORD_DECIMALS` | `2` | Decimales de las coordenadas en la llave de caché (2 ≈ 1,1 km). |
| `HYSPLIT_FORECAST_TTL_HOURS` | `6` | Vigencia en caché de las corridas con pronóstico (GFS). |
| `HYSPLIT_DAILY_LIMIT` / `HYSPLIT_DAILY_RESERVE` | `250` / `30` | Cuota diaria de NOAA y llamadas reservadas para terminar corridas en curso. |
| `HYSPLIT_RUNS_THROTTLE_RATE` | `30/hour` | Máximo de solicitudes de corridas por dirección IP. |
| `SISAIRE_STATION_BUFFER_KM` | `25` | Radio por defecto: distancia máxima de una estación a la trayectoria para incluir sus mediciones. |
| `FIRMS_RUN_BUFFER_KM` | `25` | Radio por defecto: distancia máxima de un punto de calor a la trayectoria. |
| `RUN_BUFFER_MAX_KM` | `100` | Radio máximo que el usuario puede elegir en la interfaz para ambos. |
| `SISAIRE_POLLUTANTS` | `PM10,PM2.5,O3,NO2,SO2,CO` | Contaminantes cuyas mediciones se traen. |
| `SISAIRE_MODE` | `arcgis` | `arcgis` (capa oficial de estaciones del IDEAM) o `fixture` (datos de ejemplo, sin conexión). |
| `HTTP_PORT` | `8080` | Puerto donde se publica la aplicación. |
| `VITE_TILE_URL` | OpenStreetMap | Mapa base; en los servidores del IDEAM puede requerirse otro proveedor. |

Después de cambiar `.env`, aplique los cambios con `docker compose up -d --force-recreate`.

## Desarrollo

### Pruebas y calidad

```powershell
docker compose exec backend pytest                 # pruebas del backend (usan PostGIS)
docker compose exec backend ruff check .           # estilo PEP 8 y errores comunes
docker compose exec backend ruff format --check .  # formato
docker compose exec frontend npm run typecheck     # TypeScript estricto
docker compose exec frontend npm run lint          # linter del frontend (oxlint)
```

Mientras los contenedores corren, los cambios en el código se ven solos: el backend se recarga y el frontend se actualiza en el navegador. Los cambios en tareas de Celery requieren `docker compose restart worker beat`.

### Cambios en el modelo de datos

```powershell
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate
```

### Convenciones

- **Idioma:** identificadores de código en inglés; textos de interfaz, documentación y mensajes de commit en español.
- **Python:** PEP 8 (verificado con ruff), type hints y pruebas con pytest.
- **Frontend:** TypeScript estricto.
- **Coordenadas y exportaciones:** WGS 84 (EPSG:4326).
- **Configuración y secretos:** variables de entorno. Mantenga `.env.example` al día y **nunca suba claves al repositorio**.
- **Commits:** pequeños y frecuentes. No agregue dependencias sin justificarlas; registre las decisiones en [docs/decisiones-tecnicas.md](docs/decisiones-tecnicas.md).
- **Alcance:** la aplicación **solo superpone y presenta información**. No se agregan análisis estadísticos, correlaciones, puntuaciones ni atribuciones causales (decisión del IDEAM).

## Pasar de datos simulados a reales

**HYSPLIT con la API key de NOAA** (se solicita a arl.webmaster@noaa.gov):

1. En `.env` (nunca en git), poner `HYSPLIT_MODE=live` y `HYSPLIT_API_KEY=<la key>`.
2. Recrear los contenedores: `docker compose up -d --force-recreate backend worker beat`.
3. Verificar: `docker compose exec backend python manage.py check` no debe mostrar errores `hysplit.*`.

La key se envía en el encabezado `Ready-API-Key` ([backend/apps/hysplit/clients/live.py](backend/apps/hysplit/clients/live.py)). La caché, el seguimiento, la lectura del `tdump`, la tabla de atributos y las exportaciones no cambian. Cada corrida nueva consume unas 3 a 5 llamadas de las 250 diarias (envío, consultas de estado y descarga); las repetidas salen de la caché sin consumir cuota.

**SISAIRE ya usa datos reales.** Las estaciones vienen de la capa pública "Estaciones Calidad del Aire" del IDEAM (`SISAIRE_MODE=arcgis`, sin credenciales). La herramienta de scraping prevista inicialmente se descartó; las razones están en [docs/especificaciones-de-diseno.md](docs/especificaciones-de-diseno.md#613-registro-de-cambios-al-diseño) (sección 6.13). Para trabajar sin conexión, use `SISAIRE_MODE=fixture` (estaciones de ejemplo).

Si se cambia de modo, el siguiente arranque del backend carga la nueva fuente. Para forzar una sincronización: `docker compose exec backend python manage.py sync_stations`.

## Solución de problemas

| Síntoma | Solución |
| --- | --- |
| `docker` no se reconoce en la terminal | Abra una terminal nueva o reinicie VS Code después de instalar Docker. |
| `Cannot connect to the Docker daemon` | Abra Docker Desktop y espere a que el motor esté en ejecución. |
| `port is already allocated` | Otro programa usa el 8080: cambie `HTTP_PORT` en `.env`. |
| La capa de puntos de calor dice "FIRMS no está configurado" | Falta `FIRMS_MAP_KEY` en `.env`; luego `docker compose up -d --force-recreate`. |
| La pestaña Municipio dice que los límites no están cargados | Haga los pasos 3 y 5 de la instalación. |
| `exec ... entrypoint.sh: no such file or directory` | Finales de línea de Windows: `git add --renormalize .` y `docker compose build`. |
| El backend no arranca | Revise `docker compose logs backend`; suele ser un valor inválido en `.env`. |

Más casos en la [guía de Docker](docs/guia-docker.md#8-problemas-frecuentes).

## Documentación

| Documento | Contenido |
| --- | --- |
| [docs/ideam-guides/manual-de-usuario.md](docs/ideam-guides/manual-de-usuario.md) | Manual de uso de la aplicación, para usuarios del IDEAM. |
| [docs/ideam-guides/instalacion-local.md](docs/ideam-guides/instalacion-local.md) | Instalación en Windows con el instalador, para usuarios del IDEAM. |
| [docs/ideam-guides/despliegue-servidor.md](docs/ideam-guides/despliegue-servidor.md) | Despliegue en un servidor con HTTPS, para el área de infraestructura. |
| [docs/publicar-version.md](docs/publicar-version.md) | Cómo se publican las imágenes y el instalador de cada versión. |
| [docs/guia-docker.md](docs/guia-docker.md) | Instalación de Docker en Windows y uso diario con este proyecto. |
| [docs/decisiones-tecnicas.md](docs/decisiones-tecnicas.md) | Decisiones de implementación y su justificación (caché, cuota, FIRMS, DANE, exportación). |
| [docs/especificaciones-de-diseno.md](docs/especificaciones-de-diseno.md) | Requisitos, arquitectura, riesgos y criterios de aceptación. |
| [docs/READY_Web_API_User_Guide_v0.7.0.pdf](docs/READY_Web_API_User_Guide_v0.7.0.pdf) | Guía oficial de la READY Web API de NOAA. |
| [data/README.md](data/README.md) | Descarga y carga de los límites del DANE. |

## Fuentes de datos

- **Trayectorias:** modelo HYSPLIT de NOAA Air Resources Laboratory, mediante la READY Web API, con la key de NOAA de cada instalación.
- **Puntos de calor:** NASA FIRMS (Fire Information for Resource Management System), sensores VIIRS y MODIS.
- **Estaciones de calidad del aire:** SISAIRE, IDEAM.
- **Límites administrativos:** DANE, Marco Geoestadístico Nacional 2021.
- **Mapa base:** © colaboradores de OpenStreetMap.

## Licencia

Software de código abierto desarrollado en el Taller de Proyectos Interdisciplinarios de la Universidad Nacional de Colombia para el IDEAM, publicado bajo la [licencia MIT](LICENSE).

Los datos que la aplicación consulta tienen sus propias condiciones de uso: NOAA (HYSPLIT), NASA FIRMS, IDEAM (SISAIRE y datos.gov.co, CC BY-SA 4.0), DANE y OpenStreetMap. Citen la fuente al usar los resultados.
