# Decisiones técnicas

Este documento registra las decisiones de implementación que no se deducen directamente de las [especificaciones de diseño](especificaciones-de-diseno.md), con su justificación y cómo cambiarlas. Está dirigido al equipo de desarrollo y a quien mantenga el sistema en el IDEAM.

## 1. Redondeo de coordenadas en la llave de caché

**Decisión.** Antes de calcular la llave de caché de una corrida HYSPLIT, la latitud y la longitud del origen se redondean a **2 decimales (≈ 1,1 km)**. La corrida se envía a NOAA con las coordenadas ya redondeadas, de modo que el resultado guardado corresponde exactamente a su llave.

**Por qué: mejorar el aprovechamiento de la caché.** La READY Web API permite 250 llamadas por día y cada corrida nueva consume entre 3 y 8 (envío, consultas de estado y descarga), es decir, unas 30 a 50 corridas nuevas al día. Sin redondeo, dos clics a pocos metros de distancia sobre la misma ciudad o estación producirían llaves distintas y consumirían cuota dos veces. Con el redondeo comparten la misma corrida.

**Por qué no se pierde precisión práctica.** Los datasets meteorológicos disponibles para Colombia (GDAS1 y GFS a 1°, GFS 0,25°) tienen celdas de 28 a 111 km. Una diferencia de 1 km en el origen está muy por debajo de esa resolución.

**Cómo cambiarla.** El valor se configura con la variable `HYSPLIT_COORD_DECIMALS` del archivo `.env` (entre 0 y 6). Después de cambiarlo, reinicie el backend y el worker:

```powershell
docker compose up -d --force-recreate backend worker
```

| Decimales | Tamaño aproximado | Efecto en la caché |
| --- | --- | --- |
| 1 | 11 km | Máximo aprovechamiento; agrupa puntos de una misma ciudad. |
| **2 (por defecto)** | **1,1 km** | **Equilibrio recomendado.** |
| 3 | 110 m | Pocas coincidencias entre usuarios. |
| 4 | 11 m | Prácticamente sin coincidencias. |

**El redondeo agrupa por celdas, no por distancia.** Dos puntos muy cercanos pueden caer en celdas distintas si están a lados opuestos de un límite de redondeo. Por ejemplo, 6,2442 se redondea a 6,24 y 6,2471 a 6,25, aunque estén a unos 300 m. En ese caso se calcula una corrida nueva. No afecta la validez de los resultados, solo el aprovechamiento de la caché en los bordes de cada celda.

Las corridas ya guardadas no se modifican. Al aumentar los decimales, puntos que antes compartían corrida pasan a generar corridas distintas; al reducirlos ocurre lo contrario. La interfaz informa al usuario la precisión vigente junto al formulario de ubicación.

Implementación: `apps/hysplit/params.py` (`round_coordinate` y `normalize_trajectory_params`). El redondeo es decimal "hacia arriba en el medio" (4,615 → 4,62), estable entre plataformas.

## 2. Otros criterios de normalización de la llave

Además de las coordenadas, la llave (SHA-256 de los parámetros en forma canónica) se calcula con:

- **Hora de inicio en UTC, truncada a la hora exacta**, porque la API solo acepta horas enteras (`startHour`). La interfaz pide la hora en UTC y muestra al lado su equivalente en hora de Colombia (UTC−5).
- **Alturas ordenadas y sin repetir**: 1500, 500, 500 equivale a 500, 1500.
- **Dataset en mayúsculas y con alias resueltos**: `ARCH` equivale a `GDAS1`.
- Movimiento vertical (`actual`) e intervalo entre nodos (60 min), que hoy son fijos pero quedan en la llave para que una configuración futura distinta no reutilice resultados incompatibles.

## 3. Vigencia de la caché

- **GDAS1 con el periodo simulado ya terminado:** no vence. Son datos de archivo y el resultado no cambia.
- **GFS y GFS 0,25° (pronóstico):** vencen a las `HYSPLIT_FORECAST_TTL_HOURS` horas (6 por defecto, el intervalo con que se actualiza GFS). Una solicitud posterior genera una corrida nueva.
- Las corridas con error no bloquean nuevas solicitudes con los mismos parámetros.

## 4. Deduplicación de solicitudes simultáneas

La base de datos tiene una restricción única parcial: solo puede existir una corrida *en cola* o *calculando* por llave. Si dos usuarios piden la misma corrida al mismo tiempo, la segunda inserción falla y se asocia a la primera. La protección no depende de la lógica de la aplicación.

## 5. Seguimiento del estado en NOAA

