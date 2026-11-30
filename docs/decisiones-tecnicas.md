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

- Las consultas de estado siguen el calendario que **recomienda NOAA** en su guía de autenticación: la primera a los 3 minutos, la segunda 2 minutos después y luego cada minuto, con un máximo de 20 consultas por corrida (`HYSPLIT_POLL_SCHEDULE_SECONDS` y `HYSPLIT_POLL_MAX_ATTEMPTS`). Una trayectoria suele tardar unos minutos, así que la mayoría de corridas se resuelve con 1 o 2 consultas. Con el cliente simulado las esperas son de 3 a 10 s.
  - Antes se usaban esperas crecientes desde 30 s (30, 60, 120, 240 y 300 s). Para una corrida de 3 minutos eso eran 3 consultas, en lugar de 1.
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
- Además, `POST /api/runs/` tiene un límite por dirección IP (`HYSPLIT_RUNS_THROTTLE_RATE`, 30 por hora por defecto), que protege la cuota sin necesidad de cuentas de usuario.

## 7. Lectura directa del tdump y cliente simulado

- Se pide a NOAA `graphic: ["none"]`: Air Tracker lee el archivo `tdump` del zip de resultados, así que generar gráficos solo agregaría tiempo y el posible estado `GRAPHICS_FAILED`. Si ese estado aparece, se intenta descargar igual, porque el `tdump` no depende de los gráficos.
- El **cliente simulado genera un `tdump` con el formato real de HYSPLIT**. El lector de `tdump` y todo el flujo posterior son los mismos para el mock y para la API real: pasar a la API real solo cambia el transporte HTTP.
- Las trayectorias simuladas son deterministas y plausibles (viento del este con ondulaciones), pero **no son un cálculo meteorológico**. La interfaz y la API las marcan como simuladas.
- El cliente real sigue la guía v0.7.0, pero la forma de enviar la API key se describe en un documento que NOAA entrega al registrarse. Mientras no se implemente, la verificación `hysplit.E003` impide arrancar con `HYSPLIT_MODE=live`.

## 8. Consulta de puntos de calor FIRMS

- La API de área de FIRMS acepta **de 1 a 5 días por solicitud**, contados desde la fecha indicada. Los rangos se dividen en bloques de 5 días **alineados a una grilla fija de fechas**, para que consultas con rangos distintos reutilicen los mismos bloques.
- El área se **amplía a grados enteros** antes de consultar FIRMS, de modo que mover un poco el mapa no genera llamadas nuevas. Luego se filtran las detecciones del área exacta.
- Los bloques ya consultados se recuerdan en Redis: 15 minutos para los recientes (pueden recibir detecciones nuevas) y 24 horas para los antiguos. Las detecciones se guardan sin duplicados en `FireHotspot`.
- Las descargas se hacen en paralelo (hasta 4) y de forma síncrona en la petición, sin Celery, porque FIRMS responde en segundos. Si algún bloque falla, se devuelven los demás con una advertencia.
- La `MAP_KEY` nunca aparece en la auditoría ni en los mensajes de error.

## 9. Estaciones SISAIRE

### Fuente: capa de estaciones del IDEAM, no la herramienta de scraping

**Decisión.** Las estaciones se obtienen de la capa pública "Estaciones Calidad del Aire" del ArcGIS Enterprise del IDEAM, la misma que alimenta el mapa del portal SISAIRE. No se usa la herramienta de scraping prevista en el diseño original.

**Por qué se descartó la herramienta de scraping.** Al analizar el repositorio recibido se encontraron estos faltantes:

- descarga **mediciones** de estaciones conocidas de antemano, no el catálogo de estaciones con coordenadas que pide el RF7;
- sus coordenadas vienen de un CSV estático de solo 45 estaciones de la CAR;
- no tiene licencia;
- incluye un motor de alertas contrario al alcance acordado con el IDEAM;
- depende de Playwright y Chromium, con selectores frágiles.

**Por qué esta fuente.** Es la fuente directa y oficial de las estaciones, es pública (sin credenciales) y trae coordenadas, municipio y departamento con código DANE, tipo, variables, sistema de vigilancia y enlace a la ficha técnica. No requiere dependencias nuevas: basta `requests`.

