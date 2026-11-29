# 6. Especificaciones de diseño

Air Tracker se diseña como una aplicación web desacoplada: una interfaz de usuario independiente que consume una API REST, desplegada en los servidores propios del IDEAM mediante contenedores. De acuerdo con el principio rector de la propuesta, el sistema integra y visualiza información (trayectorias de HYSPLIT, focos de calor de FIRMS y estaciones de SISAIRE) sin emitir diagnósticos, correlaciones ni atribuciones causales automáticas; esa interpretación corresponde al equipo técnico del IDEAM.

Esta sección describe la arquitectura, las entradas y salidas, los requisitos, el stack tecnológico, el diseño del motor de caché, el modelo de datos preliminar, las restricciones, las normas aplicables, los riesgos y los criterios de validación del sistema.

## 6.1. Arquitectura general

La arquitectura se organiza en capas: presentación, servidor web, aplicación, procesamiento asíncrono, datos y servicios externos.

```mermaid
flowchart TD
    U[Usuario técnico IDEAM] --> N[Nginx: proxy inverso y HTTPS]
    N --> F[Frontend: React + Leaflet]
    N --> B[Backend: Django + DRF + GeoDjango]
    B --> C{¿Consulta en caché?}
    C -->|Sí| D[(PostgreSQL + PostGIS)]
    C -->|No| Q[Cola de tareas: Celery + Redis]
    Q --> H[READY Web API: HYSPLIT / NOAA]
    Q --> FI[API FIRMS / NASA]
    Q --> D
    BT[Celery Beat: tareas programadas] --> SC[Sincronización de estaciones SISAIRE]
    SC --> SI[Capa de estaciones del IDEAM: ArcGIS REST]
    SC --> D
    B --> D
    B --> S[Almacenamiento de archivos: .shp .kmz .tif]
```

*Ilustración 1. Arquitectura general de Air Tracker. Elaboración propia.*

### Flujo de una consulta

1. El usuario define los parámetros de entrada en el geovisor (ubicación, fecha y hora, dirección, duración, altura y dataset meteorológico).
2. El backend valida y normaliza los parámetros y calcula la llave de caché de la consulta.
3. Si la combinación ya fue resuelta, el resultado se sirve directamente desde PostGIS sin consumir cuota de la API de NOAA.
4. Si no existe, se encola una tarea en Celery y el frontend muestra el estado de la solicitud (en cola, calculando, completada o con error).
5. La tarea envía la solicitud a la READY Web API, consulta periódicamente su estado y descarga el resultado cuando está listo.
6. El backend procesa la salida (geometrías de la trayectoria), la cruza con los límites administrativos del DANE y la guarda en la base de datos.
7. El backend consulta los focos de calor de FIRMS para el rango de fechas y la región de la trayectoria, y recupera las estaciones SISAIRE almacenadas en la base de datos, que se actualizan de forma programada desde la capa oficial de estaciones del IDEAM (ver 6.13).
8. El frontend renderiza las capas de forma independiente y permite explorarlas, reabrirlas desde el histórico o exportarlas.

## 6.2. Entradas, procesos y salidas

| Entradas | Procesos | Salidas |
| --- | --- | --- |
| Ubicación de origen: clic en el mapa, búsqueda por municipio o departamento, o coordenadas manuales | Validación y normalización de parámetros; cálculo de la llave de caché | Trayectoria (forward o backward) navegable con paneo y zoom libres |
| Fecha y hora de inicio, dirección (forward o backward) y duración | Solicitud asíncrona a la READY Web API y seguimiento del estado de la tarea | Ventanas emergentes por nodo con fecha, hora, altitud y coordenadas de la masa de aire |
| Altura o alturas de inicio (hasta tres por corrida, según la API) | Descarga y lectura de los resultados de HYSPLIT | Listado de departamentos y municipios atravesados por la trayectoria |
| Dataset meteorológico (GFS, GFS 0.25° o GDAS1 según la fecha) | Cruce espacial de la trayectoria con los límites administrativos del DANE | Capa de focos de calor FIRMS en el rango de fechas y la región consultados |
| Selección de capas a visualizar | Consulta a FIRMS por área y rango de fechas | Capa de estaciones SISAIRE |
| Estaciones SISAIRE de la capa pública "Estaciones Calidad del Aire" del IDEAM (servicio ArcGIS REST) | Sincronización programada; validación, normalización y carga de estaciones a la base de datos | Histórico de corridas para reapertura y comparación en el mapa |
| Límites administrativos oficiales del DANE | Conversión y empaquetado de resultados | Archivos .shp, .kmz y .tif con tabla de atributos completa |