- Las consultas de estado usan **esperas crecientes**: 30 s, 60 s, 120 s, 240 s y luego cada 300 s, con un máximo de 20 consultas por corrida (configurable). Con el cliente simulado las esperas son de 3 a 10 s.
- La tarea de Celery **se reprograma** en lugar de dormir, para no ocupar al worker.
- Cada tarea **reserva** la corrida durante 2 minutos: una tarea duplicada (por ejemplo, una reentrega de Celery) no consulta a NOAA dos veces.
- Celery Beat revisa cada 5 minutos si hay corridas en curso sin actividad (por ejemplo, tras reiniciar el worker) y las reanuda.
- Si NOAA no responde durante el seguimiento, se reintenta más tarde en lugar de marcar error: el servidor de la READY API no es operacional.
- Si el envío inicial falla, la corrida se marca con error y **no se reintenta automáticamente**, para no arriesgar dos envíos que consuman cuota.

## 6. Control de la cuota de NOAA

- El día de cuota se cuenta en **hora del Este de EE. UU.**, como indica la guía de la API.
- Se usa el mayor valor entre las llamadas registradas en `ApiLog` y el contador `dailyCounts` que NOAA devuelve en cada respuesta, porque NOAA cuenta todas las llamadas hechas con la misma key.
- Se reservan `HYSPLIT_DAILY_RESERVE` llamadas (30 por defecto) para terminar las corridas en curso. Cuando solo queda la reserva, las corridas nuevas se rechazan (HTTP 429), pero **las consultas ya resueltas se siguen sirviendo desde la caché**.
- Las llamadas del cliente simulado se registran marcadas como simuladas y se cuentan aparte de las reales.
- Además, `POST /api/runs/` tiene un límite por dirección IP (`HYSPLIT_RUNS_THROTTLE_RATE`, 30 por hora por defecto) mientras el IDEAM define la autenticación.

## 7. Lectura directa del tdump y cliente simulado

- Se pide a NOAA `graphic: ["none"]`: Air Tracker lee el archivo `tdump` del zip de resultados, así que generar gráficos solo agregaría tiempo y el posible estado `GRAPHICS_FAILED`. Si ese estado aparece, se intenta descargar igual, porque el `tdump` no depende de los gráficos.
- El **cliente simulado genera un `tdump` con el formato real de HYSPLIT**. El lector de `tdump` y todo el flujo posterior son los mismos para el mock y para la API real: pasar a la API real solo cambia el transporte HTTP.
- Las trayectorias simuladas son deterministas y plausibles (viento del este con ondulaciones), pero **no son un cálculo meteorológico**. La interfaz y la API las marcan como simuladas.
- El cliente real sigue la guía v0.7.0, pero la forma de enviar la API key se describe en un documento que NOAA entrega al registrarse. Mientras no se implemente, la verificación `hysplit.E003` impide arrancar con `HYSPLIT_MODE=live`.

## 8. Consulta de focos de calor FIRMS

- La API de área de FIRMS acepta **de 1 a 5 días por solicitud**, contados desde la fecha indicada. Los rangos se dividen en bloques de 5 días **alineados a una grilla fija de fechas**, para que consultas con rangos distintos reutilicen los mismos bloques.
- El área se **amplía a grados enteros** antes de consultar FIRMS, de modo que mover un poco el mapa no genera llamadas nuevas. Luego se filtran las detecciones del área exacta.
- Los bloques ya consultados se recuerdan en Redis: 15 minutos para los recientes (pueden recibir detecciones nuevas) y 24 horas para los antiguos. Las detecciones se guardan sin duplicados en `FireHotspot`.
- Las descargas se hacen en paralelo (hasta 4) y de forma síncrona en la petición, sin Celery, porque FIRMS responde en segundos. Si algún bloque falla, se devuelven los demás con una advertencia.
- La `MAP_KEY` nunca aparece en la auditoría ni en los mensajes de error.

## 9. Estaciones SISAIRE

- Antes de guardar, se valida el lote completo: códigos únicos, nombre y coordenadas dentro de un rectángulo que contiene a Colombia (una estación fuera suele indicar latitud y longitud invertidas). **Si algo falla, no se modifica nada y se conserva la última carga válida.**
- Las estaciones que dejan de aparecer no se borran: se marcan como fuera de la última carga, para no perder referencias futuras (por ejemplo, mediciones).
- Los datos de ejemplo están en `apps/sisaire/sample_data/` y no en `fixtures/`, porque Django reserva esa carpeta para `loaddata`, que espera otro formato. Sus códigos y nombres dicen "EJEMPLO" y la interfaz advierte que no son estaciones reales.

## 10. Acceso y despliegue

- Mientras el IDEAM define la autenticación, la API es abierta y el panel de administración exige usuario y contraseña.
- En desarrollo Nginx sirve por HTTP en el puerto 8080. La configuración HTTPS para producción está en `nginx/production.conf` y espera el certificado y el dominio que asigne el IDEAM.

## 11. Dependencias

