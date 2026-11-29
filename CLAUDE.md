# Air Tracker — contexto del proyecto

Proyecto del Taller de Proyectos Interdisciplinarios (TPI), Universidad Nacional de Colombia, equipo 77, para la Subdirección de Estudios Ambientales del IDEAM.

## Qué es

Aplicación web interactiva (geovisor) que muestra en un solo mapa:
- Trayectorias (forward) y retrotrayectorias (backward) del modelo HYSPLIT (NOAA), calculadas vía la READY Web API.
- Focos de calor / incendios activos de FIRMS (NASA).
- Estaciones de calidad del aire de SISAIRE (IDEAM).

Además identifica los departamentos y municipios (DANE) que atraviesa una trayectoria y exporta resultados a SIG (.shp, .kmz, .tif).

**Usuarios:** personal técnico con conocimiento previo en calidad del aire (no ciudadanía general). La app se desplegará en servidores propios del IDEAM.

## Lo que la app NO hace (decisión explícita del IDEAM)

- Solo superpone y presenta información. No hace análisis estadístico, correlación, puntuaciones, atribución causal ni diagnósticos automáticos. Esa interpretación es del usuario experto.
- Debe mostrar un aviso visible de que es una herramienta informativa y no un pronunciamiento oficial.
- El software es de código abierto.

## Arquitectura decidida

Aplicación desacoplada: frontend SPA + API REST, todo en contenedores (docker-compose).

| Capa | Tecnología |
| --- | --- |
| Frontend | React + Leaflet (TypeScript + Vite) |
| Proxy / servidor web | Nginx (HTTPS, sirve el frontend, enruta `/api`) |
| Backend | Python + Django + Django REST Framework + GeoDjango |
| Servidor de aplicación | Gunicorn |
| Tareas asíncronas | Celery + Redis (y Celery Beat para tareas programadas) |
| Base de datos | PostgreSQL + PostGIS |
| Procesamiento geoespacial | GDAL, GeoPandas, Rasterio |
| Archivos exportados | Disco local o MinIO (por definir con el IDEAM) |

**Por qué Django (no FastAPI):** GeoDjango da consultas espaciales nativas sobre PostGIS, trae panel de administración, autenticación y migraciones. La asincronía con NOAA la maneja Celery, no el framework web.

## Servicios externos y su estado

### HYSPLIT — READY Web API (NOAA/ARL) — KEY DEL PROYECTO (UNAL) DESDE EL 10 DE NOVIEMBRE DE 2026
- `RealHysplitClient` envía la key en el encabezado `Ready-API-Key` (`HYSPLIT_MODE=live`, `HYSPLIT_API_KEY` en `.env`). El cliente simulado sigue disponible para pruebas sin consumir cuota.
- La guía de autenticación de NOAA no se versiona: NOAA pide no redistribuirla. La key nunca va en git, en registros ni en mensajes.
- **NOAA aprobó la key para el proyecto académico y advirtió que tal vez no pueda dar keys a los usuarios operativos del IDEAM**: para producción el IDEAM debería correr HYSPLIT por otra vía (ver docs/decisiones-tecnicas.md, sección 19).
- Endpoints principales: `POST /api/v1/traj` (trayectorias), `/api/v1/disp` (dispersión), `/api/v1/sounding` (sondeos). La referencia oficial es `docs/READY_Web_API_User_Guide_v0.7.0.pdf`; consultarla antes de implementar el cliente real.
- Es asíncrona: se crea la solicitud, se recibe un `uuid`, se consulta el estado (QUEUED, RUNNING, COMPLETED, etc.) y se descarga un zip con resultados.
- Trayectorias: `direction` forward/backward, duración hasta 120 h, hasta 3 alturas por corrida, salida en gif/kmz/shp. Dispersión: hasta 24 h; produce `cdump` (base del .tif).
- Datasets útiles para Colombia: GFS (1°), GFS0p25 (0.25°), GDAS1 (histórico desde dic. 2004). Los de alta resolución son solo de EE. UU.
- **Límite de 250 llamadas por día por usuario**; las consultas de estado y las descargas también cuentan. El servidor no es operacional (sin garantía de disponibilidad).
- La key se solicitó a arl.webmaster@noaa.gov (titular: Gabriel Jaime Herrera Alfaro, UNAL).
- Seguimiento del estado con el calendario que recomienda NOAA: 3 min, 2 min y luego cada minuto (`HYSPLIT_POLL_SCHEDULE_SECONDS`).