*Tabla 1. Entradas, procesos y salidas del sistema. Elaboración propia.*

## 6.3. Requisitos funcionales

| Código | Requisito |
| --- | --- |
| RF1 | Permitir la captura de la ubicación de origen mediante clic en el mapa, búsqueda por municipio o departamento, o ingreso manual de coordenadas geográficas. |
| RF2 | Permitir configurar los parámetros de HYSPLIT: fecha y hora, dirección, duración, altura y dataset meteorológico. |
| RF3 | Ejecutar trayectorias directas (forward) y retrotrayectorias (backward) mediante la READY Web API de NOAA. |
| RF4 | Mostrar las trayectorias en un mapa interactivo y desplegar, al seleccionar un nodo, su fecha, hora, altitud y coordenadas. |
| RF5 | Identificar y listar los departamentos y municipios atravesados por una trayectoria, mediante el cruce con los límites del DANE. |
| RF6 | Mostrar los focos de calor de FIRMS para el rango de fechas y la región de la consulta. |
| RF7 | Mostrar la ubicación de las estaciones SISAIRE obtenidas de la capa oficial de estaciones del IDEAM. |
| RF8 | Permitir activar, desactivar y superponer las capas de forma independiente. |
| RF9 | Almacenar cada consulta resuelta, evitando repetir llamadas a la API, y mantener un histórico que permita reabrir y comparar corridas en el mapa. |
| RF10 | Informar al usuario el estado de cada solicitud asíncrona (en cola, calculando, completada o con error). |
| RF11 | Exportar los resultados en formatos .shp, .kmz y .tif conservando la tabla de atributos (parámetros de entrada, coordenadas, tiempos y altitudes), junto con las estaciones SISAIRE y los focos de calor FIRMS cercanos a la trayectoria en las horas de la corrida. |
| RF12 | Registrar cada llamada a servicios externos y cada sincronización de estaciones SISAIRE (servicio, fecha, estado) para trazabilidad y control del consumo de la cuota diaria. |
| RF13 | Ejecutar de forma programada la sincronización de estaciones SISAIRE, validar y normalizar las estaciones obtenidas y registrar el resultado de cada ejecución, conservando la última carga válida ante una falla. |
| RF14 | Mostrar y exportar, para cada corrida, las mediciones horarias de contaminantes criterio (PM10, PM2.5, O3, NO2, SO2 y CO) de las estaciones SISAIRE cercanas a la trayectoria, en las horas que cubre la corrida, tal como las publica SISAIRE (ver 6.13). |

*Tabla 2. Requisitos funcionales. Elaboración propia.*

Por decisión de alcance acordada con el IDEAM, el sistema no realiza análisis estadístico, correlación automática ni atribución causal entre incendios y estaciones.

## 6.4. Requisitos no funcionales

| Categoría | Requisito |
| --- | --- |
| Eficiencia de cuota | Ninguna consulta repetida debe consumir llamadas de la API de NOAA. El seguimiento del estado de las tareas debe espaciarse progresivamente, ya que cada consulta de estado y cada descarga cuentan dentro del límite diario. |
| Rendimiento | Una consulta ya almacenada debe responder en pocos segundos (meta propuesta: menos de 3 s). El tiempo de una consulta nueva depende de NOAA y se comunica al usuario mediante el estado de la solicitud. |
| Disponibilidad y tolerancia a fallos | Si la API de NOAA no está disponible, el sistema debe seguir operando con la caché y el histórico, y mostrar mensajes de estado claros. |
| Usabilidad | Parámetros de entrada y mapa en la misma pantalla, orientados a usuarios especializados. |
| Interoperabilidad | Los archivos exportados deben abrirse sin conversión adicional en ArcGIS y QGIS, con sistema de referencia WGS 84 (EPSG:4326) y atributos completos. |
| Trazabilidad | Cada resultado debe poder rastrearse hasta sus parámetros de entrada, fuente de datos y fecha de generación. |
| Seguridad | Comunicación por HTTPS; claves de API (NOAA y FIRMS) en variables de entorno y nunca en el repositorio; control de acceso a definir con el IDEAM. |
| Mantenibilidad | Código modular, versionado en Git, con estilo PEP 8, pruebas automatizadas y documentación técnica. |
| Portabilidad | Despliegue reproducible mediante Docker y docker-compose, de modo que el entorno de desarrollo y el de producción sean idénticos. |