El razonamiento completo está en las [especificaciones de diseño, sección 6.13](especificaciones-de-diseno.md#613-registro-de-cambios-al-diseño).

**Cómo se consulta.**

- **URL:** variable `SISAIRE_ARCGIS_LAYER_URL`, por defecto `https://gis.ideam.gov.co/gis/rest/services/aplicaciones/Capas_Ideam_Consulta/FeatureServer/0`.
- **Operación:** `query` con `where=1=1`, los campos necesarios y `outSR=4326`. La capa está en MAGNA-SIRGAS (EPSG:4686) y el servidor la entrega en WGS 84.
- **Paginación:** se recorre con `resultOffset` mientras el servicio indique `exceededTransferLimit`. Hoy no hace falta: 320 estaciones frente a un máximo de 2.000 por página.
- **Errores:** ArcGIS informa los errores con HTTP 200 y un objeto `error`. Se tratan como falla del proveedor, igual que un error de red o una respuesta que no es JSON.
- **Frecuencia:** una vez al día (`SISAIRE_SYNC_INTERVAL_HOURS`). Las estaciones cambian poco y así se hace un uso moderado del servicio del IDEAM.

**Correspondencia de campos.**

| Capa | Air Tracker | Nota |
| --- | --- | --- |
| `id_est` | `code` | Mismo identificador del portal SISAIRE |
| `nom_est` | `name` | |
| `nom_mpio`, `cod_mpio` | `municipality`, `municipality_code` | Nombres en mayúsculas, como el MGN del DANE |
| `nom_dpto` | `department` | |
| `tipo_est` | `station_type` | Fija o Indicativa; define el símbolo en el mapa |
| `var_mide` | `variables` | Se normaliza la separación: "PM10, PM2.5" |
| `sis_vig` | `network` | Sistema de vigilancia u operador |
| `url_sisaire` | `detail_url` | Solo se acepta si es HTTPS, porque se muestra como enlace |
| — | `status`, `last_updated` | La capa no los informa; quedan vacíos y la interfaz no los muestra |

**Cambio de fuente.** `sync_stations --if-empty`, que se ejecuta al arrancar el backend, sincroniza si no hay estaciones de la fuente configurada (no basta con que haya estaciones de otra). Así, al pasar de `fixture` a `arcgis`, el siguiente arranque carga la capa sin pasos manuales. Las estaciones de ejemplo quedan marcadas como fuera de la última carga.

**Alcance de la capa.** Es la fuente de estaciones de Air Tracker, porque es la que alimenta el mapa oficial del SISAIRE. El formulario de consultas del portal lista además estaciones que no están en la capa; Air Tracker muestra las que publica la capa. Las mediciones se obtienen aparte (sección 16).

### Validación y carga

- Antes de guardar, se valida el lote completo: códigos únicos, nombre y coordenadas dentro de un rectángulo que contiene a Colombia (una estación fuera suele indicar latitud y longitud invertidas). **Si algo falla, no se modifica nada y se conserva la última carga válida.**
- Las estaciones que dejan de aparecer no se borran: se marcan como fuera de la última carga, para no perder referencias futuras (por ejemplo, mediciones).
- Los datos de ejemplo (`SISAIRE_MODE=fixture`, para pruebas o trabajo sin conexión) están en `apps/sisaire/sample_data/` y no en `fixtures/`, porque Django reserva esa carpeta para `loaddata`, que espera otro formato. Sus códigos y nombres dicen "EJEMPLO" y la interfaz advierte que no son estaciones reales.
- Las pruebas del proveedor usan una respuesta real de la capa recortada a 3 estaciones (`apps/sisaire/tests/arcgis_sample.json`), sin acceso a red.

## 10. Acceso y despliegue

- La API no maneja cuentas de usuario (la aplicación se publica en la red interna o en el propio computador); el panel de administración exige usuario y contraseña.
- En desarrollo Nginx sirve por HTTP en el puerto 8080. La configuración HTTPS para producción está en `nginx/production.conf` y espera el certificado y el dominio que asigne el IDEAM.

## 11. Dependencias

- El plan inicial incluía `djangorestframework-gis`. No se agregó: el GeoJSON se arma con una utilidad de unas 50 líneas (`apps/core/geojson.py`), y así hay una dependencia menos.
- `tzdata` se incluye porque `zoneinfo` la necesita en sistemas sin base de zonas horarias (como Windows) para contar la cuota en hora del Este.
- Para .shp, .kmz y .geojson no hicieron falta GeoPandas ni Rasterio: GDAL, que ya trae GeoDjango, cubre la escritura de los formatos vectoriales.
- La sincronización de estaciones SISAIRE usa `requests`, ya incluido por FIRMS. No se agregó Playwright, que sí necesitaba la herramienta de scraping descartada (sección 9).
- En el frontend se usa `oxlint`, el linter que trae la plantilla oficial actual de Vite, en lugar de ESLint.
- La carga de límites del DANE usa la API de GDAL que trae GeoDjango, y la exportación a Shapefile usa `ogr2ogr`, ya instalado con GDAL en la imagen del backend. No se agregaron dependencias.

## 12. Límites administrativos del DANE

- **Fuente:** Marco Geoestadístico Nacional 2021 (MGN2021), capas `MGN_DPTO_POLITICO` y `MGN_MPIO_POLITICO` de la carpeta `ADMINISTRATIVO`. Pesan unos 110 MB y no se versionan: el procedimiento está en `data/README.md`.
- **Sistema de referencia:** el MGN viene en MAGNA-SIRGAS (EPSG:4686) y se transforma a WGS 84 (EPSG:4326) al cargar. La diferencia entre ambos es menor a un metro.
- **Divisiones cargadas:** las 33 divisiones departamentales y las 1.121 municipales, que incluyen 18 áreas no municipalizadas y la isla de San Andrés. El tipo se guarda en `division_type`. Los nombres son los oficiales, en mayúsculas.
- **Geometrías:** se cargan a resolución completa (5,8 millones de vértices) para que el cruce con las trayectorias sea preciso. Los polígonos inválidos se corrigen con `ST_MakeValid`; en el MGN2021 no hubo ninguno.
- **Punto de cada municipio:** es el centroide geométrico. Si cae fuera del polígono, se usa un punto garantizado dentro (`ST_PointOnSurface`).
  - **Municipios extensos:** el centroide puede quedar lejos del casco urbano. En Bogotá cae a unos 35 km, en Sumapaz; en San José del Guaviare y en Leticia, a unos 75–80 km.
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

- **Formatos:** Shapefile (zip con capas `trayectorias` y `puntos`), KMZ y GeoJSON. Se generan en el backend a partir de los mismos atributos. Las trayectorias son geometrías vectoriales (líneas y puntos), así que se entregan en formatos vectoriales; un ráster (.tif) solo se obtiene de corridas de dispersión de HYSPLIT, que no hacen parte de esta versión.
- **Nombres de campo:** tienen como máximo 10 caracteres (límite de dBASE) y son los mismos en todos los formatos. El diccionario de campos va en `LEAME.txt`.
- **Fechas y horas:** se guardan como texto ISO 8601 (`2026-10-04T11:00:00Z`).
  - dBASE no tiene un tipo fecha y hora: si GDAL interpreta las fechas, guarda solo el día y se pierde la hora de cada nodo.
  - Por eso se usa la opción `DATE_AS_STRING=YES` al leer el GeoJSON intermedio.
- **Textos largos:** en el Shapefile se recortan a 254 caracteres y terminan en "...". KMZ y GeoJSON conservan el texto completo.
- **Nombre legible e identificadores de unión:** cada línea y cada nodo traen `nombre` (origen, dirección, altura, inicio y corrida; por ejemplo "VILLA DE LEYVA (BOYACÁ) · trayectoria · 100 m · 2026-11-10 12 UTC · corrida 8") e `id_tray` (corrida-altura), que une la capa `puntos` con `trayectorias`. Los nodos también traen la dirección, el inicio, la duración, el tipo de meteorología, y el municipio y departamento donde están. Así cada archivo se interpreta sin documentos aparte, como pidió el IDEAM en la reunión del 22 de septiembre de 2026 (minutos 26:17 y 31:11).
- **Nombre del archivo sugerido:** `air_tracker_{municipio}_{coordenadas}_{direccion}_{dataset}_{fecha}_{hora}h_n{corrida}[_SIMULADA].{extension}`; por ejemplo, `air_tracker_villa_de_leyva_5.63N_73.16W_trayectoria_GDAS1_2026-11-10_12h_n8.zip`. Se construye en un único punto (`export_filename`, `apps/exports/services.py`) y viaja en el encabezado `Content-Disposition` de la descarga. El municipio viene del DANE, en minúsculas y sin tildes ni ñ; si el origen no cae en un municipio conocido (mar, o límites sin cargar), van solo las coordenadas. La dirección va en español (`trayectoria`/`retrotrayectoria`) y las coordenadas llevan el hemisferio según el signo (`N`/`S`, `E`/`W`; el sur de Colombia queda bajo el ecuador).
- **Descarga con nombre editable:** en la interfaz, el menú **Descargar** de una corrida pide el archivo con `fetch`, toma el nombre sugerido del encabezado y lo ofrece en un campo editable; al confirmar, el navegador guarda el contenido ya descargado con el nombre escrito. El backend no renombra nada. La exportación combinada del histórico sigue siendo de descarga directa.
- **Varias corridas en un archivo:** `GET /api/runs/export/{formato}/?ids=3,6,8` (hasta `EXPORT_MAX_RUNS`, 20 por defecto). Se seleccionan en el histórico.
  - Las capas son las mismas de una corrida, con las filas de todas. En el KMZ cada carpeta tiene una subcarpeta por corrida.
  - Las estaciones y mediciones se repiten por corrida, porque la distancia y el periodo cambian. Se unen con `id_est` (corrida-código).
  - Si se mezclan corridas de pronóstico y de archivo, el aviso lo indica y el campo `meteo` distingue cada línea.
  - El archivo combinado no se guarda: se arma a pedido, porque las combinaciones posibles son muchas y cada archivo pesa poco.
- **Pronóstico o archivo:** el campo `meteo` de la capa `trayectorias` vale `pronostico` (GFS) o `archivo` (GDAS1). Las corridas con pronóstico llevan además un aviso en `LEAME.txt`, en la descripción del KMZ y en los metadatos del GeoJSON (sección 17).
- **Puntos de calor FIRMS:** el Shapefile agrega la capa `puntos_calor`, el KMZ la carpeta "Puntos de calor (FIRMS)" y el GeoJSON los incluye como puntos. Detalle en la sección 20.
- **Campo `capa` en el GeoJSON:** todas las capas van en una sola colección. El campo `capa` (`trayectoria`, `nodo`, `estacion` o `punto_calor`) permite separarlas en QGIS con un filtro.
- **Regeneración por cambios de formato (versión actual: 4):** la huella guardada en `Export.content_signature` incluye una versión del formato (`EXPORT_LAYOUT_VERSION`). Al cambiar campos o avisos se incrementa, y los archivos ya generados se vuelven a crear al pedirlos.
- **Corridas simuladas:** quedan marcadas en el nombre del archivo (`_SIMULADA`), en el campo `simulada` y en una advertencia (`LEAME.txt`, descripción del KMZ y metadatos del GeoJSON).
- **Colores en el KMZ:** son los mismos por altura que en el mapa (rojo, azul y verde, como en los gráficos de HYSPLIT).
- **Estaciones y mediciones SISAIRE:** el Shapefile agrega la capa `estaciones` y la tabla `mediciones` (`.dbf` sin geometría, y también `mediciones.csv`); el GeoJSON agrega las estaciones como puntos y la tabla en el miembro `mediciones`; el KMZ agrega la carpeta "Estaciones SISAIRE" con la tabla horaria en el globo de cada estación. Detalle en la sección 16.
- **Almacenamiento:** cada archivo se registra en `Export` y se reutiliza si se vuelve a pedir. Los archivos se guardan en el volumen `exports` (disco local). Si cambia el nombre sugerido (por ejemplo, al cargar los límites del DANE), el archivo se regenera con la ruta nueva y el anterior queda en el volumen sin borrarse.

## 15. Interfaz

- **Tema oscuro:** la interfaz usa la paleta oscura del diseño de referencia. El mapa base sigue siendo el de OpenStreetMap, porque sus ríos, nombres y límites se leen mejor y no se agrega otro proveedor.
- **Panel de atributos:** el panel inferior muestra los atributos de entrada y de salida de la corrida. El panel lateral queda solo con el estado y las acciones, para no repetir información.
- **Íconos "?":** sus textos están reunidos en `frontend/src/help.ts` para revisarlos y corregirlos en un solo lugar.
- **Histórico:**
  - La lista tiene altura máxima y se desplaza sola, para que cientos de corridas no alarguen el panel lateral.
  - Muestra 20 corridas y "Cargar más" suma otras 20 (`page_size`, hasta 500). Se pide una sola página más grande en lugar de páginas sueltas, para que al actualizar el histórico (por ejemplo, cuando termina una corrida) se conserven las filas ya cargadas.
  - Filtros (`GET /api/runs/`): `start_from` y `start_to` (fecha de inicio en UTC), `direction` y `place`.
  - `place` busca, sin tildes ni mayúsculas, en el nombre del municipio que contiene el origen y en el de su departamento ("bogota", "boyaca", "leyva boyaca"). La comparación es espacial: el origen (`Run.location`) contra los polígonos del DANE. No se guarda el municipio en la corrida, así que el filtro sigue siendo correcto si se vuelven a cargar los límites.
  - Cada fila muestra el municipio de origen (`origin_place`) en lugar de solo las coordenadas.
- **Puntos de calor actuales y de la corrida:** sin corrida abierta, la capa de puntos de calor muestra los de hoy y ayer. Al abrir una corrida completada pasa sola a las fechas de la corrida y a las fuentes con datos en esas fechas, y lo indica en el panel de puntos de calor. El usuario puede cambiar ese filtro mientras la corrida esté abierta. Al cerrarla vuelven los puntos de calor actuales.
- **Cerrar corrida:** el botón del panel de estado deja la vista como al entrar: sin corrida, sin origen, con el formulario en sus valores iniciales, el mapa en la vista inicial y los puntos de calor actuales.
- **Altura del panel de atributos:** se cambia arrastrando su borde superior o con las flechas arriba y abajo sobre él. El doble clic vuelve a la altura inicial. El mapa conserva al menos 120 px. La altura elegida se guarda en el navegador (`localStorage`); si no se puede guardar, dura hasta recargar la página.

## 16. Mediciones SISAIRE de las estaciones cercanas a una corrida

**Qué hace.** Para cada corrida completada se seleccionan las estaciones vigentes a menos de `SISAIRE_STATION_BUFFER_KM` (25 km) de alguna trayectoria, y se traen sus mediciones horarias de `SISAIRE_POLLUTANTS` (PM10, PM2.5, O3, NO2, SO2 y CO) en las horas que cubre la corrida. La razón del cambio está en las [especificaciones de diseño, sección 6.13](especificaciones-de-diseno.md#613-registro-de-cambios-al-diseño).

### Fuentes

**Elección automática.** Un día local se pide a datos.gov.co si es anterior o igual al último día publicado allí, que se consulta una vez al día. Los días posteriores se piden al portal SISAIRE.

**datos.gov.co** (`apps/sisaire/measurements/open_data.py`):

- Una consulta SoQL por grupo de estaciones: `estacion_id in (...)`, `msfl_code in (...)` y el rango de fechas.
- Las fechas del conjunto son texto `AAAA-MM-DD HH:MM:SS`, así que se comparan como texto en ese formato.
- Se pagina de 50.000 en 50.000 filas.

**Portal SISAIRE** (`apps/sisaire/measurements/portal.py`). Reproduce el formulario JSF/PrimeFaces con peticiones HTTP:

1. GET de la página, que entrega la sesión, el ViewState y la lista de estaciones.
2. Selección de estaciones (evento AJAX `toggleSelect`). El portal responde con los contaminantes disponibles.
3. Por cada contaminante: selección (`valueChange`), consulta horaria y exportación a CSV.

Detalles verificados con el portal real:

- **El botón Consultar debe procesar todo el formulario** (`execute=@all`, como PrimeFaces por defecto). Si solo se procesa el botón, el portal ignora las fechas y no devuelve datos.
- **"Sin datos" se distingue de un error.**
  - Una consulta sin datos responde con el mensaje "No se encontraron resultados para los filtros seleccionados".
  - Cualquier otra respuesta sin tabla de resultados se trata como error, para que un cambio del portal no se interprete como ausencia de mediciones.
- **El CSV identifica las estaciones por nombre**, no por código.
  - El nombre se cruza con la lista de estaciones del propio portal.
  - Si dos estaciones de una consulta tienen el mismo nombre, se consultan por separado.
- **Uso moderado del portal:**
  - grupos de hasta `SISAIRE_PORTAL_BATCH_SIZE` (15) estaciones por consulta;
  - una pausa de `SISAIRE_PORTAL_PAUSE_SECONDS` (1 s) entre peticiones;
  - una sola descarga del portal a la vez en todo el sistema (las demás tareas esperan y se reintentan).
- **Unidad:** el CSV no trae unidad. Se asume µg/m³, que es la que datos.gov.co informa para los seis contaminantes en la misma serie.

### Caché y consultas bajo demanda

- **Registro de días consultados.** Cada día consultado por estación queda en `MeasurementCoverage`, haya o no mediciones, para no repetir la consulta.
- **Datos tardíos.** Los días de los últimos `SISAIRE_RECENT_DAYS` (3) que vinieron del portal se vuelven a consultar después de `SISAIRE_RECENT_CACHE_HOURS` (6 h), porque pueden llegar datos tardíos o corregidos.
- **Bajo demanda, sin tareas programadas.**
  - `GET /api/runs/{id}/stations/` y la exportación encolan una tarea de Celery si faltan mediciones; la respuesta trae el estado (`loading`, `complete` o `error`) y la interfaz vuelve a consultar mientras dura la descarga.
  - Un candado por corrida evita tareas duplicadas.
- **Ejemplo de tiempos:** 40 estaciones de Bogotá con 3 días del portal tardaron unos 80 s. Una consulta a datos.gov.co tarda pocos segundos.
- **Auditoría y errores.**
  - Cada consulta queda en `ApiLog` (servicio SISAIRE, operaciones `measurements_open_data` y `measurements_portal`).
  - Si falla, el error se muestra al usuario y se conservan los días ya guardados.

### Zona horaria

Air Tracker interpreta las horas de SISAIRE como hora local de Colombia (UTC−5, sin horario de verano). Las mediciones se guardan en UTC para compararlas con HYSPLIT, y la exportación incluye ambas horas (`ini_utc` e `ini_local`). La zona horaria está en un solo lugar: `apps/sisaire/measurements/base.py` (`COLOMBIA_TZ`).

### Exportación

| Formato | Estaciones | Mediciones |
| --- | --- | --- |
| Shapefile (zip) | Capa `estaciones` (puntos) | Tabla `mediciones.dbf` sin geometría y `mediciones.csv` (UTF-8), unidas por `codigo` |
| GeoJSON | Puntos con el campo `codigo` | Miembro `mediciones` de la colección (RFC 7946, sección 6.1) |
| KMZ | Carpeta "Estaciones SISAIRE" | Tabla horaria en el globo de cada estación |

- **Estado de las mediciones.** `LEAME.txt` y los metadatos indican si las mediciones estaban completas al generar el archivo.
- **Regeneración del archivo.** Se regenera cuando cambian las mediciones, por ejemplo al completarse una descarga o al refrescarse días recientes. Para eso, `Export.content_signature` guarda una huella de las estaciones y los valores incluidos.
- **Valores sin procesar.** Se exportan tal como los publica SISAIRE: sin promedios, sin índices y sin comparación con normas, por el alcance acordado con el IDEAM.

## 17. Dirección, perfil vertical y marca de pronóstico

Responden a solicitudes del IDEAM en la reunión del 22 de septiembre de 2026, donde se mostró el flujo manual actual con HYSPLIT y ArcGIS (minutos 10:06, 22:46, 25:35 y 43:25).

### Flechas de dirección

- **Qué indican:** el sentido en que avanza el aire con el tiempo. En una retrotrayectoria apuntan hacia el origen; en una trayectoria (forward), se alejan de él. Es el sentido físico del movimiento, no el orden de cálculo de HYSPLIT.
- **Cálculo:** se ordenan los nodos por hora y se ubica una flecha en la mitad de un tramo cada cierto número de nodos, para unas ocho por trayectoria. El rumbo se calcula en la proyección del mapa (Web Mercator), que conserva los ángulos, así que no cambia con el zoom (`frontend/src/utils/trajectory.ts`).
- **Solo en el mapa:** las flechas son simbología. Los archivos exportados ya traen líneas con el orden de los nodos y el campo `edad_h`, con los que ArcGIS o QGIS dibujan flechas de dirección.

### Perfil vertical

- **Qué muestra:** la altitud de cada trayectoria (metros sobre el terreno) según las horas desde el inicio, en un gráfico SVG propio, sin librerías nuevas.
- **Selección compartida:** un nodo elegido en el mapa, en el perfil o en la tabla de puntos se resalta en los tres. Si el nodo queda fuera de la vista, el mapa se mueve hacia él. El gráfico también se recorre con el teclado.
- **Sin juicios:** se muestran los valores de HYSPLIT. El gráfico no marca umbrales ni indica si una estación registrará cambios; esa interpretación corresponde al experto, por el alcance acordado con el IDEAM.

### Patrón de línea por altura

- Los colores por altura siguen la convención de HYSPLIT (rojo, azul y verde). El rojo y el verde se confunden con daltonismo (deuteranopía): la diferencia calculada entre ambos es de 3 ΔE, cuando el mínimo recomendado es 8.
- Por eso cada altura tiene también un patrón propio (continua, guiones o puntos) en el mapa, la leyenda y el perfil, además de etiquetas con la altura.

### Marca de pronóstico

- **Criterio:** una corrida con GFS o GFS 0,25° usa meteorología de pronóstico y su resultado es un pronóstico, no una observación. Con GDAS1 la meteorología es un análisis de archivo. Lo decide `meteorology_kind` (`apps/hysplit/params.py`), y la API lo expone en el campo `meteorology` de la corrida y en los metadatos de las trayectorias.
- **Dónde se muestra:** en el estado de la corrida, en el histórico, en la leyenda del mapa, en la tabla de atributos, en la ventana de cada nodo y en los archivos exportados (sección 14).

## 18. Coordenadas en grados, minutos y segundos, y filtros de la corrida

También responden a la reunión del 22 de septiembre de 2026 (minutos 09:04 y 43:25).

### Coordenadas

- El mismo campo acepta grados decimales (`4,61`, `-74.08`) y grados, minutos y segundos (`4°36'35" N`, `74 4 54,5 O`, `-74:04:54`). No hay que elegir el formato antes (`frontend/src/utils/geo.ts`).
- **Hemisferio:** N o S para la latitud; E, y O o W para el oeste, en la longitud. Un signo negativo junto con un hemisferio se rechaza por ambiguo (`-4 S`), igual que minutos o segundos de 60 o más.
- Antes de ubicar el origen se muestra cómo se interpretó lo escrito, en ambos formatos. El origen actual también se muestra en los dos.

### Municipio y departamento de cada nodo

- Se calculan en PostGIS con el MGN (`node_divisions` en `apps/hysplit/summary.py`): el municipio que contiene cada nodo y su departamento. Un nodo sobre un límite queda en el municipio de código menor, para que el resultado sea estable.
- Van en las trayectorias de la API y en la capa `puntos` de las exportaciones. Fuera de Colombia quedan vacíos.

### Filtros

- **Qué filtran:** por trayectoria (altura), por departamento donde están los nodos y por rango de horas desde el inicio. Se aplican a la vez al mapa, al perfil vertical y a la tabla de puntos.
- **Contexto visible:** con un filtro por departamento u horas, la línea completa queda tenue en el mapa y los nodos que cumplen se marcan en el perfil.
- **Las exportaciones no se filtran:** incluyen siempre la corrida completa. Los mismos filtros se pueden hacer en el SIG con los campos `altura_m`, `depto` y `edad_h`.
- Los filtros vuelven a empezar al abrir otra corrida.

### Corridas en lote desde Excel

Varias corridas se crean a la vez con un archivo `.xlsx`, una por fila (botón "Cargar corridas desde Excel", endpoint `POST /api/runs/upload/`). Como cada corrida nueva consume cuota de NOAA:

- **Límite por archivo:** `HYSPLIT_BATCH_MAX_ROWS` filas (16 por defecto), para que un archivo grande no agote la cuota de golpe.
- **Todo o nada:** se validan todas las filas antes de crear la primera. Si alguna es inválida, no se crea ninguna y la respuesta indica qué filas fallan y por qué.
- **Cuota:** si las corridas nuevas no caben en la cuota disponible del día (descontada la reserva), no se crea ninguna.
- Cada fila pasa por la misma caché, deduplicación y cola que una corrida individual (`apps/hysplit/views.py`, `RunBatchUploadView`).

## 19. Cliente real de HYSPLIT y uso de la key en producción

### Autenticación

- NOAA aprobó el acceso a la READY Web API el 10 de noviembre de 2026, con una key a nombre del proyecto académico (UNAL), y envió aparte la guía de autenticación.
- La key va en el encabezado `Ready-API-Key` de cada llamada (`ready_api_key_headers` en `apps/hysplit/clients/live.py`). Se lee de `HYSPLIT_API_KEY`, solo en `.env`. Nunca se escribe en registros ni en mensajes de error: se reemplaza por `***`.
- **La guía de autenticación no se agrega al repositorio:** NOAA pide no redistribuirla y el repositorio es público. El código solo usa el nombre del encabezado.
- Con `HYSPLIT_MODE=live` y sin key, `manage.py check` falla con `hysplit.E002`. La verificación que bloqueaba el modo real mientras faltaba la autenticación se retiró.
- La guía de autenticación usa `model` y la guía de la API usa `meteorologicalData`. La API acepta los dos nombres (guía v0.7.0, tabla de entradas de trayectoria), y se mantiene `meteorologicalData`.

### Corridas simuladas y reales en la misma base

- La caché y la deduplicación solo reutilizan corridas del mismo origen que el modo actual. En modo `live`, una corrida simulada con la misma llave nunca se sirve como real, y en modo `mock` no se gasta una real.
- La restricción de una sola corrida en curso por llave es por llave y origen (`cache_key`, `simulated`), migración `hysplit.0002`.
- Las corridas simuladas siguen en el histórico, marcadas como tales.

### Contenido real del zip de resultados

- La guía (sección 2.3) dice que el zip trae `tdump`, `SETUP.CFG`, `CONTROL` y `MESSAGE`. La primera corrida real (10 de noviembre de 2026) trajo `tdump.txt`, `CONTROL.txt`, `SETUP.txt`, `MESSAGE.txt` y `README.txt`.
- El lector acepta `tdump` y `tdump.txt`. Si no encuentra ninguno, el error lista los archivos que sí trae el zip.
- Ese tdump real se guarda como dato de prueba (`apps/hysplit/tests/data/`).

### Consumo de cuota

- Una corrida nueva cuesta un envío, entre 1 y 3 consultas de estado (sección 5) y una descarga: unas 3 a 5 llamadas de las 250 diarias.
- Las corridas repetidas salen de la caché y no consumen cuota (sección 1).

### Key en cada instalación

- La key del proyecto académico se usó para el desarrollo y la validación. No se distribuye: no va en el repositorio, ni en el instalador, ni en las imágenes.
- Cada instalación (servidor o computador) configura la key de la READY Web API de su usuario o entidad, que se solicita a NOAA (ARL). La cuota de 250 llamadas diarias es por key.
- El cliente de HYSPLIT está aislado tras la interfaz `HysplitClient`. Otra forma de ejecutar HYSPLIT, por ejemplo una instalación propia del modelo con los archivos meteorológicos de NOAA, se integraría como un adaptador más sin cambiar el resto del sistema, que solo lee el `tdump`.

## 20. Puntos de calor FIRMS en la exportación de una corrida

En el mapa, los puntos de calor se consultan por el área visible y las fechas del filtro (sección 8). Los archivos exportados traen además, para cada corrida, los puntos de calor cercanos a la trayectoria, para que el usuario los tenga junto a la trayectoria en su SIG (`apps/firms/runs.py`).

### Qué puntos de calor se incluyen

- **Área:** las detecciones a menos de `FIRMS_RUN_BUFFER_KM` (25 km por defecto) de alguna trayectoria. La distancia se mide sobre el elipsoide (`ST_DWithin` y `ST_Distance` sobre `geography`) y va en el campo `dist_km`.
  - Es el mismo criterio de las estaciones SISAIRE (sección 16): un criterio espacial de selección, no una atribución causal. `LEAME.txt` lo dice de forma explícita.
- **Periodo:** las horas que cubre la corrida, las mismas de la tabla de mediciones (`run_window`). Cada punto de calor es el paso de un satélite, y VIIRS y MODIS pasan unas pocas veces al día. Por eso un periodo sin detecciones no significa que no hubo fuego; `LEAME.txt` también lo aclara.
- **Satélites:** los de `FIRMS_DEFAULT_SOURCES` (S-NPP, NOAA-20 y MODIS).

### Procesamiento estándar (SP) o casi tiempo real (NRT)

- FIRMS publica cada satélite en dos versiones:
  - NRT: los últimos meses.
  - SP: el histórico ya reprocesado.
- Los rangos no se superponen. La consulta del 10 de noviembre de 2026 dio, por ejemplo:
  - VIIRS S-NPP: SP hasta el 31/07/2026 y NRT desde el 01/08/2026.
  - MODIS: SP hasta el 31/08/2026 y NRT desde el 01/09/2026.
- Air Tracker consulta esas fechas en `/api/data_availability/csv/{MAP_KEY}/ALL` (en caché 6 horas y registrada en `ApiLog`). Para cada satélite usa SP en los días que ya publicó y NRT después.
- Nunca se combinan las dos versiones del mismo satélite en un día: la misma detección aparecería dos veces.
- Así, una corrida de febrero de 2025 trae puntos de calor SP y una de la semana pasada trae puntos de calor NRT, sin que el usuario elija la fuente.

### Descarga y caché

- Se consulta el rectángulo de las trayectorias, ampliado en `FIRMS_RUN_BUFFER_KM`, con la misma función y la misma caché por bloques del mapa (`ensure_hotspots`). Después se filtra por distancia en PostGIS.
- La descarga ocurre al pedir el archivo; para una corrida de 48 horas son 3 a 6 llamadas en paralelo. El límite de FIRMS es de unas 5.000 llamadas cada 10 minutos.
- La huella del archivo (`content_signature`) incluye los puntos de calor. Si FIRMS falla o llegan detecciones nuevas, el archivo se vuelve a generar en la siguiente descarga.
- Si FIRMS no responde o falta `FIRMS_MAP_KEY`, el archivo se genera igual, con el estado en `LEAME.txt`, en la carpeta del KMZ y en los metadatos del GeoJSON (`puntos_calor_estado`).
- Hay un máximo de `FIRMS_MAX_FEATURES` puntos de calor; si se llega a él, el estado lo indica.

### En el mapa

- Al abrir una corrida completada, la capa "Puntos de calor cercanos a la corrida" muestra los mismos puntos de calor del archivo (`GET /api/runs/{id}/hotspots/`). Se dibujan más grandes y con borde oscuro, y la ventana de cada uno trae la distancia a la trayectoria.
- El panel de estado indica cuántos son y de qué fuentes. La capa general de puntos de calor sigue con su propio filtro de fechas y fuentes.
- Al abrir la corrida, ese filtro pasa solo a las fechas de la corrida y a las fuentes que usó (SP o NRT); al cerrarla vuelve a los puntos de calor actuales (sección 15). Antes había un botón "Ver focos del periodo" (nombre de entonces) que cambiaba solo las fechas: en una corrida antigua seguía pidiendo NRT y no mostraba nada.
- Se encontró en la prueba de la corrida #9 (Bogotá, 20/02/2025): el archivo traía bien los 24 puntos de calor SP, pero el mapa mostraba los del día.

### Campos

`corrida`, `id_pcalor`, `fuente`, `satelite`, `instrum`, `fecha_utc`, `fecha_loc`, `confianza`, `brillo_k`, `frp_mw`, `dia_noche`, `lat`, `lon` y `dist_km`. La descripción de cada uno va en `LEAME.txt`, con la cita de FIRMS que piden sus condiciones de uso.

## 21. Barra lateral tipo rail de iconos con paneles flotantes

La interfaz principal deja la columna apilada de paneles y pasa a un rail delgado de iconos (`frontend/src/components/Sidebar/`), uno por sección (origen, corrida, resultados, puntos de calor, estaciones), ordenado según el flujo de trabajo del técnico, para que el mapa sea el protagonista.

### Comportamiento

- Un solo panel abierto a la vez. Todos los paneles **permanecen montados** y se ocultan con el atributo `hidden`: al cambiar de sección cada panel conserva su estado interno (campos del formulario, filtros, scroll del histórico). El costo es solo de render; ningún panel oculto hace consultas ni timers propios (el trabajo en segundo plano vive en hooks de `App`, igual que antes).
- La sección abierta la controla `App` mediante `useRailSection`: clic en un icono expande o colapsa (colapsar borra la persistencia), y la última sección se recuerda en localStorage (`airtracker.railSection`, validada contra las secciones existentes). Por defecto no hay ninguna abierta: el mapa manda y los badges guían.
- El envío de una corrida salta automáticamente a la sección "resultados" (estado + histórico/cuota unificados), donde se vigila su avance.
- El encabezado, el aviso de responsabilidad y el panel inferior de atributos no cambiaron.

### Badges y errores en el rail

- Icono "resultados": estado de la corrida sin expandir — spinner azul en cola, naranja calculando, punto verde completada, rojo fallada (`RUN_BADGE_CLASS` en `App.tsx`, exhaustivo por estado).
- Error de una capa (histórico/cuota/seguimiento, FIRMS, SISAIRE): punto rojo al pie del icono de su sección, con el mensaje completo en el tooltip (`sectionErrors` en `App`).
- Error de configuración global (backend sin responder): ⚠ al pie del rail, siempre visible, con el mensaje en el tooltip y el aviso detallado al expandir cualquier sección.
- Los errores de una capa no bloquean el resto: con FIRMS caído se sigue pudiendo correr HYSPLIT y ver estaciones. El error global sí indica que la app entera no funciona.

### Estructura

`Sidebar/` agrupa todo lo de la barra lateral: `Sidebar.tsx` (composición, controlada por `App`), `SidebarRail.tsx` (nav de iconos y badges), `sections.ts` (ids y etiquetas, única fuente de verdad), `icons.tsx` (SVG inline, sin dependencias nuevas), `useRailSection.ts` (estado y persistencia) y `Sidebar.css` (estilos propios, fuera de `index.css`). Textos en español, identificadores en inglés, según las convenciones del repo.

## 22. Ajustes pedidos por el IDEAM (noviembre de 2026)

En la revisión de noviembre de 2026 el IDEAM pidió seis cambios. Cinco se implementaron; el otro no se puede hacer con la READY Web API.

### Terminología e interfaz

- **Dirección:** las opciones se llaman "Retrotrayectoria (backward)" y "Trayectoria (forward)", en lugar de "Hacia adelante". El valor interno sigue siendo `forward` y `backward`, así que las corridas guardadas no cambian. El nombre legible de las exportaciones usa `trayectoria` o `retrotrayectoria`.
- **Puntos de calor:** en la interfaz, las exportaciones y la documentación se dice "puntos de calor" en lugar de "focos". En los archivos cambian la capa (`puntos_calor`), el identificador (`id_pcalor`), el valor del campo `capa` del GeoJSON (`punto_calor`) y sus metadatos (`puntos_calor_estado` y `puntos_calor_fuente`). Los nombres internos del código (`FireHotspot`, `hotspots`) no cambian.
- **Perfil vertical:** es lo primero de la tabla de atributos, antes de los atributos de entrada y salida.

### Archivo meteorológico usado

- **Pedido:** poder elegir el archivo GDAS (por ejemplo `gdas1.nov26.w1`), como en la web de HYSPLIT.
- **Restricción:** la READY Web API no tiene un parámetro para el archivo. NOAA lo escoge según `startDate`, `startHour` y la duración (guía v0.7.0, sección de trayectorias). Se acordó con el equipo no ofrecer la elección y, en cambio, **mostrar qué archivo se usó**.
- **Cómo se obtiene:** HYSPLIT declara en el encabezado del `tdump` cada archivo que leyó (modelo y fecha de inicio), y en cada nodo, el número del archivo con que lo calculó (`apps/hysplit/meteorology.py`). No hay que guardar nada nuevo: el `tdump` ya está en la corrida.
- **Nombre:** GDAS1 se publica en archivos semanales `gdas1.<mes><año>.w<n>`. w1 empieza el día 1, w2 el 8, w3 el 15, w4 el 22 y w5 el 29. Si el archivo empieza en uno de esos días a las 00 UTC, se muestra ese nombre. Si no, se muestran el modelo y la fecha de inicio (por ejemplo, en GFS el ciclo de pronóstico).
- **Varias semanas:** si la corrida cruza semanas, se listan todos los archivos que usó, con cuántos nodos se calcularon con cada uno.
- **current7days:** para las semanas que NOAA aún no publica como archivo semanal se usa `current7days`, con los mismos análisis GDAS. El encabezado del `tdump` no distingue los dos casos. Por eso, si la corrida se calculó menos de dos días después de terminar la semana, se muestra "gdas1.nov26.w3 (o current7days)".
- **Dónde se ve:** en los atributos de entrada (fila "Archivo meteorológico") y en el campo `arch_met` de la capa `trayectorias` de las exportaciones.
- **Ejemplo real:** la salida de NOAA guardada para las pruebas (retrotrayectoria de 48 h desde Bogotá, inicio el 20/02/2025 a las 18 UTC) declara `GDAS 25 2 15`, es decir `gdas1.feb25.w3`: la semana del 15 al 21 de febrero, que contiene todo el periodo simulado. La validación contra la web de READY está en [testing-hysplit-runs-api-vs-web/validacion-hysplit.md](testing-hysplit-runs-api-vs-web/validacion-hysplit.md).

### GDAS 0,5° y GFS 0,25° de archivo: no disponibles

- La web de HYSPLIT ofrece tres archivos históricos: GDAS 1° (desde 2005), GDAS 0,5° (09/2007–06/2019) y GFS 0,25° (desde 06/2019).
- La READY Web API solo documenta **GDAS1** como archivo (guía v0.7.0, anexo A). Su `GFS0p25` es el pronóstico de 84 h, no el archivo histórico. Por eso Air Tracker solo ofrece GDAS1 para fechas pasadas.
- Si el IDEAM corre HYSPLIT en su servidor (sección 19, opción 2), los otros archivos sí se podrían usar, porque NOAA los publica para descarga.

### Radio ajustable de puntos de calor y estaciones

- **Pedido:** cambiar en tiempo real los 25 km del radio, por separado para las estaciones SISAIRE y los puntos de calor, para revisar qué hay a distintas distancias.
- **Interfaz:** en el panel de estado de la corrida hay un deslizador con casilla numérica para cada capa, en km enteros. Va de 1 km a `RUN_BUFFER_MAX_KM` (100 km por defecto). El valor inicial sigue siendo el de `FIRMS_RUN_BUFFER_KM` y `SISAIRE_STATION_BUFFER_KM`.
- **API:** `GET /api/runs/{id}/hotspots/?buffer_km=` y `GET /api/runs/{id}/stations/?buffer_km=`. Las exportaciones reciben `?hotspots_km=` y `?stations_km=`. Un valor fuera de rango responde 400. Sin parámetro se usa el valor por defecto, así que los clientes anteriores no cambian.
- **Consultas:** la interfaz consulta 400 ms después de que el control deja de moverse, para no pedir cada kilómetro. Mientras llega la respuesta, el mapa y las tablas conservan lo anterior con el aviso "Actualizando…".
- **Costo:**
  - Puntos de calor: un radio mayor amplía el rectángulo que se pide a FIRMS. Solo se descargan los bloques que no estén en la caché, y el límite de FIRMS (unas 5.000 llamadas cada 10 minutos) da margen de sobra.
  - Estaciones: la lista sale al instante de PostGIS. Pero cada estación nueva necesita sus mediciones, y las del año en curso vienen del portal SISAIRE, que atiende una descarga a la vez. Por eso un radio grande puede tardar uno o dos minutos. La caché por estación y día evita repetir descargas.
  - Ninguno consume cuota de NOAA: la trayectoria ya está calculada.
- **Por qué 100 km como máximo:** cubre los análisis regionales que se plantearon sin permitir consultas que crucen medio país y saturen el portal SISAIRE. Es configurable.
- **Exportaciones:** usan los radios que se ven en pantalla. `LEAME.txt` y los metadatos anotan el radio, y la huella del archivo lo incluye, así que cambiar el radio genera un archivo nuevo.
- **Estaciones en el mapa:** la capa "Estaciones cercanas a la corrida" resalta las que están dentro del radio de estaciones, igual que los puntos de calor: el mismo rombo, más grande y con borde oscuro. Usa los mismos datos de la tabla (`GET /api/runs/{id}/stations/`), así que no hay consultas nuevas.
  - Su ventana muestra la distancia a la trayectoria y cuántas mediciones horarias hay de cada contaminante. Se arma con componentes de React y no con la capa GeoJSON, para que los conteos se actualicen mientras se descargan las mediciones sin cerrar la ventana.
  - "Ver valores en la tabla" abre la tabla de atributos en los valores de esa estación. La estación elegida se marca con un halo en el mapa y en la fila de la tabla, y la selección es la misma desde el mapa o desde la tabla.
- **Descargas en curso:** la descarga de mediciones sigue bloqueada por corrida. Si el usuario cambia el radio mientras otra está en curso, la siguiente consulta del panel (cada 5 s) encola la que falta cuando la anterior termina.

## 23. Estado global con tiendas Zustand y varias corridas a la vez

- **Decisión:** pasar de un solo `useState` por pieza en `App.tsx` a **tiendas Zustand por dominio**, con selectores. Zustand (5.x, ~1 kB) se eligió sobre el Context de React por los sondeos de estado cada 3 s: con tiendas solo re-renderiza quien consume el dato que cambió, y con Context cada aviso re-renderizaba a todos los suscriptores, mapa incluido.
- **Tiendas:**
  - `modules/status/store.ts` — corridas abiertas a la vez con una activa: lista con color propio (`RUN_COLORS`, posición fijada al abrirla y estable ante cierres), caché de trayectorias por corrida y selecciones por corrida (nodo, estación, filtros de trayectoria, fechas de puntos de calor, panel de atributos abierto). Abrir agrega, no reemplaza; cerrar limpia la corrida con todo lo suyo, y cerrar la última restablece la vista como al entrar.
  - `modules/map/store.ts` — origen, área visible, capas del control del mapa, encuadres a pedido ("Seleccionar"/foco) y la llave que remonta origen y formulario al restablecer.
  - `modules/config/store.ts` — configuración del backend (una carga con aborto) y radios elegidos; los radios vigentes resuelven la elección del usuario o los valores por defecto del backend.
- **Patrón:** los módulos leen la tienda con selectores y las acciones van por `useStore.getState()` en handlers de eventos (a prueba de cierres viejos). Selectores que derivan arreglos usan `useShallow` o `useMemo` sobre referencias estables de la tienda; `update()` devuelve el mismo estado si nada visible cambió, así el sondeo sin novedades no re-renderiza. `App.tsx` quedó como composición de secciones.
- **Seguimiento multi-corrida (`useRunsTracking`):** sondea **todas las corridas pendientes abiertas** (más la activa y las completadas sin trayectoria en caché) con sondeo, temporizador y `AbortController` propios por corrida. Cada corrida avanza sola aunque no esté activa; sus trayectorias se piden una sola vez y quedan en la caché de la tienda. Se pide una trayectoria solo si el caché no la tiene: si el pedido se aborta (porque la lista de seguimiento cambió) o falla, el rearranque o reintento lo repite. Cuando cambia la lista de seguimiento, los sondeos de todas las corridas se reinician juntos, lo que mantiene simple el control de los temporizadores.
- **Interfaz resultante:** la barra lateral separa "Estado de la corrida" (lista de abiertas con color, "Seleccionar" —activa la corrida y centra el mapa solo si tiene trayectoria— y cerrar por corrida) e "Histórico y cuota". La tabla de atributos agrupa a la derecha el selector de corrida (todas las abiertas, incluidas pendientes y falladas; sin resultados mientras no tengan datos) y el menú "Descargar" con los avisos de exportación dentro. El color de la corrida se ve en el mapa, el histórico y la lista de estado; el selector no lleva muestras porque las `<option>` nativas no pintan fondo de forma confiable entre navegadores.

## 24. Instalador local para Windows

**Contexto.** Además del despliegue en servidor, Air Tracker se puede instalar en los computadores del personal técnico del IDEAM. La instalación de desarrollo (clonar, `.env` a mano, cargar el DANE con comandos) no es razonable para ellos, así que se hizo un instalador.

**Decisión.** Un instalador de Windows (`AirTracker-Setup-X.Y.Z.exe`, Inno Setup) que monta Air Tracker **sobre Docker**, con imágenes ya compiladas publicadas en GitHub Container Registry. Instala solo lo de Air Tracker:

- `compose.yml`;
- el lanzador `air-tracker.ps1`;
- los límites del DANE.

Al terminar, pide las claves en una ventana y arranca la aplicación. GitHub Actions lo genera al subir una etiqueta `vX.Y.Z` (`.github/workflows/release.yml`; guía en [publicar-version.md](publicar-version.md)).

**Alternativas descartadas.**

| Alternativa | Por qué no |
| --- | --- |
| Instalador "nativo" sin Docker (PostgreSQL + PostGIS, Redis, Python + GDAL y Nginx empacados para Windows) | Redis no tiene versión oficial para Windows, Celery no soporta Windows oficialmente y PostGIS + GDAL son frágiles de empacar. Sería una segunda aplicación que mantener, distinta de la del servidor. |
| Versión "de escritorio" simplificada (SQLite, sin Celery) | Reescribir la caché, la cola y las consultas espaciales, y alejarse del despliegue final. |
| Incluir Docker en el instalador | Docker Desktop es de pago para organizaciones grandes, y el IDEAM probablemente lo es; además requiere permisos de administrador y WSL 2. Se deja como **requisito previo**: cada entidad lo instala con la licencia que le corresponda o usa una alternativa gratuita (Rancher Desktop). El instalador lo advierte, pero no lo descarga. |
| Pantalla web dentro de la aplicación para las claves | Habría que guardar secretos en la base de datos y exponer una pantalla para cambiarlos en una aplicación que aún no tiene autenticación. En el servidor sería un riesgo. Las claves siguen en `.env`, como en desarrollo y en el servidor; la ventana es del lanzador. |

**Detalles de implementación.**

- **Mismas imágenes que el servidor.**
  - `deploy/compose.yml` sirve para los dos casos; `deploy/compose.server.yml` le agrega HTTPS con `nginx/production.conf`.
  - La imagen `web` ([deploy/web.Dockerfile](../deploy/web.Dockerfile)) trae el frontend compilado y `nginx/app.conf`.
  - El backend se compila con `INSTALL_DEV=false`, sin pytest ni ruff.
  - El `docker-compose.yml` de la raíz sigue siendo solo para desarrollo.
- **Versión fijada.** El instalador escribe su versión en el archivo `VERSION`. El lanzador la pasa como `AIR_TRACKER_VERSION`, así que cada instalador usa exactamente las imágenes con que se probó. Al actualizar, Compose descarga las nuevas.
- **Instalación por usuario.**
  - Va en `%LOCALAPPDATA%\Programs\Air Tracker` (`PrivilegesRequired=lowest`), así que el instalador no pide administrador; Docker sí lo pide, pero aparte.
  - El puerto se publica solo en `127.0.0.1` (`AIR_TRACKER_BIND`): sin autenticación, la aplicación no queda expuesta a la red del IDEAM.
- **`.env` generado.**
  - El lanzador crea el `.env` desde `deploy/env.template`, con `DJANGO_SECRET_KEY` y `POSTGRES_PASSWORD` aleatorias (`RandomNumberGenerator`).
  - Lo escribe en UTF-8 sin BOM, porque Compose no reconoce la primera variable si hay BOM.
  - La key de HYSPLIT es obligatoria en la ventana: con `HYSPLIT_MODE=live` y sin key, Django no arranca (chequeo `hysplit.E002`). La de FIRMS es opcional.
  - Al actualizar, el `.env` se conserva y la ventana aparece ya llena.
- **DANE sin pasos manuales.**
  - El instalador trae los 10 archivos del MGN 2021 (75 MB comprimidos; no están en git).
  - El flujo los descarga del adjunto de la versión `datos-dane`.
  - El backend los carga en el primer arranque con `DANE_LOAD_ON_START=true` (`load_dane_boundaries --if-empty`, unos 35 s).
  - El `start_period` del chequeo de salud del backend es de 900 s para que esa primera carga no se tome como falla.
- **Primer arranque sin carreras.**
  - El chequeo de salud de PostgreSQL es por TCP (`pg_isready -h 127.0.0.1`), en los dos compose. Al crear la base, la imagen de Postgres corre unos segundos un servidor temporal solo por socket para inicializar PostGIS. El chequeo sin `-h` lo daba por listo, el backend fallaba al migrar y Compose abortaba el `up`. Pasó en 1 de 5 primeros arranques; con el cambio, 3 de 3 limpios.
  - Además, el lanzador reintenta el `up` una vez, lo que cubre cortes de red durante la descarga.
- **Lanzador ([deploy/windows/air-tracker.ps1](../deploy/windows/air-tracker.ps1)).** PowerShell 5.1, que viene con Windows, sin dependencias. Acciones `setup`, `start`, `stop`, `configure`, `diagnose` y `uninstall`.
  - `start` abre Docker Desktop si está instalado (para todos o por usuario) y avisa si el puerto está ocupado. Espera a `/api/health/` y abre el navegador.
  - `diagnose` reemplaza las claves por `***` en el archivo que genera.
  - El archivo va en UTF-8 con BOM y CRLF (`.gitattributes`), porque sin BOM PowerShell 5.1 daña las tildes.
- **Desinstalación.** Quita contenedores e imágenes, y pregunta si borra los volúmenes; si se conservan, también se conserva el `.env`, porque la contraseña de la base de datos ya está fijada en el volumen. Se ejecuta desde `CurUninstallStepChanged` y no desde `[UninstallRun]`, porque allí `Check` se evalúa al instalar. En modo silencioso conserva los datos.
- **Firma digital.** El instalador no está firmado (un certificado de firma de código es de pago), así que Windows SmartScreen pide confirmar al ejecutarlo: "Más información → Ejecutar de todas formas". Si el IDEAM tiene un certificado de firma de código, puede firmar el `.exe` sin cambiar nada más.

**Verificado en Windows 11 con Docker Desktop.**

- **Instalación silenciosa:** quedan los archivos y los accesos del menú Inicio.
- **Primer arranque:** 63 s con las imágenes ya presentes; incluye 320 estaciones y la carga del DANE (33 departamentos y 1121 municipios en 34 s).
- **Segundo arranque:** 15 s, sin recargar nada.
- **Flujo completo con el cliente simulado:**
  - corrida completada;
  - 56 puntos de calor y 42 estaciones con mediciones a 25 km;
  - búsqueda de municipios;
  - exportación a Shapefile con todas las capas.
- **Diagnóstico:** sin claves en el archivo.
- **Desinstalación silenciosa:** quita contenedores, imágenes, archivos y accesos, y conserva volúmenes y `.env`.

**Características de la instalación local.**

- Cada computador es independiente (histórico y caché propios).
- Las 250 llamadas diarias son por key de HYSPLIT, la de cada usuario o entidad.
- Si una directiva del equipo bloquea los scripts de PowerShell, el área de TI debe permitir el lanzador.