### FIRMS (NASA) — disponible, gratuito
- Requiere `MAP_KEY` gratuita (registro). Consulta por área (bounding box) o país, y rango de fechas. Límite aproximado: 5.000 transacciones cada 10 minutos.
- Verificar formato exacto de la URL, fuentes (por ejemplo VIIRS y MODIS NRT) y máximo de días por consulta en https://firms.modaps.eosdis.nasa.gov/api/ antes de implementar.

### SISAIRE (IDEAM) — capa de estaciones del IDEAM (ArcGIS), integrada
- Las estaciones se obtienen de la capa pública "Estaciones Calidad del Aire" del ArcGIS Enterprise del IDEAM: `https://gis.ideam.gov.co/gis/rest/services/aplicaciones/Capas_Ideam_Consulta/FeatureServer/0`. Es la que alimenta el mapa del portal SISAIRE.
- La capa trae unas 320 estaciones con código (el mismo del portal), nombre, municipio y departamento con código DANE, tipo (fija o indicativa), variables, sistema de vigilancia y ficha técnica. No informa estado ni mediciones.
- Se sincroniza una vez al día con Celery Beat.
- **Se descartó la herramienta de scraping** prevista originalmente: descargaba mediciones y no el catálogo de estaciones, solo tenía coordenadas de 45 estaciones de la CAR, no tenía licencia e incluía un motor de alertas fuera de alcance. Ver docs/especificaciones-de-diseno.md, sección 6.13.
- **Mediciones horarias** de las estaciones a menos de 25 km de cada corrida, en las horas que cubre (`apps/sisaire/measurements/`):
  - Años cerrados: conjunto `g4t8-zkc3` del IDEAM en datos.gov.co (API Socrata, actualización anual; hoy 2020–2025).
  - Año en curso: formulario del portal SISAIRE automatizado con peticiones HTTP, sin navegador. El IDEAM confirmó que no hay otra vía.
  - Bajo demanda (Celery) al abrir o exportar una corrida, con caché por estación y día. Se exportan sin procesar. Detalle en docs/decisiones-tecnicas.md, sección 16.

### Límites administrativos
- Departamentos y municipios del DANE (shapefile público), cargados en PostGIS.

## Patrón de adaptadores (clave para esta etapa)

Cada fuente externa se accede mediante una interfaz con dos implementaciones, seleccionable por variable de entorno:

- `HysplitClient`: `RealHysplitClient` (cuando haya key) y `MockHysplitClient` (devuelve trayectorias de ejemplo con geometría realista). Variable: `HYSPLIT_MODE=mock|live`.
- `SisaireProvider`: `ArcgisSisaireProvider` (capa oficial del IDEAM) y `FixtureSisaireProvider` (datos de ejemplo, para pruebas o trabajo sin conexión). Variable: `SISAIRE_MODE=arcgis|fixture`.
- `FirmsClient`: implementación real desde ya.

La lógica de negocio solo conoce las interfaces. Cambiar de mock a real no debe tocar el resto del código.

## Caché de consultas (requisito central)

- Cada corrida de HYSPLIT se identifica con una llave (hash) de sus parámetros normalizados: ubicación, fecha y hora, dirección, duración, altura(s), dataset, tipo de corrida.
- Decisión: las coordenadas se redondean a `HYSPLIT_COORD_DECIMALS` decimales (2 por defecto, ≈ 1,1 km) antes de calcular la llave, para aprovechar mejor la caché. Es configurable; la justificación está en docs/decisiones-tecnicas.md.
- Si la llave existe, se sirve desde la base de datos sin llamar a NOAA.
- Si una consulta idéntica está en curso, las nuevas solicitudes se asocian a la misma tarea.
- Retrotrayectorias con datos archivados y fechas pasadas: caché indefinida. Corridas con pronóstico: vigencia configurable.
- Todo llamado a servicios externos se registra (tabla de auditoría) para controlar la cuota.

## Modelo de datos (preliminar)