*Tabla 3. Requisitos no funcionales. Elaboración propia.*

## 6.5. Stack tecnológico y justificación

| Componente | Tecnología | Función en Air Tracker | Justificación |
| --- | --- | --- | --- |
| Interfaz de usuario | React | Formulario de parámetros, controles de capas y paneles de resultados | Componentes reutilizables y amplio ecosistema para visualización geoespacial |
| Mapa interactivo | Leaflet | Renderizado de trayectorias, focos de calor y estaciones | Código abierto, sin costos de licencia ni dependencia de servicios comerciales |
| Servidor web | Nginx | Entrega del frontend, proxy inverso hacia la API y HTTPS | Ligero y estándar para servir aplicaciones desacopladas |
| Backend | Python + Django + Django REST Framework | API REST, lógica de negocio, orquestación de servicios externos y administración | Framework maduro con autenticación, migraciones y panel de administración incluidos |
| Datos geoespaciales | GeoDjango sobre PostgreSQL + PostGIS | Almacenamiento de corridas, estaciones y límites DANE; consultas espaciales | Consultas espaciales nativas (intersección, distancia) desde el ORM |
| Tareas asíncronas | Celery + Redis | Ciclo de solicitud, seguimiento y descarga de HYSPLIT; consultas a FIRMS; sincronización programada de estaciones SISAIRE | Evita bloquear al usuario y centraliza el control de la cuota |
| Obtención de datos SISAIRE | Consulta a la capa pública "Estaciones Calidad del Aire" del ArcGIS Enterprise del IDEAM (API REST), como tarea programada con Celery Beat | Obtención periódica de las estaciones SISAIRE con coordenadas, municipio, departamento, tipo y variables medidas | Es la fuente oficial que alimenta el mapa del portal SISAIRE; es pública, estable y no requiere scraping ni navegador (ver 6.13) |
| Procesamiento geoespacial | GDAL, GeoPandas y Rasterio | Conversión a .shp, .kmz y .tif; operaciones vectoriales | Herramientas estándar, compatibles con ArcGIS y QGIS |
| Almacenamiento de archivos | Disco local o MinIO | Archivos exportados disponibles para descarga | A definir con el equipo de infraestructura del IDEAM |
| Servidor de aplicación | Gunicorn | Ejecución de Django en producción detrás de Nginx | Despliegue estándar de aplicaciones Django |
| Empaquetado y control de versiones | Docker, docker-compose y Git | Despliegue reproducible y trabajo colaborativo | Facilita la transferencia del sistema al IDEAM |

*Tabla 4. Stack tecnológico propuesto. Elaboración propia.*

### Decisión de usar Django en el backend

Se selecciona Django porque su extensión GeoDjango integra de forma nativa las operaciones espaciales sobre PostGIS que requiere el sistema (cruce de trayectorias con límites del DANE y consulta de estaciones y focos cercanos). Además, su panel de administración permite revisar manualmente las estaciones SISAIRE sincronizadas sin desarrollo adicional, y su sistema de autenticación y migraciones reduce el esfuerzo de mantenimiento. La naturaleza asíncrona de la integración con NOAA no depende del framework web, ya que se delega a Celery.

## 6.6. Diseño del motor de caché

La caché es el componente que permite operar dentro de la restricción de 250 peticiones diarias de la API de NOAA, por lo que se trata como un requisito central del diseño y no como una optimización.

- **Llave de caché:** cada consulta se identifica mediante un valor único calculado a partir de sus parámetros normalizados (ubicación, fecha y hora, dirección, duración, altura, dataset meteorológico y tipo de corrida). Si dos solicitudes comparten la misma llave, se reutiliza el resultado almacenado.
- **Deduplicación en curso:** si una consulta idéntica ya se encuentra en proceso, las solicitudes adicionales se asocian a la misma tarea en lugar de generar una nueva llamada.
- **Política de expiración:** las retrotrayectorias calculadas con datos meteorológicos archivados y fechas pasadas no cambian, por lo que se conservan de forma indefinida. Las corridas basadas en datos de pronóstico pueden quedar desactualizadas, por lo que tendrán un tiempo de vigencia configurable.
- **Control de cuota:** el sistema registra cada llamada a NOAA y muestra el consumo diario, con la posibilidad de limitar el número de corridas nuevas por usuario.
- **Histórico:** todas las corridas almacenadas quedan disponibles para su reapertura y comparación en el mapa.