- El plan inicial incluía `djangorestframework-gis`. No se agregó: el GeoJSON se arma con una utilidad de unas 50 líneas (`apps/core/geojson.py`), y así hay una dependencia menos.
- `tzdata` se incluye porque `zoneinfo` la necesita en sistemas sin base de zonas horarias (como Windows) para contar la cuota en hora del Este.
- Para .shp, .kmz y .geojson no hicieron falta GeoPandas ni Rasterio. Rasterio se evaluará cuando se implemente el .tif (corridas de dispersión).
- En el frontend se usa `oxlint`, el linter que trae la plantilla oficial actual de Vite, en lugar de ESLint.
- La carga de límites del DANE usa la API de GDAL que trae GeoDjango, y la exportación a Shapefile usa `ogr2ogr`, ya instalado con GDAL en la imagen del backend. No se agregaron dependencias.

## 12. Límites administrativos del DANE

- **Fuente:** Marco Geoestadístico Nacional 2021 (MGN2021), capas `MGN_DPTO_POLITICO` y `MGN_MPIO_POLITICO` de la carpeta `ADMINISTRATIVO`. Pesan unos 110 MB y no se versionan: el procedimiento está en `data/README.md`.
- **Sistema de referencia:** el MGN viene en MAGNA-SIRGAS (EPSG:4686) y se transforma a WGS 84 (EPSG:4326) al cargar. La diferencia entre ambos es menor a un metro.
- **Divisiones cargadas:** las 33 divisiones departamentales y las 1.121 municipales, que incluyen 18 áreas no municipalizadas y la isla de San Andrés. El tipo se guarda en `division_type`. Los nombres son los oficiales, en mayúsculas.
- **Geometrías:** se cargan a resolución completa (5,8 millones de vértices) para que el cruce con las trayectorias sea preciso. Los polígonos inválidos se corrigen con `ST_MakeValid`; en el MGN2021 no hubo ninguno.
- **Punto de cada municipio:** es el centroide geométrico. Si cae fuera del polígono, se usa un punto garantizado dentro (`ST_PointOnSurface`).
  - **Limitación:** en municipios extensos, el centroide puede quedar lejos del casco urbano. En Bogotá cae a unos 35 km, en Sumapaz; en San José del Guaviare y en Leticia, a unos 75–80 km.
  - Si se prefiere el casco urbano, el MGN incluye la capa de áreas urbanas (`MGN_URB_AREA_CENSAL`) y el cambio solo afecta al backend.
- **Búsqueda:** compara un nombre normalizado (sin tildes, signos ni mayúsculas) que incluye el departamento. Así, "rionegro antioquia" distingue los dos Rionegro.

## 13. Atributos de salida de una trayectoria

- **Distancia:** longitud de la línea medida sobre el elipsoide (no en grados).
- **Altitud mínima y máxima:** sobre los nodos, en metros sobre el terreno.
- **Departamentos y municipios atravesados:**
  - Son las divisiones que intersecan la línea, solo de Colombia.
  - Se ordenan por la posición a lo largo de la trayectoria del cruce más cercano al origen: es el orden aproximado de paso.
- Se calculan en PostGIS cada vez que se consultan las trayectorias. Con el MGN completo la respuesta tarda menos de 0,5 s.
- Son atributos descriptivos del recorrido. No implican relación causal entre capas.

## 14. Exportación

- **Formatos:** Shapefile (zip con capas `trayectorias` y `puntos`), KMZ y GeoJSON. Se generan en el backend a partir de los mismos atributos. El formato .tif queda pendiente porque requiere corridas de dispersión.
- **Nombres de campo:** tienen como máximo 10 caracteres (límite de dBASE) y son los mismos en todos los formatos. El diccionario de campos va en `LEAME.txt`.
- **Fechas y horas:** se guardan como texto ISO 8601 (`2026-10-04T11:00:00Z`).
  - dBASE no tiene un tipo fecha y hora: si GDAL interpreta las fechas, guarda solo el día y se pierde la hora de cada nodo.
  - Por eso se usa la opción `DATE_AS_STRING=YES` al leer el GeoJSON intermedio.
- **Textos largos:** en el Shapefile se recortan a 254 caracteres y terminan en "...". KMZ y GeoJSON conservan el texto completo.
- **Corridas simuladas:** quedan marcadas en el nombre del archivo (`_SIMULADA`), en el campo `simulada` y en una advertencia (`LEAME.txt`, descripción del KMZ y metadatos del GeoJSON).
- **Colores en el KMZ:** son los mismos por altura que en el mapa (rojo, azul y verde, como en los gráficos de HYSPLIT).
- **Almacenamiento:** cada archivo se registra en `Export` y se reutiliza si se vuelve a pedir. Los archivos se guardan en el volumen `exports` (disco local), mientras el IDEAM define si se usará MinIO.

## 15. Interfaz

- **Tema oscuro:** la interfaz usa la paleta oscura del diseño de referencia. El mapa base sigue siendo el de OpenStreetMap, porque sus ríos, nombres y límites se leen mejor y no se agrega otro proveedor.
- **Panel de atributos:** el panel inferior muestra los atributos de entrada y de salida de la corrida. El panel lateral queda solo con el estado y las acciones, para no repetir información.
- **Íconos "?":** sus textos están reunidos en `frontend/src/help.ts` para revisarlos y corregirlos en un solo lugar.