| Entidad | Uso |
| --- | --- |
| Run (Corrida) | Solicitud única a HYSPLIT; base de la caché |
| Trajectory (Trayectoria) | Línea por altura solicitada |
| TrajectoryPoint (PuntoTrayectoria) | Nodo con fecha y hora, altitud |
| AdminDivision (DivisionAdministrativa) | Departamentos y municipios DANE |
| SisaireStation (EstacionSISAIRE) | Estaciones de calidad del aire |
| SisaireMeasurement (MedicionSISAIRE) | Medición horaria por estación y contaminante (UTC) |
| MeasurementCoverage | Días ya consultados por estación (caché de mediciones) |
| FireHotspot (FocoCalor) | Detecciones FIRMS consultadas |
| Export (Exportacion) | Archivos generados |
| ApiLog (RegistroAPI) | Auditoría de llamadas externas |

## Convenciones

- Identificadores de código en inglés; textos de interfaz, documentación y mensajes de commit en español.
- Python: PEP 8, type hints, pruebas con pytest. Frontend: TypeScript estricto.
- El frontend organiza `src/modules/` en una carpeta por sección de la interfaz: `origin` (ubicación de origen), `run` (corrida HYSPLIT), `status` (estado de la corrida), `history` (histórico y cuota), `hotspots` (puntos de calor FIRMS), `stations` (estaciones SISAIRE), `attributes` (tabla de atributos), `map` (mapa y leyenda) y `shared` (comunes). Cada sección lleva subcarpetas `hooks/` y `layers/` cuando tiene piezas de ese tipo. Imports con el alias `@/` (apunta a `src/`, configurado en `tsconfig.app.json` y `vite.config.ts`) para todo lo que cruza carpetas; `./` solo dentro de la misma carpeta.
- Coordenadas y exportaciones en WGS 84 (EPSG:4326).
- Variables de entorno para toda configuración y secreto (`.env` fuera del repositorio; mantener `.env.example`). Nunca subir claves (HYSPLIT, FIRMS) al repositorio.
- Cambios pequeños y commits frecuentes; no agregar dependencias sin justificarlas.

## Estado actual

Repositorio: https://github.com/airtrackertpi/airtracker

Funciona de punta a punta en Docker (PostGIS, Redis, backend, worker, beat, frontend, Nginx):
- Mapa con tema oscuro, control de capas y origen por clic, búsqueda de municipio (DANE) o coordenadas.
- Corridas HYSPLIT con el cliente simulado (`HYSPLIT_MODE=mock`): caché, deduplicación, estados (en cola, calculando, completada, error), seguimiento con esperas crecientes y control de cuota. Con la key en `.env` y `HYSPLIT_MODE=live` usa la READY Web API real.
- Focos de calor FIRMS reales (requiere `FIRMS_MAP_KEY`) y estaciones SISAIRE reales desde la capa del IDEAM (`SISAIRE_MODE=arcgis`), con símbolo por tipo y enlace a la ficha técnica.
- Mediciones SISAIRE (contaminantes criterio) de las estaciones cercanas a cada corrida: panel inferior y exportación (capa de estaciones y tabla de mediciones).
- Límites del MGN 2021 del DANE en PostGIS (comando `load_dane_boundaries`; los shapefiles van en `data/`, fuera de git).
- Panel inferior de atributos (entrada, salida por altura con divisiones atravesadas, nodos), íconos de ayuda "?" (`frontend/src/help.ts`).
- Flechas de dirección en las trayectorias, perfil vertical ligado al mapa y a la tabla de nodos, y marca de pronóstico (GFS) en la interfaz y las exportaciones (docs/decisiones-tecnicas.md, sección 17).
- Exportación a Shapefile, KMZ y GeoJSON (`/api/runs/{id}/export/...`), también de varias corridas en un archivo (`/api/runs/export/{formato}/?ids=...`), con nombre legible y municipio por nodo, y capa `puntos_calor` con los puntos de calor FIRMS a menos del radio elegido (25 km por defecto) de la trayectoria en las horas de la corrida, que también se ven en el mapa al abrir la corrida (docs/decisiones-tecnicas.md, sección 20).
- Coordenadas en grados decimales o en grados, minutos y segundos, y filtros por trayectoria, departamento y horas (docs/decisiones-tecnicas.md, sección 18).
- Barra lateral tipo rail de iconos con paneles flotantes (origen, corrida, resultados, puntos de calor, estaciones); el estado de la corrida y los errores de cada capa se ven en badges sin expandir (docs/decisiones-tecnicas.md, sección 21).
- Ajustes de la revisión del IDEAM de noviembre de 2026 (docs/decisiones-tecnicas.md, sección 22): radio ajustable por corrida (1 a `RUN_BUFFER_MAX_KM` km) para puntos de calor y estaciones, en el mapa, las tablas y las exportaciones; archivo meteorológico usado (por ejemplo `gdas1.feb25.w3`), leído del `tdump`; perfil vertical al inicio de la tabla de atributos; terminología "Trayectoria (forward)" y "puntos de calor" (en vez de "focos").