## 6.7. Modelo de datos preliminar

| Entidad | Descripción | Atributos principales | Geometría |
| --- | --- | --- | --- |
| Corrida | Solicitud única a HYSPLIT; base de la caché | llave, latitud, longitud, fecha y hora de inicio, dirección, duración, alturas, dataset, tipo, estado, identificador de NOAA, fechas de creación y vigencia | No aplica |
| Trayectoria | Línea resultante por cada altura solicitada | corrida, altura | Línea |
| PuntoTrayectoria | Nodo de la trayectoria en un instante | trayectoria, fecha y hora, altitud | Punto |
| DivisionAdministrativa | Departamentos y municipios oficiales del DANE | código DANE, nombre, nivel | Polígono |
| EstacionSISAIRE | Estaciones de la capa oficial de estaciones del IDEAM | código, nombre, municipio (y código DANE), departamento, tipo (fija o indicativa), variables que mide, sistema de vigilancia, enlace a la ficha técnica | Punto |
| MedicionSISAIRE | Medición horaria de un contaminante en una estación | estación, contaminante, inicio y fin (UTC), valor, unidad, fuente (datos.gov.co o portal SISAIRE) | No aplica |
| CoberturaMediciones | Día ya consultado por estación, para no repetir consultas | estación, día, fuente, fecha de consulta | No aplica |
| FocoCalor | Detecciones de FIRMS consultadas | fecha y hora, instrumento, nivel de confianza | Punto |
| Exportacion | Archivos generados para descarga | corrida, formato, ruta, fecha | No aplica |
| RegistroAPI | Auditoría de llamadas a servicios externos | servicio, estado de la respuesta, fecha, corrida asociada | No aplica |

*Tabla 5. Entidades principales del modelo de datos (versión preliminar). Elaboración propia.*

## 6.8. Restricciones técnicas y de datos

- **Cuota de la API de NOAA:** 250 llamadas diarias por usuario; las consultas de estado y las descargas también se cuentan.
- **Disponibilidad del servicio de NOAA:** el servidor de la READY Web API no opera en ambiente operacional y no garantiza disponibilidad ni tiempos de respuesta.
- **Resolución meteorológica:** para Colombia, los datasets disponibles en la API son globales (GFS, GFS 0.25° y GDAS1); los de mayor resolución cubren únicamente Estados Unidos. Esto limita la precisión local de las trayectorias.
- **Alcance temporal de los modelos:** las trayectorias admiten hasta 120 horas de duración y las corridas de dispersión hasta 24 horas.
- **Formato ráster:** la API no entrega .tif de forma directa; este formato solo puede obtenerse a partir de corridas de dispersión, procesando su salida de concentración.
- **Datos de SISAIRE:** el portal SISAIRE no ofrece una API de datos, pero las estaciones se publican en una capa pública del ArcGIS Enterprise del IDEAM, que es la fuente usada (ver 6.13). El sistema depende de la disponibilidad de ese servicio y de que conserve su estructura de campos. La capa no informa el estado de operación ni mediciones. Las mediciones de los años cerrados se publican en datos.gov.co (actualización anual); las del año en curso solo están en el formulario del portal SISAIRE, sin API (confirmado por el IDEAM), por lo que se obtienen automatizando ese formulario.
- **Infraestructura del IDEAM:** el servidor requiere salida a internet hacia los servicios de NOAA, NASA, el servicio geográfico del IDEAM, datos.gov.co y el portal web del SISAIRE.
- **Alcance semestral:** el desarrollo se limita a los módulos de la Fase 1 acordada.

## 6.9. Normas y regulaciones aplicables

