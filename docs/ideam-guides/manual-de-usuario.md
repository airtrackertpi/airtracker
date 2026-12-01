# Manual de usuario de Air Tracker

Este manual explica cómo usar Air Tracker: elegir un origen, calcular trayectorias y retrotrayectorias HYSPLIT, y revisar en el mismo mapa los puntos de calor FIRMS y las estaciones SISAIRE cercanas. También explica cómo exportar los resultados a SIG. Está dirigido al personal técnico de la Subdirección de Estudios Ambientales del IDEAM.

Para instalar la aplicación, vea la [guía de instalación local](instalacion-local.md).

> **Herramienta informativa.** Air Tracker superpone y presenta información de NOAA (HYSPLIT), NASA (FIRMS) e IDEAM (SISAIRE). No es un pronunciamiento oficial del IDEAM. No hace análisis estadístico, correlaciones, puntuaciones ni atribución causal: que un punto de calor o una estación queden cerca de una trayectoria es un criterio espacial de selección, no una relación de causa. La interpretación corresponde al usuario.

## Contenido

1. [Abrir Air Tracker](#1-abrir-air-tracker)
2. [La pantalla](#2-la-pantalla)
3. [Recorrido rápido](#3-recorrido-rápido)
4. [Elegir el origen](#4-elegir-el-origen)
5. [Calcular una corrida](#5-calcular-una-corrida)
6. [Cargar varias corridas desde Excel](#6-cargar-varias-corridas-desde-excel)
7. [Seguir el estado de las corridas](#7-seguir-el-estado-de-las-corridas)
8. [Ver los resultados en el mapa](#8-ver-los-resultados-en-el-mapa)
9. [La tabla de atributos](#9-la-tabla-de-atributos)
10. [Radio de búsqueda](#10-radio-de-búsqueda)
11. [Puntos de calor (FIRMS)](#11-puntos-de-calor-firms)
12. [Estaciones SISAIRE y sus mediciones](#12-estaciones-sisaire-y-sus-mediciones)
13. [Exportar los resultados](#13-exportar-los-resultados)
14. [Histórico y cuota](#14-histórico-y-cuota)
15. [Recomendaciones para interpretar](#15-recomendaciones-para-interpretar)
16. [Preguntas frecuentes](#16-preguntas-frecuentes)
17. [Glosario](#17-glosario)

## 1. Abrir Air Tracker

- **Instalación local en Windows:** abra el acceso **Air Tracker** del menú Inicio o del escritorio. La aplicación se abre en el navegador, en <http://localhost:8080>. Si está detenida, el acceso la inicia primero.
- **En un servidor:** abra la dirección que le indique el área de TI.

Se recomienda Chrome, Edge o Firefox actualizados, en una pantalla de al menos 1366 × 768.

## 2. La pantalla

| Zona | Qué contiene |
| --- | --- |
| **Encabezado** (arriba) | Nombre de la aplicación. A la derecha pueden aparecer avisos del estado de las fuentes: **HYSPLIT simulado** (las trayectorias no vienen de NOAA, solo para pruebas), **FIRMS sin configurar** (falta la clave de FIRMS) o **Estaciones de ejemplo**. En uso normal no aparece ninguno. |
| **Aviso de herramienta informativa** | Debajo del encabezado. Se cierra con la **X** y no vuelve a aparecer en ese navegador. |
| **Barra lateral de íconos** (izquierda) | Seis secciones, en el orden del trabajo: **Ubicación de origen**, **Corrida HYSPLIT**, **Estado de la corrida**, **Histórico y cuota**, **Puntos de calor (FIRMS)** y **Estaciones SISAIRE**. Un clic en un ícono abre su panel flotante sobre el mapa; otro clic, o la **X** del panel, lo cierra. Al pasar el mouse sobre un ícono se ve su nombre. |
| **Mapa** (centro) | Mapa base de OpenStreetMap. Arriba a la derecha está el **control de capas**, que prende o apaga cada capa. La **leyenda** explica los símbolos. Se acerca con la rueda del mouse y se desplaza arrastrando. |
| **Tabla de atributos** (abajo) | Barra que se despliega con los resultados de la corrida activa y el menú **Descargar**. |

![Pantalla inicial de Air Tracker](../img/manual/01-pantalla-inicial.jpg)

*Figura 1. Pantalla inicial: barra lateral de íconos a la izquierda, mapa con puntos de calor y estaciones, leyenda y barra de la tabla de atributos abajo.*

**Señales en los íconos de la barra lateral.** Así se ve el estado sin abrir los paneles:

- **Estado de la corrida:**
  - un círculo girando: la corrida está en cola o calculando;
  - un punto verde: completada;
  - un punto rojo: error.
- **Cualquier sección:** un punto rojo indica un error en esa capa, por ejemplo, que no se pudo consultar FIRMS. Al pasar el mouse se lee el mensaje.

**Íconos "?".** Casi todas las opciones tienen un ícono **?** con una explicación breve. Al pasar el mouse o hacer clic se muestra el texto.

## 3. Recorrido rápido

1. Abra **Ubicación de origen** y haga clic en el mapa, busque un municipio o escriba coordenadas.
2. Abra **Corrida HYSPLIT**, elija:
   - fecha y hora (UTC);
   - dirección;
   - duración;
   - alturas;
   - dataset.

   Luego haga clic en **Calcular trayectoria**.
3. Se abre **Estado de la corrida**: *en cola → calculando → completada*. Con la API de NOAA tarda unos minutos; si la corrida ya se había calculado, sale al instante de la caché.
4. Al completarse, la trayectoria aparece en el mapa y se abre la **tabla de atributos**.
5. Revise los puntos de calor y las estaciones resaltados cerca de la trayectoria. Ajuste el **radio de búsqueda** si lo necesita.
6. En la tabla de atributos, **Descargar → Shapefile, KMZ o GeoJSON**: el menú prepara el archivo y le propone un nombre editable; confírmelo con **Guardar**.

## 4. Elegir el origen

Abra **Ubicación de origen**. Tiene tres pestañas:

| Pestaña | Cómo se usa |
| --- | --- |
| **Clic en mapa** | Haga clic en el punto deseado. Un clic en cualquier parte vacía del mapa cambia el origen, sin importar la pestaña abierta. Un clic sobre una trayectoria, un punto de calor o una estación no lo cambia. |
| **Municipio** | Escriba al menos parte del nombre y elija de la lista. No importan las tildes ni las mayúsculas. Para distinguir municipios con el mismo nombre, agregue el departamento, por ejemplo "rionegro antioquia". El origen queda en el centroide del municipio; si el centroide cae fuera de él, en un punto interior. En municipios extensos puede quedar lejos del casco urbano. |
| **Coordenadas** | Escriba latitud y longitud y haga clic en **Ubicar**. Acepta grados decimales (`4,61` y `-74,08`) o grados, minutos y segundos (`4°36'35" N` y `74°4'54" O`, también `4 36 35 N`). Acepta coma o punto decimal, y **O** o **W** para el oeste. Debajo se muestra cómo se interpretó. |

El recuadro **Origen actual** muestra el municipio y el departamento, y las coordenadas en ambos formatos. El mapa marca el origen con un símbolo propio (ver la leyenda).

![Panel Ubicación de origen con la búsqueda de municipio](../img/manual/02-origen.jpg)

*Figura 2. Búsqueda de un municipio en el panel Ubicación de origen.*

**Redondeo de coordenadas.** Antes de calcular, las coordenadas se redondean a 2 decimales (unos 1,1 km). Así, dos consultas casi en el mismo sitio comparten el resultado guardado y no gastan cuota de NOAA. Esta diferencia es muy pequeña frente a la resolución de los datos meteorológicos (28 a 111 km).

## 5. Calcular una corrida

Abra **Corrida HYSPLIT**. Arriba se repite el origen elegido; sin origen, el botón **Calcular trayectoria** queda inactivo.

| Campo | Qué es | Valores |
| --- | --- | --- |
| **Fecha de inicio (UTC)** y **Hora (UTC)** | Momento en que la masa de aire está en el origen. Debajo se muestra su equivalente en hora de Colombia. | HYSPLIT trabaja en **UTC**. Colombia es UTC−5: las 07:00 de Colombia son las 12:00 UTC. Solo horas enteras. |
| **Dirección** | **Retrotrayectoria (backward):** de dónde venía el aire que llega al origen. **Trayectoria (forward):** hacia dónde va el aire que sale del origen. | |
| **Duración (h)** | Horas simuladas hacia atrás o hacia adelante. | 1 a 120. La incertidumbre crece con la duración. |
| **Dataset** | Datos meteorológicos que usa el modelo. | **GDAS1 (archivo, 1°):** histórico global desde diciembre de 2004, para fechas pasadas. **GFS (pronóstico, 1°)** y **GFS 0,25° (pronóstico):** para fechas recientes o futuras. |
| **Alturas iniciales** | Altura sobre el terreno donde empieza cada trayectoria. | Hasta 3 por corrida; la primera es obligatoria (por defecto 500, 1.000 y 1.500 m). Cerca de la superficie (10–100 m) representa el aire a nivel del suelo; entre 500 y 1.500 m suele estar dentro de la capa de mezcla durante el día. |

Haga clic en **Calcular trayectoria**. El panel salta a **Estado de la corrida**.

![Formulario de la corrida HYSPLIT](../img/manual/03-corrida.jpg)

*Figura 3. Panel Corrida HYSPLIT con el origen elegido y los parámetros de la corrida.*

**Caché.** Si alguien ya calculó la misma corrida, con el mismo origen redondeado, fecha y hora, dirección, duración, alturas y dataset, el resultado sale al instante de la base de datos, sin gastar cuota, con el mensaje correspondiente. Si la misma corrida se está calculando en ese momento, la nueva solicitud se une a ella.

**Datos de pronóstico (GFS).** Una corrida con GFS es un **pronóstico del modelo, no una observación**. Así se marca en:

- el estado;
- la tabla de atributos (insignia **Pronóstico**);
- la leyenda;
- las ventanas de los nodos;
- los archivos exportados.

Los resultados con pronóstico vencen en la caché pasadas unas horas; los de GDAS1 sobre fechas pasadas no vencen.

**El archivo meteorológico no se elige.** La API de NOAA no permite elegir el archivo GDAS, a diferencia de la web de HYSPLIT: NOAA lo escoge según la fecha y la duración. Air Tracker muestra después qué archivo se usó (ver [sección 9](#9-la-tabla-de-atributos)).

## 6. Cargar varias corridas desde Excel

En **Corrida HYSPLIT**, el botón **Cargar desde Excel** crea varias corridas a la vez desde un archivo `.xlsx`, con una corrida por fila.

**Formato del archivo:**

- La forma más fácil de iniciarlo es el botón **Descargar formato**: baja una plantilla cuya primera hoja trae los encabezados correctos y con menú de opciones en `direccion` y `dataset`. Llene una corrida por fila debajo de los encabezados y cárguela sin cambiarlos.
- La plantilla tiene una segunda hoja, **Guía de campos**, con la explicación de cada columna: qué contiene, formato, ejemplo y si es obligatoria. Puede dejarla en el archivo: el cargador solo lee la primera hoja.
- La primera fila lleva los encabezados. No importan mayúsculas ni tildes ("Dirección" y "direccion" valen igual).
- Cada fila siguiente es una corrida. Las filas vacías se ignoran.

| Columna | Obligatoria | Ejemplo | Notas |
| --- | --- | --- | --- |
| `latitud` | Sí | `4.61` | Grados decimales, WGS 84. |
| `longitud` | Sí | `-74.08` | Negativa al oeste. |
| `fecha` | Sí | `2025-02-10` | AAAA-MM-DD, en UTC. Sirve una celda de fecha de Excel. |
| `hora` | Sí | `18` | 0 a 23, en UTC. |
| `direccion` | Sí | `backward` | `backward` (retrotrayectoria) o `forward` (trayectoria). |
| `duracion` | Sí | `48` | Horas, de 1 a 120. |
| `altura_1` | Sí | `500` | Metros sobre el terreno. |
| `altura_2`, `altura_3` | No | `1000`, `1500` | Pueden quedar vacías. |
| `dataset` | Sí | `GDAS1` | `GDAS1`, `GFS` o `GFS0P25`. |

**Reglas:**

- **Todo o nada.** Antes de crear la primera corrida se revisan todas las filas. Si alguna es inválida, no se crea ninguna y se indica qué filas fallan y por qué, por ejemplo: "Fila 4: dataset: …". Corrija el archivo y vuelva a cargarlo.
- **Máximo 50 corridas por archivo,** para no agotar la cuota de golpe. Si tiene más, divida el archivo.
- **Cuota.** Cada corrida nueva consume cuota de NOAA como si se hubiera pedido una a una. Las que ya estaban en la caché no consumen. Si la cuota disponible no alcanza, no se crea ninguna.
- Las corridas creadas quedan todas abiertas en **Estado de la corrida**; la última queda activa.

## 7. Seguir el estado de las corridas

**Estado de la corrida** lista las corridas abiertas. Cada una tiene un **color propio**: el mismo de sus líneas en el mapa y de su marca en el histórico.

| Estado | Significado |
| --- | --- |
| **En cola** | Esperando turno en NOAA. |
| **Calculando** | HYSPLIT está corriendo. |
| **Completada** | Resultado guardado y disponible. |
| **Error** | Falló NOAA o la lectura del resultado. Se muestra el motivo; puede volver a solicitarla. |

- **Seleccionar** vuelve **activa** una corrida: sus datos pasan a la tabla de atributos, al resumen y a las capas "cercanas a la corrida". Si ya tiene trayectoria, el mapa se centra en ella.
- La **X** cierra solo esa corrida; las demás siguen abiertas. Al cerrar la última, la vista vuelve a como al entrar.
- Puede tener varias corridas abiertas a la vez y compararlas en el mapa. Las pendientes siguen avanzando aunque no estén activas.

Para la corrida activa, el panel muestra:

- los parámetros;
- el estado en NOAA;
- los avisos de pronóstico;
- cuando está completada, el resumen de **puntos de calor cercanos** y el **Radio de búsqueda** ([sección 10](#10-radio-de-búsqueda)).

![Panel Estado de la corrida con el radio de búsqueda](../img/manual/04-estado-y-radio.jpg)

*Figura 4. Estado de la corrida completada, resumen de puntos de calor cercanos y radio de búsqueda. Abajo, la tabla de atributos con el perfil vertical.*

**¿Cuánto tarda?** Air Tracker consulta el estado en NOAA a los 3 minutos, luego a los 2 y después cada minuto, como recomienda NOAA para ahorrar cuota. Una trayectoria suele estar lista en pocos minutos. No hace falta tener el panel abierto: el ícono de la barra lateral muestra el avance.

## 8. Ver los resultados en el mapa

Al completarse una corrida, el mapa se centra en su trayectoria.

- **Una línea por altura.** Dentro del color de la corrida, la altura se distingue por el tono (claro, medio, oscuro) y por el trazo (continuo, guiones, puntos). La leyenda indica cuál es cuál.
- **Flechas:** indican el sentido en que avanza el aire con el tiempo. En una retrotrayectoria apuntan hacia el origen; en una trayectoria, se alejan de él.
- **Nodos:** los puntos de cada hora. Un clic en un nodo abre su ventana con:
  - fecha y hora;
  - horas desde el inicio;
  - altitud sobre el terreno;
  - presión;
  - coordenadas.

  El nodo se resalta también en el perfil vertical y en la tabla de puntos, y se abre la tabla de atributos.
- **Control de capas** (arriba a la derecha): prende o apaga cada capa:
  - Puntos de calor (FIRMS);
  - Puntos de calor cercanos a la corrida;
  - Estaciones SISAIRE;
  - Estaciones cercanas a la corrida;
  - Trayectorias HYSPLIT.
- **Varias corridas:** todas las abiertas se dibujan, cada una con su color. Los filtros de la tabla de atributos solo afectan a la corrida activa.

![Retrotrayectoria en el mapa con puntos de calor y estaciones cercanas](../img/manual/05-resultados-mapa.jpg)

*Figura 5. Retrotrayectoria de 48 h desde Bogotá a 500, 1.000 y 1.500 m. Los puntos de calor y las estaciones dentro del radio se resaltan con borde oscuro.*

## 9. La tabla de atributos

La barra inferior muestra **Tabla de atributos**, la corrida activa y la distancia recorrida por cada trayectoria.

- Un clic en la barra la abre o la cierra.
- Su altura se cambia arrastrando el borde superior; doble clic vuelve al tamaño inicial.
- A la derecha están el **selector de corrida activa** (todas las abiertas) y el menú **Descargar** ([sección 13](#13-exportar-los-resultados)).

Contenido, en orden:

1. **Perfil vertical.** Altitud de cada trayectoria según la hora. Muestra si la masa de aire va cerca de la superficie, donde miden las estaciones, o en altura. Un clic en un punto lo resalta también en el mapa y en la tabla de puntos.

   ![Perfil vertical de la corrida](../img/manual/06-perfil-vertical.jpg)

   *Figura 6. Perfil vertical: altitud de cada trayectoria en las 48 horas de la corrida.*
2. **Atributos de entrada:**
   - lugar y coordenadas del origen;
   - inicio en UTC y en hora de Colombia;
   - dirección, duración, alturas y dataset;
   - **archivo meteorológico** usado;
   - periodo simulado;
   - número de corrida y fecha de cálculo;
   - vigencia en caché.

   El archivo meteorológico se lee de la salida de HYSPLIT y se muestra con el mismo nombre que la web de HYSPLIT, por ejemplo `gdas1.feb25.w3`:
   - **Corridas que cruzan semanas:** aparecen varios archivos, cada uno con su número de nodos.
   - **"o current7days":** la semana aún no estaba publicada como archivo semanal y NOAA pudo usar `current7days`, que tiene los mismos datos.
3. **Atributos de salida.** Para cada altura:
   - distancia recorrida;
   - altitud mínima y máxima;
   - punto final;
   - número de municipios atravesados.

   Debajo están los **departamentos atravesados**, en orden desde el origen. Solo se listan divisiones de Colombia (límites del DANE, MGN 2021).

   ![Atributos de entrada y de salida](../img/manual/07-atributos.jpg)

   *Figura 7. Atributos de entrada, con el archivo meteorológico usado, y atributos de salida por altura.*
4. **Filtros.** Muestran solo una parte de la corrida en el mapa, el perfil y la tabla:
   - trayectorias por altura (botones que se prenden y apagan);
   - **departamento** (con el número de nodos en cada uno);
   - rango de **horas desde el inicio**.

   **Quitar filtros** vuelve a mostrar todo. Las exportaciones incluyen siempre la corrida completa.
5. **Puntos de la trayectoria.** Un botón por altura y la lista de **municipios atravesados**. Debajo, la tabla de nodos:
   - hora relativa, negativa en una retrotrayectoria;
   - fecha y hora en UTC y en hora de Colombia;
   - latitud y longitud;
   - municipio;
   - altitud sobre el terreno;
   - presión.

   Un clic en la hora relativa ubica el nodo en el mapa y en el perfil.

   ![Filtros y tabla de puntos de la trayectoria](../img/manual/08-filtros-y-puntos.jpg)

   *Figura 8. Filtros de la corrida, municipios atravesados y tabla de nodos.*
6. **Estaciones SISAIRE cercanas,** con sus mediciones ([sección 12](#12-estaciones-sisaire-y-sus-mediciones)).

## 10. Radio de búsqueda

Con una corrida completada activa, **Estado de la corrida** muestra el **Radio de búsqueda**. Son dos controles independientes, cada uno con un deslizador y una casilla numérica en kilómetros:

- **Puntos de calor:** distancia máxima a cualquier trayectoria de la corrida para incluir puntos de calor.
- **Estaciones SISAIRE:** lo mismo para estaciones.

Valores:

- por defecto, 25 km;
- se pueden elegir de 1 a 100 km;
- **Volver a 25 km** restablece el valor por defecto.

Al cambiar el radio se actualizan:

- el mapa;
- el resumen;
- la tabla de estaciones;
- los **archivos que se descarguen después**, que anotan el radio usado.

Mientras se consulta aparece "Actualizando…". Un radio mayor puede tardar más: las estaciones nuevas necesitan descargar sus mediciones.

## 11. Puntos de calor (FIRMS)

Los puntos de calor son detecciones satelitales de anomalías térmicas (incendios activos) de NASA FIRMS.

**Sin corrida activa,** la capa muestra los puntos de calor del **área visible** del mapa en el rango de fechas del panel **Puntos de calor (FIRMS)**. Por defecto son los de ayer y hoy. En el panel se cambian:

- **Desde / Hasta (UTC):** el rango de fechas, de hasta 31 días;
- **Fuentes:** los satélites, como se explica abajo.

**Con una corrida completada activa:**

- La capa pasa sola a las **fechas de la corrida**, con las fuentes que tienen datos en esas fechas. Al cerrar la corrida vuelven los actuales.
- Además, los puntos de calor a menos del radio elegido de la trayectoria, **en las horas de la corrida**, se resaltan con **borde oscuro** (capa "Puntos de calor cercanos a la corrida"). Son los mismos que trae la capa `puntos_calor` de los archivos exportados.
- El resumen en **Estado de la corrida** indica cuántos son y de qué fuentes.

**Fuentes:**

| Fuente | Detalle |
| --- | --- |
| VIIRS S-NPP, NOAA-20, NOAA-21 | Píxel de 375 m. |
| MODIS (Terra y Aqua) | Píxel de 1 km. |
| **NRT** (casi tiempo real) | Para el periodo reciente. |
| **SP** (procesamiento estándar) | Para fechas antiguas. |

Para cada satélite, Air Tracker usa SP donde FIRMS ya lo publicó y NRT después.

**Ventana de cada punto:**

- fecha y hora de detección (UTC);
- fuente y satélite;
- confianza;
- potencia radiativa (MW);
- temperatura de brillo (K);
- día o noche;
- coordenadas;
- en los cercanos, distancia a la trayectoria.

Cada punto corresponde al **paso de un satélite**: un periodo sin puntos de calor no significa que no hubo fuego (nubes, horario de paso, tamaño del incendio).

![Panel de puntos de calor con una corrida abierta](../img/manual/11-puntos-calor.jpg)

*Figura 9. Panel Puntos de calor (FIRMS) con una corrida abierta: fechas de la corrida y fuentes SP para fechas antiguas.*

## 12. Estaciones SISAIRE y sus mediciones

**Capa de estaciones.** Muestra unas 320 estaciones de la capa oficial "Estaciones Calidad del Aire" del IDEAM, la misma del mapa del portal SISAIRE, actualizada una vez al día.

- **Símbolos:** son distintos para estaciones **fijas** e **indicativas** (ver la leyenda).
- **Ventana de cada estación:**
  - código y nombre;
  - tipo y variables;
  - municipio y departamento;
  - sistema de vigilancia;
  - coordenadas;
  - enlace a la **Ficha técnica en SISAIRE**.
- **Panel Estaciones SISAIRE:** indica cuántas hay y la fecha de la última sincronización.
- **Estado de operación:** la capa del IDEAM no informa si la estación está operando.

**Estaciones cercanas a una corrida.** Con una corrida completada activa, las estaciones a menos del radio elegido de alguna trayectoria se resaltan en el mapa con **borde oscuro**.

- **Ventana de cada una:**
  - la distancia;
  - el número de mediciones por contaminante (o "descargando…");
  - el botón **Ver valores en la tabla**.
- **Tabla "Estaciones SISAIRE cercanas"** (en la tabla de atributos): estación, distancia, tipo, número de mediciones horarias por contaminante y fuente.
- **Ver valores:** abre la tabla hora a hora con los contaminantes medidos (PM10, PM2.5, O3, NO2, SO2 y CO) en UTC y en hora de Colombia, con el enlace a la ficha técnica. **Ocultar** la cierra.

![Ventana de una estación cercana a la corrida](../img/manual/10-ventana-estacion.jpg)

*Figura 10. Ventana de una estación dentro del radio: distancia a la trayectoria, mediciones disponibles y botón Ver valores en la tabla.*

![Estaciones cercanas y valores horarios de una estación](../img/manual/09-estaciones-cercanas.jpg)

*Figura 11. Estaciones SISAIRE cercanas en la tabla de atributos y valores horarios de la estación elegida.*

**De dónde salen las mediciones.** Air Tracker trae las mediciones horarias de las horas que cubre la corrida, hacia atrás desde el inicio en una retrotrayectoria y hacia adelante en una trayectoria, sin pasar de la hora actual:

| Periodo | Fuente |
| --- | --- |
| Años cerrados (hoy 2020–2025) | Conjunto "Calidad del Aire en Colombia" del IDEAM en datos.gov.co. |
| Año en curso | Portal SISAIRE. Los datos **pueden ser preliminares**. |

- La primera vez que se abre una corrida, las mediciones se descargan en segundo plano y se muestra "Descargando mediciones de SISAIRE…". Las del año en curso pueden tardar uno o dos minutos.
- Quedan guardadas: la próxima vez salen al instante.
- Si una descarga falla, se muestran las disponibles y se puede reintentar más tarde, volviendo a abrir la corrida.

Los valores se presentan **tal como los publica SISAIRE**, sin promedios ni indicadores calculados. SISAIRE publica en hora de Colombia; Air Tracker los muestra en UTC, para compararlos con HYSPLIT, y también en hora de Colombia.

## 13. Exportar los resultados

**Una corrida.** Con la corrida activa completada, use **Descargar** en la barra de la tabla de atributos:

| Formato | Contenido | Para abrir en |
| --- | --- | --- |
| **Shapefile** (.zip) | Capas `trayectorias` (líneas), `puntos` (nodos), `estaciones`, `puntos_calor`, y la tabla `mediciones` (.dbf y .csv). Incluye `LEAME.txt` con el diccionario de campos. | ArcGIS, QGIS |
| **KMZ** | Trayectorias, nodos, estaciones con sus mediciones y puntos de calor, en carpetas. | Google Earth |
| **GeoJSON** | Lo mismo que el Shapefile en un solo archivo. | QGIS, herramientas web |

Al elegir un formato, el mismo menú prepara el archivo y muestra un **nombre sugerido** que puede editar antes de confirmar. Por ejemplo, la corrida 8, trayectoria desde Villa de Leyva con GDAS1 iniciada el 10 de noviembre de 2026 a las 12:00 UTC sugiere:

`air_tracker_villa_de_leyva_5.63N_73.16W_trayectoria_GDAS1_2026-11-10_12h_n8.zip`

- `villa_de_leyva`: municipio del origen (sin tildes ni ñ). Si el origen no cae en un municipio conocido (por ejemplo, en el mar), el nombre lleva solo las coordenadas;
- `5.63N_73.16W`: coordenadas del origen, con su hemisferio;
- `trayectoria` o `retrotrayectoria`: la dirección; `GDAS1`: el dataset;
- `2026-11-10_12h`: fecha y hora de inicio en UTC; `n8`: número de corrida;
- `_SIMULADA`: aparece solo en corridas simuladas, para no confundirlas con una real.

Escriba el nombre que prefiera y confirme con **Guardar**: el archivo se descarga con el nombre escrito. **Cancelar** cierra el panel sin guardar nada.

**Qué tienen todos los archivos:**

- coordenadas en WGS 84 (EPSG:4326);
- los parámetros de entrada;
- el municipio de cada nodo;
- los **radios elegidos** en ese momento;
- la fuente de cada dato;
- la marca de **pronóstico** o **simulada**, cuando corresponde.

![Menú Descargar de la tabla de atributos](../img/manual/12-descargar.jpg)

*Figura 12. Menú Descargar con los tres formatos; al elegir uno, debajo aparece el nombre sugerido, que se puede editar.*

**Mediciones incompletas.** Si las mediciones todavía se están descargando, el menú lo avisa ("Mediciones SISAIRE en descarga: incompletas"). Espere a que terminen si las necesita completas.

**Varias corridas en un archivo.** En **Histórico y cuota**:

1. Marque las casillas de dos o más corridas completadas (hasta 20).
2. Use los botones **Shapefile**, **KMZ** o **GeoJSON** que aparecen debajo. Estos archivos combinados se descargan directo, con su propio nombre, que no se puede editar.

**Quitar selección** desmarca todas.

## 14. Histórico y cuota

**Cuota de NOAA.** Arriba del panel se muestra cuántas llamadas a NOAA se han usado hoy de las 250 permitidas, y cuándo se reinicia el contador.

- **Qué consume cuota:** cada corrida nueva gasta unas 3 a 8 llamadas (envío, consultas de estado y descarga). Las servidas desde la caché no gastan.
- **Reserva:** se guarda una parte de la cuota (30 llamadas) para terminar las corridas en curso.
- **Si se agota:** aparece "No queda cuota para corridas nuevas hoy". Las corridas ya calculadas siguen disponibles.

La cuota es **por key de NOAA**. En una instalación local es la de cada usuario; en un servidor, la comparten todos sus usuarios.

**Histórico.** Lista las corridas guardadas, de la más reciente a la más antigua.

- **Datos de cada corrida:**
  - número y dirección;
  - dataset e inicio;
  - lugar de origen;
  - alturas y duración;
  - estado;
  - si es pronóstico o simulada.
- **Filtros:**
  - **Inicio desde / Hasta** (fecha de inicio, UTC);
  - **Dirección**;
  - **Municipio de origen**, que también acepta el departamento, por ejemplo "bogota" o "boyaca".

  **Quitar filtros** los limpia.
- **Abrir:** agrega la corrida a las abiertas. Si ya está abierta, el botón queda inactivo.
- **Cargar más:** trae las siguientes 20.

![Panel Histórico y cuota filtrado por municipio](../img/manual/13-historico.jpg)

*Figura 13. Cuota diaria de NOAA e histórico de corridas filtrado por municipio de origen.*

## 15. Recomendaciones para interpretar

- **Horas en UTC.** HYSPLIT y FIRMS usan UTC; SISAIRE publica en hora de Colombia (UTC−5). Air Tracker muestra ambas donde importa, y conviene comparar siempre en la misma.
- **Resolución meteorológica.** Para Colombia solo hay datos globales: GDAS1 y GFS de 1° (unos 111 km) y GFS de 0,25° (unos 28 km). La trayectoria representa el transporte a escala regional, no el detalle de un valle o una ciudad.
- **Duración.** La incertidumbre crece con las horas simuladas. Varias alturas ayudan a ver si el resultado es robusto.
- **Pronóstico frente a archivo.** GDAS1 describe lo que pasó, según el análisis meteorológico; GFS es un pronóstico.
- **Cercanía no es causa.** Un punto de calor o una estación dentro del radio es un **criterio espacial de selección**. No demuestra que el humo haya llegado a la estación ni que la masa de aire haya influido en sus mediciones.
- **Altura de la masa de aire.** Use el perfil vertical: una trayectoria a 1.500 m puede no representar lo que se mide en superficie.
- **Datos preliminares.** Las mediciones del año en curso vienen del portal SISAIRE y pueden cambiar cuando el IDEAM las valide.
- **Corridas simuladas.** Si una corrida dice **simulada**, no viene de HYSPLIT y no tiene valor meteorológico. Solo existen en instalaciones de prueba.

## 16. Preguntas frecuentes

**La corrida terminó en Error.**
Lea el motivo en **Estado de la corrida**. Suele ser una falla temporal de NOAA, cuyo servicio no garantiza disponibilidad, o una key de HYSPLIT inválida. Intente de nuevo más tarde. En la instalación local, revise la key con **Configurar claves de Air Tracker**.

**La corrida lleva mucho tiempo "En cola".**
Depende de la carga del servidor de NOAA. La primera consulta de estado ocurre a los 3 minutos. Puede cerrar el panel y seguir trabajando: la corrida avanza sola.

**No aparecen puntos de calor.**
Revise lo siguiente:
- que la capa esté prendida en el control de capas;
- que haya fuentes marcadas en el panel;
- que el rango de fechas sea correcto;
- en fechas antiguas, que estén marcadas las fuentes **SP**.

Si el encabezado dice **FIRMS sin configurar**, falta la clave de FIRMS.

**La pestaña Municipio dice que los límites del DANE no están cargados.**
Es un problema de la instalación: avise al responsable. En la instalación local se cargan solos en el primer inicio.

**La búsqueda no encuentra el municipio.**
Escriba solo parte del nombre, sin tildes, o agregue el departamento.

**Las mediciones de una estación salen vacías.**
SISAIRE no tiene datos de esa estación en esas horas, o la estación no mide esos contaminantes. Si se están descargando, espere el aviso.

**Cambié el radio, pero el archivo descargado trae otro.**
El archivo usa el radio vigente al momento de descargarlo. Espere a que desaparezca "Actualizando…" antes de descargar.

**¿Puedo elegir el archivo GDAS como en la web de HYSPLIT?**
No: la API de NOAA lo escoge según la fecha y la duración. La tabla de atributos muestra cuál usó.

**¿Las corridas de mis compañeros aparecen en mi histórico?**
Solo si usan la misma instalación, por ejemplo un servidor. En la instalación local, cada computador tiene su propio histórico.

## 17. Glosario

| Término | Significado |
| --- | --- |
| **AGL / sobre el terreno** | Altura medida desde el suelo, no desde el nivel del mar. |
| **Caché** | Resultados guardados que se reutilizan sin volver a llamar a NOAA. |
| **Corrida** | Una solicitud a HYSPLIT, con una o varias alturas. Cada altura produce una trayectoria. |
| **Corrida activa** | La que se muestra en la tabla de atributos y en las capas "cercanas a la corrida". |
| **Cuota** | Límite de 250 llamadas diarias a la READY Web API por key de NOAA. |
| **Dataset** | Conjunto de datos meteorológicos que usa HYSPLIT (GDAS1, GFS, GFS 0,25°). |
| **FIRMS** | Fire Information for Resource Management System, de la NASA. |
| **HYSPLIT** | Modelo de trayectorias de masas de aire de NOAA (Air Resources Laboratory). |
| **Nodo** | Posición de la masa de aire en cada hora de la trayectoria. |
| **NRT / SP** | Casi tiempo real / procesamiento estándar (fuentes de FIRMS). |
| **Radio de búsqueda** | Distancia máxima a la trayectoria para incluir puntos de calor o estaciones. |
| **Retrotrayectoria (backward)** | De dónde venía el aire que llega al origen. |
| **SISAIRE** | Subsistema de Información sobre Calidad del Aire del IDEAM. |
| **Trayectoria (forward)** | Hacia dónde se mueve el aire que sale del origen. |
| **UTC** | Tiempo universal coordinado. Hora de Colombia = UTC − 5 h. |

## Fuentes de datos

- **Trayectorias:** modelo HYSPLIT de NOAA Air Resources Laboratory, mediante la READY Web API.
- **Puntos de calor:** NASA FIRMS, sensores VIIRS y MODIS.
- **Estaciones y mediciones:** SISAIRE – IDEAM, a través de la capa de estaciones del IDEAM, datos.gov.co y el portal SISAIRE.
- **Límites administrativos:** DANE, Marco Geoestadístico Nacional 2021.
- **Mapa base:** © colaboradores de OpenStreetMap.