- Instalador de Windows para uso local provisional mientras el IDEAM no tiene servidor (docs/decisiones-tecnicas.md, sección 24):
  - `AirTracker-Setup-X.Y.Z.exe` (Inno Setup) monta Air Tracker sobre Docker, que es requisito previo y no se incluye.
  - Pide las claves de HYSPLIT y FIRMS de cada usuario en una ventana del lanzador `deploy/windows/air-tracker.ps1`.
  - Trae los límites del DANE, que se cargan solos (`DANE_LOAD_ON_START`).
  - Usa imágenes publicadas en `ghcr.io/airtrackertpi/`, las mismas del servidor (`deploy/compose.yml` + `deploy/compose.server.yml`).
  - Se publica con una etiqueta `vX.Y.Z` (`.github/workflows/release.yml`).
  - Guías: docs/instalacion-local.md, docs/despliegue-servidor.md y docs/publicar-version.md.

Quedan para después: validar corridas reales contra la web de HYSPLIT, definir cómo correrá HYSPLIT en producción en el IDEAM, exportación .tif (requiere corridas de dispersión), autenticación y despliegue en el servidor del IDEAM (guía en docs/despliegue-servidor.md).

## Cómo trabajar en el repositorio

- Todo corre con `docker compose`; instalación completa en README.md y docs/guia-docker.md.
- `docker-compose.yml` (raíz) es solo de desarrollo. La instalación local y el servidor usan `deploy/compose.yml` con imágenes publicadas; si un cambio afecta el arranque (variables, entrypoint, Nginx), revisar también `deploy/`, `nginx/app.conf` y el lanzador de Windows.
- Pruebas y calidad: `docker compose exec backend pytest`, `docker compose exec backend ruff check .`, `docker compose exec frontend npm run typecheck` y `npm run lint`.
- Migraciones: `docker compose exec backend python manage.py makemigrations` (usar `--noinput` en scripts) y `migrate`.
- Cada decisión de implementación no evidente se registra en docs/decisiones-tecnicas.md.

## Pendientes con el IDEAM

- Cómo correrá HYSPLIT en producción: NOAA advirtió que tal vez no dé keys de la READY Web API a los usuarios operativos del IDEAM. Opciones: pedirla de todos modos, o correr HYSPLIT en el servidor del IDEAM (nuevo adaptador del cliente).
- Confirmar que la capa "Estaciones Calidad del Aire" es la fuente oficial que debe usar Air Tracker, y qué son las 515 estaciones que lista el portal SISAIRE y no están en la capa.
- Confirmar que SISAIRE publica las horas en hora local de Colombia (UTC−5); el sistema lo asume para convertir a UTC.
- Mecanismo de autenticación (si lo habrá) y política de acceso (intranet o público).
- Almacenamiento de archivos (disco local o MinIO) y requisitos del servidor (Docker, dominio, SSL, salida a internet hacia NOAA, NASA y el portal SISAIRE).
- Si la dispersión (necesaria para el .tif) entra en la primera fase.
- Límite de cuota para corridas en lote: serie cada N horas y carga de coordenadas desde TXT, CSV o Excel (pedidas en la reunión del 22 de septiembre de 2026). No se implementan hasta acordarlo.
- Si al elegir un municipio el origen debe ser el centroide (actual) o el casco urbano (capa `MGN_URB_AREA_CENSAL`); ver docs/decisiones-tecnicas.md, sección 12.

## Documentación de referencia

- Diseño completo (requisitos, riesgos, criterios de validación): @docs/especificaciones-de-diseno.md
- Guía oficial de la API de HYSPLIT: docs/READY_Web_API_User_Guide_v0.7.0.pdf
- Decisiones de implementación (caché, cuota, FIRMS, SISAIRE, DANE, exportación): docs/decisiones-tecnicas.md
- Instalación local y uso: README.md
- Instalación y uso de Docker: docs/guia-docker.md