| Norma o política | Implicación para el proyecto |
| --- | --- |
| Ley 1712 de 2014 (Transparencia y acceso a la información pública) | Los archivos exportados deben conservar la trazabilidad de las fuentes de datos y su atribución. |
| Ley 1581 de 2012 (Protección de datos personales) | Si se implementan cuentas de usuario, deben minimizarse y protegerse los datos personales almacenados. |
| Ley 1523 de 2012 y CONPES 3943 | Marco de gestión del riesgo y de calidad del aire al que responde el proyecto, identificado en el análisis PESTAL del Edificio 1. |
| Políticas de Gobierno Digital e interoperabilidad | Orientan el uso de formatos y estándares abiertos (GeoJSON, Shapefile, KMZ y GeoTIFF). |
| Términos de uso de la READY Web API (NOAA/ARL) | El acceso se realiza con credenciales institucionales del IDEAM; debe revisarse si la publicación o redistribución de resultados requiere autorización. |
| Condiciones de uso de datos FIRMS (NASA) | Los datos se consumen con la clave de acceso (MAP\_KEY) y deben citarse sus fuentes. |
| Condiciones de uso de los servicios geográficos del IDEAM | La capa de estaciones se consulta de forma responsable (una vez al día por defecto) y con conocimiento del IDEAM, citando la fuente (SISAIRE – IDEAM). La descarga de mediciones del año en curso desde el portal SISAIRE se hace con conocimiento del IDEAM, solo bajo demanda (por corrida), con pausas entre peticiones y una sola descarga a la vez. Las mediciones de datos.gov.co se usan bajo su licencia (CC BY-SA 4.0) citando al IDEAM como fuente. |
| Cláusulas del Project Charter | La cláusula de propiedad intelectual establece que el software tendrá carácter académico y de acceso abierto; las de dependencia de NOAA y limitación de responsabilidad establecen el carácter informativo de la herramienta. |
| ISO/IEC 25010:2011 | Referencia de calidad (fiabilidad, usabilidad, mantenibilidad) para las pruebas del sistema. |

*Tabla 6. Normas, políticas y su implicación en el diseño. Elaboración propia.*

## 6.10. Fuentes de incertidumbre y riesgos

| Riesgo | Probabilidad | Impacto | Mitigación |
| --- | --- | --- | --- |
| Indisponibilidad o cambios en la API de NOAA | Media | Alta | Caché e histórico siempre disponibles; reintentos espaciados; mensajes de estado claros; documentación de la versión de la API utilizada |
| Agotamiento de la cuota diaria | Media | Alta | Caché, deduplicación de solicitudes, seguimiento de estado con intervalos crecientes y límite de corridas nuevas por usuario |
| Cambios en la capa de estaciones del IDEAM (URL, campos o permisos) o indisponibilidad del servicio | Baja | Media | Proveedor aislado tras la interfaz `SisaireProvider`; URL configurable; validación del lote completo; conservación de la última carga válida; pruebas con una respuesta real guardada |
| Cambios en el formulario del portal SISAIRE que impidan descargar las mediciones del año en curso | Media | Media | Módulo aislado con los pasos del formulario en un solo archivo; detección explícita de respuestas inesperadas (no se confunden con "sin datos"); mensaje de error visible; se conservan las mediciones ya descargadas; pruebas con respuestas reales guardadas |
| Diferencia de zona horaria entre SISAIRE (hora local) y HYSPLIT (UTC) | Baja | Alta | Conversión explícita a UTC; ambas horas en la exportación; confirmar con el IDEAM que SISAIRE publica en hora local |
| Demora en la obtención de credenciales de NOAA | — | — | Resuelto: NOAA aprobó la key del proyecto el 10 de noviembre de 2026 (ver 6.13) |
| NOAA no otorga keys de la READY Web API para el uso operativo del IDEAM | Alta | Alta | Adaptador del cliente de HYSPLIT aislado tras `HysplitClient`; evaluar con el IDEAM correr HYSPLIT en su servidor (nuevo adaptador) o solicitar su propia key (ver 6.13) |
| Resolución espacial limitada de los datos meteorológicos | Alta | Media | Mostrar el dataset utilizado en cada corrida y documentar la limitación |
| Complejidad de la exportación a .tif | Media | Media | Priorizar .shp y .kmz; implementar .tif al final y solo para corridas de dispersión |
| Restricciones de red o infraestructura en el IDEAM | Media | Alta | Reunión temprana con el área de TI; entorno Docker idéntico al de desarrollo; lista de dominios a habilitar |
| Alcance excesivo para un semestre | Alta | Media | Priorizar los módulos 1 a 3; mantener las funciones adicionales en un backlog de fase posterior |
| Interpretación de los resultados como diagnósticos oficiales | Baja | Alta | Advertencia visible sobre el carácter informativo de la herramienta; no incluir análisis ni puntuaciones automáticas |

