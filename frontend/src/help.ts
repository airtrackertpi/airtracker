/**
 * Textos de los íconos "?" de la interfaz. Se mantienen juntos para revisarlos
 * fácilmente. Fuentes: guía de la READY Web API (docs/), documentación de
 * FIRMS y docs/decisiones-tecnicas.md.
 */
export const HELP = {
  origin:
    'Punto donde empieza el cálculo: la masa de aire llega a él (backward) o sale de él ' +
    '(forward). Coordenadas en WGS 84, en grados decimales o en grados, minutos y segundos.',
  municipality:
    'Busca en los límites oficiales del DANE (Marco Geoestadístico Nacional 2021). Al elegir ' +
    'un municipio, el origen se ubica en su centroide; si el centroide cae fuera del ' +
    'municipio, en un punto interior. En municipios extensos puede quedar lejos del casco ' +
    'urbano.',
  cache:
    'Dos solicitudes con el mismo origen redondeado, fecha y hora, dirección, duración, ' +
    'alturas y dataset comparten el resultado guardado, sin consumir cuota de NOAA.',
  startTime:
    'Momento en que la masa de aire está en el origen. HYSPLIT trabaja en UTC; Colombia es ' +
    'UTC−5 (07:00 hora local = 12:00 UTC). La API solo acepta horas enteras.',
  direction:
    'Backward (retrotrayectoria): de dónde venía el aire que llega al origen. Trayectoria (forward): hacia ' +
    'dónde se mueve el aire que sale del origen.',
  excelUpload:
    'La plantilla de "Descargar formato" trae los encabezados correctos, menú de opciones en direccion y ' +
    'dataset, y una segunda hoja que explica cada columna; llénela y cárguela tal cual. "Cargar desde ' +
    'Excel" lee un archivo .xlsx con una corrida por fila: latitud, longitud, fecha (AAAA-MM-DD), ' +
    'hora (0-23), direccion (forward/backward), duracion (h), altura_1 (obligatoria), altura_2 y altura_3 ' +
    '(opcionales) y dataset. Se validan todas las filas antes de crear la primera corrida; si alguna es ' +
    'inválida no se crea ninguna y se indica qué filas fallan y por qué. Las corridas válidas quedan ' +
    'abiertas en la lista de estado y consumen cuota como si se hubieran pedido una a una.',
  duration:
    'Horas simuladas hacia atrás o hacia adelante, entre 1 y 120 (límite de la READY Web API). ' +
    'La incertidumbre de la trayectoria aumenta con la duración.',
  dataset:
    'Datos meteorológicos que alimentan el modelo. GDAS1: archivo histórico global de 1° ' +
    '(unos 111 km) desde diciembre de 2004, para fechas pasadas. GFS: pronóstico global de 1°. ' +
    'GFS 0,25°: pronóstico global de unos 28 km. Los datasets de mayor resolución solo cubren ' +
    'EE. UU. Con GFS el resultado es un pronóstico, no una observación, y así se marca en el ' +
    'mapa, la tabla de atributos y los archivos exportados.',
  heights:
    'Altura sobre el nivel del terreno (AGL) donde empieza cada trayectoria; hasta 3 por ' +
    'corrida. Cerca de la superficie (10–100 m) representa el aire a nivel del suelo; ' +
    'entre 500 y 1.500 m suele quedar dentro de la capa de mezcla durante el día.',
  runStatus:
    'En cola: esperando turno en NOAA. Calculando: HYSPLIT está corriendo. Completada: ' +
    'resultados guardados y disponibles en caché. Error: NOAA o la lectura de resultados ' +
    'falló; puede volver a solicitarla. Puede haber varias corridas abiertas a la vez: ' +
    'cada una con su color; la activa gobierna la tabla de atributos y las capas por ' +
    'corrida, y "Seleccionar" la activa (con trayectoria cargada, además centra el mapa en ella).',
  quota:
    'NOAA permite 250 llamadas por día, contadas en hora del Este de EE. UU.; cada envío, ' +
    'consulta de estado y descarga cuenta. Se reserva una parte para terminar las corridas en ' +
    'curso. Las consultas servidas desde la caché no consumen cuota.',
  hotspotDates:
    'Rango de fechas en UTC, como las registra FIRMS. Se muestran los puntos de calor del área ' +
    'visible del mapa. Las exportaciones de cada corrida traen aparte los cercanos a la ' +
    'trayectoria en las horas de la corrida, con la fuente adecuada para esas fechas.',
  runHotspots:
    'Puntos de calor de FIRMS a menos del radio elegido (25 km por defecto) de alguna ' +
    'trayectoria, en las horas que cubre la corrida: los mismos que trae la capa puntos_calor ' +
    'de los archivos exportados. Para cada satélite se usa el procesamiento estándar (SP) donde FIRMS ' +
    'ya lo publicó y el casi tiempo real (NRT) después. La cercanía es un criterio espacial de ' +
    'selección; no implica que el fuego haya influido en la masa de aire. Cada punto es el paso ' +
    'de un satélite: un periodo sin puntos de calor no significa que no hubo fuego.',
  radius:
    'Distancia máxima a cualquier trayectoria de la corrida para incluir puntos de calor y ' +
    'estaciones SISAIRE. Al cambiarla se actualizan el mapa, el resumen, la tabla de estaciones ' +
    'y los archivos exportados, que anotan el radio usado. Un radio mayor puede tardar más: las ' +
    'estaciones nuevas necesitan descargar sus mediciones. La cercanía es un criterio espacial ' +
    'de selección; no implica relación causal.',
  download:
    'El nombre sugerido identifica la corrida (origen, dirección, fecha y número) y termina en ' +
    'SIMULADA si la corrida lo es, para no confundirla con una real. Puede editarlo: el archivo se ' +
    'descarga con el nombre que escriba.',
  hotspotSources:
    'VIIRS (satélites S-NPP, NOAA-20 y NOAA-21; píxel de 375 m) y MODIS (Terra y Aqua; 1 km). ' +
    'NRT: casi tiempo real, para el periodo reciente. SP: procesamiento estándar, para fechas ' +
    'antiguas.',
  stations:
    'Estaciones de calidad del aire del SISAIRE, tomadas de la capa oficial "Estaciones Calidad ' +
    'del Aire" del IDEAM (la misma del mapa del portal SISAIRE) y actualizadas una vez al día. ' +
    'El tipo (fija o indicativa) es el que reporta el IDEAM. La capa no informa si la estación ' +
    'está operando; la ficha técnica de cada estación se abre desde su ventana emergente.',
  meteorologyFile:
    'Archivo meteorológico con que HYSPLIT calculó la trayectoria, tomado de su propia salida. ' +
    'La READY Web API no deja elegirlo: NOAA lo escoge según la fecha y la duración. En GDAS1 ' +
    'es el archivo semanal que muestra la web de HYSPLIT (w1 desde el día 1, w2 desde el 8, w3 ' +
    'desde el 15, w4 desde el 22 y w5 desde el 29). Si la corrida cruza semanas, aparecen varios ' +
    'con el número de nodos calculados con cada uno. "o current7days": la semana pudo no estar ' +
    'publicada aún y NOAA usó current7days, que tiene los mismos datos.',
  outputAttributes:
    'Valores geométricos de cada trayectoria: distancia medida sobre el elipsoide, altitud ' +
    'sobre el terreno y divisiones del DANE que cruza la línea, en orden desde el origen. ' +
    'Describen el recorrido; no implican relación causal entre capas.',
  nearbyStations:
    'Estaciones SISAIRE a menos del radio elegido de alguna trayectoria (en el mapa, con borde ' +
    'oscuro), con sus ' +
    'mediciones horarias (PM10, PM2.5, O3, NO2, SO2 y CO) en las horas que cubre la corrida. ' +
    'Años cerrados: conjunto "Calidad del Aire en Colombia" del IDEAM en datos.gov.co. Año en ' +
    'curso: portal SISAIRE (datos que pueden ser preliminares). SISAIRE publica en hora de ' +
    'Colombia; aquí se muestran en UTC y en hora de Colombia. Se presentan sin procesar y no ' +
    'implican relación causal con la trayectoria.',
  profile:
    'Altitud de cada trayectoria (metros sobre el terreno) según la hora. Al elegir un nodo ' +
    'aquí, en el mapa o en la tabla de puntos, se resalta en los tres. Sirve para ver si la masa ' +
    'de aire va cerca de la superficie, donde la miden las estaciones, o en altura. El gráfico ' +
    'muestra los valores de HYSPLIT; no juzga si una estación registrará cambios.',
  filters:
    'Muestran solo una parte de la corrida en el mapa, el perfil vertical y la tabla de ' +
    'puntos: las trayectorias elegidas, los nodos que están en un departamento (según los ' +
    'límites del DANE) o los de un rango de horas desde el inicio. Las exportaciones incluyen ' +
    'siempre la corrida completa.',
  arrows:
    'Las flechas indican el sentido en que avanza el aire con el tiempo. En una ' +
    'retrotrayectoria apuntan hacia el origen; en una trayectoria (forward), se alejan de él.',
  points:
    'Nodos de la trayectoria cada hora. La hora relativa es negativa en una retrotrayectoria. ' +
    'Altitud en metros sobre el terreno; la presión la calcula HYSPLIT en cada nodo.',
} as const
