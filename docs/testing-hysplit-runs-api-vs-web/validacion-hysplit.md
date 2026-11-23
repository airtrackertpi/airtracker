# Validación de corridas HYSPLIT con datos reales (historia 4)

Resultado de la validación de punta a punta contra la READY Web API de NOAA con la key real
del proyecto (criterios 1 y 3 de §6.11 de las
[especificaciones de diseño](../especificaciones-de-diseno.md)).
Ejecutada el 23 de noviembre de 2026, desde la interfaz web, con el sistema completo en
Docker (`HYSPLIT_MODE=live`) y la key `HYSPLIT_API_KEY` cargada en `.env`.

## Método

1. Cada caso de la matriz se lanzó desde la interfaz de Air Tracker (flujo completo del
   técnico: formulario → panel de estado → trayectoria en el mapa → indicador de cuota).
2. Los mismos parámetros (los que NOAA recibió: coordenadas ya redondeadas, hora entera UTC)
   se corrieron en la web clásica de HYSPLIT de READY y se descargó su `tdump`.
3. El `tdump` de la web se comparó punto a punto contra el `tdump` que Air Tracker guarda en
   la base de datos: latitud, longitud, altura AGL y presión de cada nodo horario, por nivel.
4. La comparación se hizo nodo a nodo con el comando `comparar_tdump`
   (`apps/hysplit/management/commands/comparar_tdump.py`), que compara los dos `tdump` crudos
   por trayectoria, hora, latitud, longitud, altura y presión, aplica la tolerancia y emite un
   veredicto por corrida (los nodos sin contraparte se excluyen y se reportan):

   ```shell
   docker compose exec backend python manage.py comparar_tdump <id_corrida> <tdump_de_ready.txt> \
       [--tolerancia 0.05]
   ```

## Matriz ejecutada

Las posiciones horarias de Air Tracker coinciden con las de la web de READY para todos los
nodos compartidos. La tolerancia acordada es de **0.05° (≈ 5 km) por punto horario**,
propuesta a validar con el IDEAM (§6.11 deja los umbrales como propuestas).

| Corrida | Dirección | Dataset | Duración | Alturas (m) | Δ lat máx | Δ lon máx | Veredicto |
| --- | --- | --- | --- | --- | --- | --- | --- |
| #21 | retro | GDAS1 | 24 h | 500, 1500 | 0.017° | 0.041° | ✅ |
| #22 | retro | GDAS1 | 72 h | 500, 1000, 1500 | 0.033° | 0.041° | ✅ |
| #23 | proa | GDAS1 | 48 h | 500, 1000, 1500 | 0.021° | 0.025° | ✅ |
| #25 | proa | GFS0p25 (pronóstico) | 12 h | 500, 1000, 1500 | 0.000° | 0.000° | ✅ exacta |
| #26 | proa | GDAS1 | 24 h | 500, 1000, 1500 | 0.034° | 0.027° | ✅ |

La corrida #24 (retro, GFS0p25, 12 h) fue un lanzamiento accidental durante la validación:
completó el ciclo correcto y consumió sus 3 llamadas (cuenta incluida en la verificación de
cuota), pero no hace parte de la matriz ni se comparó contra la web; el caso de pronóstico
queda cubierto por la #25.

Patrón observado en GDAS1: coincidencia exacta en el origen y divergencia creciente con la
edad de la trayectoria, hasta ~0.05° en el extremo (≈ 3–5 km sobre recorridos de 400–600 km,
menos del 1 %). Causa identificada: **la instancia/versión de los archivos meteorológicos**,
no el modelo. La evidencia es el caso de pronóstico: cuando ambos servicios usaron el mismo
archivo GFS0p25 (mismo ciclo), los 36 nodos comparados fueron **idénticos** en posición,
altura y presión. Con GDAS1 cada servicio resuelve sus propias instancias de los archivos
semanales y los campos difieren levemente. No es posible forzar desde la API qué archivo
semana usa NOAA.

## Comparación visual en SIG

Esta carpeta guarda, para cada corrida comparada, el par de exportaciones en formato SIG que
permite ver la discrepancia sobre un mapa, además de la comparación numérica de este
documento:

```
testing-hysplit-runs-api-vs-web/
├── backward/
│   ├── #21 2026-11-10, 4.7, -74.22, 24h/     (retro, GDAS1)
│   └── #22 2026-11-16, 4.7, -74.2, 72h/      (retro, GDAS1)
└── forward/
    ├── #23 2026-11-10, 2.3, -76.4, 48h/      (proa, GDAS1)
    ├── #25 2026-11-23, 2.3, -76.4, 12h, GFS 0.25/   (proa, pronóstico)
    └── #26 2026-11-10, 8, -75.2, 24h/        (proa, GDAS1)
```

Cada carpeta de corrida trae:

- `air_tracker_corrida_<N>_<dataset>_<fecha>.zip` — exportación de Air Tracker (RF14):
  capas `trayectorias` (líneas por altura), `puntos` (nodos horarios), `estaciones`,
  `focos` y mediciones, en WGS 1984 (EPSG:4326).
- `gis_<id_job>.zip` — exportación "GIS" de la web de READY para el mismo job:
  `GIS_traj01_<id>.shp` con los nodos de la trayectoria, en NAD 1983 (EPSG:4269).
- Una captura de pantalla de la superposición de ambas capas.

Al cargarlas juntas en QGIS o ArcGIS las líneas se superponen en el origen y se separan
progresivamente con la edad de la trayectoria, exactamente como la comparación numérica:
la discrepancia es de kilómetros y no apreciable a escala nacional. Ambas proyecciones son
geográficas y el datum difiere (WGS 84 contra NAD 83), con una diferencia práctica de ~1 m,
despreciable frente a la celda del dataset meteorológico (28–111 km).

La corrida #24 (lanzamiento accidental, sin comparación) no tiene carpeta; el caso de
pronóstico quedó cubierto por la #25.

## Ciclo de vida, estados y fallos

- Las 6 corridas pasaron por los estados reales de NOAA (`QUEUED` → `RUNNING`/`COMPLETED`)
  y todas terminaron `COMPLETED` con **una sola consulta de estado** (la primera, a los
  3 minutos, ya encontraba la corrida terminada): el calendario 180/120/60 s recomendado por
  NOAA en la guía de autenticación evitó consultas desperdiciadas.
- **Reanudación tras reinicio del worker:** con la corrida #26 enviada y pendiente de su
  primera consulta de estado se reinició el contenedor `worker`. La consulta programada se
  ejecutó a su hora, la corrida completó y **no hubo doble envío a NOAA** (un solo `submit` en
  el registro de auditoría). El caso de la tarea perdida con reanudación por Celery Beat está
  cubierto además por la prueba automatizada `test_stalled_runs_are_resumed`.
- Una corrida consume 3 llamadas: 1 envío + 1 consulta de estado + 1 descarga.
- El pronóstico quedó con vencimiento: `expires_at` = hora de completada + 6 h
  (`HYSPLIT_FORECAST_TTL_HOURS`); el histórico GDAS1 no vence.
- No ocurrió ningún `CRASHED` ni `EXPIRED` real durante la matriz. El tratamiento de ambos
  estados (corrida en error con mensaje claro, sin quedar "calculando") quedó cubierto por la
  prueba automatizada `test_expired_run_fails_with_a_clear_message`
  (`backend/apps/hysplit/tests/test_services.py`) y por la prueba existente de `CRASHED`.

## Caché y deduplicación (criterio 3 de §6.11)

- Repetir la corrida #23 con parámetros idénticos desde la interfaz devolvió la respuesta con
  la marca "servida desde caché" de forma inmediata, **sin crear corrida nueva y sin una sola
  llamada nueva a NOAA** (verificado en el registro de auditoría y en el contador de NOAA).
- Solicitar dos veces la misma corrida mientras estaba en curso creó **una sola corrida y un
  solo envío**; la segunda solicitud se asoció a la existente.

## Cuota

- El indicador de la interfaz coincidió en todo momento con el consumo que NOAA reporta en
  sus respuestas (`dailyCounts`): la cuota toma el mayor valor entre el conteo local del
  registro de auditoría y el reportado por NOAA (sección 6 de
  [decisiones técnicas](../decisiones-tecnicas.md)). Al cierre: indicador 20/250, igual al
  contador de NOAA; 18 llamadas fueron de Air Tracker (6 corridas × 3).
- Presupuesto de la validación: 18 llamadas de las 20 previstas.
- Hallazgo: el contador de NOAA incluyó **3 llamadas que Air Tracker no hizo**, ejecutadas al
  comparar contra la web de READY con la sesión iniciada con la cuenta del proyecto. Las
  corridas desde la web hechas sin sesión no afectaron el contador. Conclusión operativa: la
  web de READY autenticada consume la misma cuota de la key; para validar sin gastar cuota
  conviene usar la web sin iniciar sesión.

## Diferencias conocidas entre la API y la web de READY

- Para una corrida de *N* horas, la API entrega *N* nodos (edades 0 a N−1) y la web entrega
  *N+1* (0 a N): el nodo final no llega por la API. Las posiciones de los nodos compartidos
  coinciden. Si el IDEAM necesita el nodo final, se obtiene de la corrida de la web o se
  consulta a NOAA por la vía institucional.
- La API resuelve automáticamente qué archivos semanales GDAS1 descargar según el periodo de
  la trayectoria (verificado: una corrida que cruza el límite entre dos semanas usó
  exactamente esas dos). La web exige elegir los archivos a mano.