*Tabla 7. Matriz de riesgos (probabilidad e impacto estimados por el equipo, sujetos a validación). Elaboración propia.*

## 6.11. Criterios de validación y aceptación

El sistema se considerará aceptado cuando cumpla simultáneamente los siguientes criterios (los umbrales numéricos son propuestas a validar con el IDEAM):

1. **Coherencia de trayectorias:** para un conjunto de casos de prueba, las trayectorias generadas por Air Tracker coinciden con las obtenidas en la interfaz web de HYSPLIT con los mismos parámetros.
2. **Cruce administrativo:** los departamentos y municipios listados para cada trayectoria de prueba coinciden con la verificación realizada en un software SIG.
3. **Eficiencia de caché:** repetir una consulta ya resuelta no genera llamadas a la API de NOAA, lo cual se verifica en el registro de llamadas.
4. **Capas de datos:** los focos de calor FIRMS y las estaciones SISAIRE mostrados coinciden con sus fuentes para el mismo rango de fechas y región.
5. **Exportación:** el 100 % de los archivos .shp, .kmz y .tif generados se abre sin errores en ArcGIS y QGIS, con sistema de referencia correcto y atributos completos.
6. **Tolerancia a fallos:** ante la indisponibilidad simulada de NOAA o una falla en la sincronización de estaciones SISAIRE, el sistema informa el estado y continúa sirviendo consultas y estaciones almacenadas.
7. **Usabilidad:** personal de la Subdirección de Estudios Ambientales del IDEAM completa una consulta, la visualización de capas y una exportación sin asistencia.
8. **Despliegue:** el sistema se levanta completo en el servidor de pruebas del IDEAM mediante docker-compose.

## 6.12. Despliegue en servidores del IDEAM

Todos los componentes (frontend, backend, base de datos, Redis y trabajadores de Celery) se ejecutan en el servidor o máquina virtual que asigne el IDEAM, empaquetados en contenedores y orquestados con docker-compose. Nginx recibe el tráfico en los puertos estándar y lo distribuye hacia el frontend y la API.

Requisitos a coordinar con el equipo de infraestructura del IDEAM:

- Docker y Docker Compose instalados en el servidor.
- Definición del acceso: intranet o internet público.
- Dominio o subdominio interno y certificado SSL.
- Salida a internet habilitada hacia los servicios de NOAA, NASA y el servicio geográfico del IDEAM (`gis.ideam.gov.co`).
- Espacio en disco para la base de datos, el histórico de corridas y los archivos exportados.

El procedimiento está en `docs/despliegue-servidor.md`. Mientras el servidor no esté disponible, el IDEAM puede usar la instalación local provisional descrita en 6.13.

## 6.13. Registro de cambios al diseño

### Cambio de la fuente de estaciones SISAIRE (noviembre de 2026)

**Diseño original.** Las estaciones SISAIRE se obtendrían con una herramienta de scraping ya desarrollada por terceros, ejecutada como tarea programada sobre el portal web del SISAIRE (secciones 6.1, 6.5 y RF7, RF13).

**Qué se encontró al revisar la herramienta.** Al recibir el repositorio (proyecto "Air Quality Alerts Bogotá") y analizarlo, se identificaron faltantes que impedían usarlo para el requisito RF7:

- **No obtiene el catálogo de estaciones.** El scraper descarga mediciones horarias (estación, fecha y valor de un contaminante) de una lista de estaciones que hay que conocer de antemano. Su salida no trae coordenadas, municipio ni estado, que es lo que Air Tracker necesita para ubicar las estaciones en el mapa.
- **Cobertura parcial.** Las coordenadas que usa provienen de un archivo estático de 45 estaciones de la red de la CAR (Cundinamarca), generado manualmente; una de ellas tiene un error de ubicación de unos 80 km.
- **Sin licencia.** El repositorio no incluye licencia, lo que impide incorporar su código a un proyecto de código abierto sin autorización del autor.
- **Alcance incompatible.** Incluye un motor de alertas (niveles de prevención, alerta y emergencia) que contradice la decisión del IDEAM de no emitir diagnósticos automáticos.
- **Costo técnico alto.** Automatiza un navegador completo (Playwright y Chromium, de 1 a 2 GB adicionales) con selectores del formulario fijados en el código, frágiles ante cambios del portal.

**Fuente directa encontrada.** Al revisar el portal se identificó que su mapa de estaciones se alimenta de la capa "Estaciones Calidad del Aire" del ArcGIS Enterprise del IDEAM (`https://gis.ideam.gov.co/gis/rest/services/aplicaciones/Capas_Ideam_Consulta/FeatureServer/0`). La consulta de verificación del 8 de noviembre de 2026 mostró que:

- es **pública** (no requiere credenciales) y se consulta con la API REST estándar de ArcGIS;
- trae **320 estaciones** de 21 departamentos, sin códigos repetidos ni coordenadas fuera de Colombia;
- incluye código de estación (el mismo del portal SISAIRE), nombre, municipio y departamento con códigos DANE, tipo (fija o indicativa), variables medidas, sistema de vigilancia y enlace a la ficha técnica;
- es la misma información que el IDEAM publica en el mapa oficial del SISAIRE.

**Decisión.** Se reemplaza la herramienta de scraping por la consulta directa a esa capa (proveedor `ArcgisSisaireProvider`, `SISAIRE_MODE=arcgis`). Se conserva el resto del diseño: sincronización programada con Celery Beat, validación del lote completo, conservación de la última carga válida y registro de cada ejecución. El detalle de implementación está en `docs/decisiones-tecnicas.md`, sección 9.

**Ventajas.** Cobertura nacional en lugar de una sola red; fuente oficial y estable en lugar de la estructura HTML del portal; sin dependencias nuevas ni navegador; sin problemas de licencia; sin componentes de diagnóstico.

**Limitaciones y pendientes.**

- La capa no informa el estado de operación de cada estación ni la fecha de su última actualización.
- El formulario de consultas del portal lista 835 estaciones; 515 de ellas no están en la capa (presumiblemente históricas o inactivas). Debe confirmarse con el IDEAM.
- Las **mediciones** no están en la capa; se incorporaron después (ver el siguiente cambio).

### Incorporación de las mediciones SISAIRE (noviembre de 2026)

**Necesidad.** Para interpretar una corrida, el usuario experto necesita las mediciones de las estaciones cercanas durante las horas que cubre la trayectoria, no las del momento de la consulta: una retrotrayectoria de hace semanas se compara con lo que se midió entonces. Además, los archivos exportados deben llevar esas mediciones junto con la trayectoria (RF14).

**Fuentes, verificadas el 9 de noviembre de 2026.**

| Periodo | Fuente | Acceso |
| --- | --- | --- |
| Años cerrados (hoy 2020–2025) | Conjunto "Calidad del Aire en Colombia" (`g4t8-zkc3`), publicado por la Subdirección de Estudios Ambientales del IDEAM en datos.gov.co; actualización anual | API REST (Socrata), pública |
| Año en curso | Formulario de consultas del portal SISAIRE | Sin API: el IDEAM confirmó que no hay otra vía; se automatiza el formulario con peticiones HTTP, sin navegador |

Las dos fuentes son la misma base: para la estación CAJICA - UMNG, PM2.5, 1 y 2 de diciembre de 2025, las 48 horas coinciden exactamente. El límite entre ambas se detecta solo (último día publicado en datos.gov.co), así que cuando el IDEAM publique un año nuevo, esos días pasan a la API sin cambios en el código.

**Por qué no la herramienta de scraping recibida.** Además de los faltantes ya descritos (sin licencia, motor de alertas fuera de alcance), dependía de Playwright y Chromium. La prueba realizada mostró que el formulario se puede reproducir con peticiones HTTP (5 por consulta), sin navegador ni dependencias nuevas.

**Decisiones acordadas con el equipo.**

- **Estaciones:** las vigentes a menos de 25 km (configurable) de alguna trayectoria de la corrida. Es un criterio espacial de selección, no una atribución causal.
- **Periodo:** las horas que cubre la corrida (hacia atrás desde el inicio en una retrotrayectoria, hacia adelante en una directa), sin pasar de la hora actual.
- **Variables:** contaminantes criterio (PM10, PM2.5, O3, NO2, SO2 y CO), según lo que mida cada estación.
- **Exportación:** capa de estaciones (puntos) y tabla de mediciones (una fila por hora, estación y contaminante) unidas por el código de estación. Los valores se entregan tal como los publica SISAIRE, sin promedios ni indicadores calculados.

**Pendiente con el IDEAM.** Confirmar que SISAIRE publica las horas en hora local de Colombia (UTC−5). El sistema lo asume, convierte a UTC para compararlas con HYSPLIT y conserva la hora local en la exportación.

El detalle de implementación está en `docs/decisiones-tecnicas.md`, sección 16.

### Acceso a la READY Web API de NOAA (noviembre de 2026)

**Qué pasó.** El 10 de noviembre de 2026, NOAA (ARL) aprobó el acceso del proyecto a la READY Web API. Entregó una key a nombre del proyecto académico (UNAL) y una guía de autenticación que pide no redistribuir. Air Tracker ya funciona con la API real: el cliente `RealHysplitClient` envía la key y el resto del sistema no cambió, como se previó con el patrón de adaptadores (6.5).

**Advertencia de NOAA.** Al aprobarla, NOAA indicó que tal vez no pueda dar keys a los usuarios operativos del IDEAM. Recomendó que, para producción, el IDEAM corra HYSPLIT por otra vía.

**Consecuencias para el diseño.**

- La key del proyecto se usa para el desarrollo y la validación (criterios 1 y 3 de 6.11). No es la key de producción.
- El despliegue en el IDEAM (6.12) necesita una decisión adicional:
  - solicitar una key propia, que puede no ser aprobada, o
  - instalar HYSPLIT en el servidor del IDEAM con los archivos meteorológicos de NOAA, como un nuevo adaptador del cliente.
- El detalle está en `docs/decisiones-tecnicas.md`, sección 19.
- El seguimiento del estado se ajustó al calendario que recomienda NOAA (3, 2 y luego 1 minuto entre consultas), que consume menos cuota.

### Ajustes pedidos por el IDEAM (noviembre de 2026)

En la revisión de noviembre de 2026 el IDEAM pidió:

- **Terminología:** llamar "Trayectoria (forward)" a la opción que antes decía "Hacia adelante", y "puntos de calor" a los focos de calor de FIRMS, en la interfaz y en los archivos exportados.
- **Perfil vertical** al inicio de la tabla de atributos.
- **Radio ajustable:** cambiar en la interfaz, por separado, la distancia a la trayectoria de las estaciones SISAIRE y de los puntos de calor (25 km por defecto, hasta 100 km configurables). El criterio sigue siendo espacial, no causal (RF11 y RF14), y las exportaciones anotan el radio usado.
- **Archivo meteorológico:** el IDEAM pidió elegir el archivo GDAS, como en la web de HYSPLIT. La READY Web API no lo permite, porque NOAA escoge el archivo según la fecha y la duración. En su lugar, Air Tracker muestra el archivo que usó HYSPLIT (por ejemplo `gdas1.feb25.w3`), leído de su propia salida.
- **Otros archivos históricos:** la API solo ofrece GDAS1 (1°) como archivo histórico; GDAS 0,5° y GFS 0,25° de archivo, que sí están en la web de HYSPLIT, no están disponibles por esta vía.

El detalle está en `docs/decisiones-tecnicas.md`, sección 22.

### Instalación local provisional en Windows (noviembre de 2026)

**Qué pasó.** El IDEAM informó que por ahora no puede alojar Air Tracker ni en sus servidores ni en una máquina virtual. El equipo propuso que, mientras tanto, el personal técnico lo instale en sus propios computadores, y al IDEAM le pareció bien.

**Decisión.**

- **Instalador de Windows** que monta la misma aplicación sobre Docker, con imágenes ya compiladas que publica el repositorio de GitHub. Pide las claves de HYSPLIT (NOAA) y FIRMS (NASA) de cada usuario en una ventana y carga solo los límites del DANE.
- **Mismo despliegue que el servidor.** Las imágenes y la definición de servicios son las del servidor (6.12), así que el despliegue definitivo no cambia; su guía queda en `docs/despliegue-servidor.md`.

**Condiciones acordadas.**

- **Docker es requisito previo.** El instalador no lo descarga: la instalación de Docker y su licencia corren por cuenta de cada entidad.
- **Las claves son de cada usuario o entidad.** El instalador no incluye la key del proyecto.
- **Cada computador funciona por separado,** con su propio histórico y caché, hasta que la aplicación esté en el servidor.
- **Requisitos del equipo** (permisos para instalar Docker, memoria, salida a internet): los resuelve el IDEAM.

El detalle está en `docs/decisiones-tecnicas.md`, sección 24, y la guía de uso en `docs/instalacion-local.md`.
