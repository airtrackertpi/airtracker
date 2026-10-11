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
    BT[Celery Beat: tareas programadas] --> SC[Herramienta de scraping SISAIRE]
    SC --> SI[Portal web SISAIRE / IDEAM]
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
7. El backend consulta los focos de calor de FIRMS para el rango de fechas y la región de la trayectoria, y recupera las estaciones SISAIRE almacenadas en la base de datos, que son actualizadas de forma programada por la herramienta de scraping.
8. El frontend renderiza las capas de forma independiente y permite explorarlas, reabrirlas desde el histórico o exportarlas.

## 6.2. Entradas, procesos y salidas

| Entradas | Procesos | Salidas |
| --- | --- | --- |
| Ubicación de origen: clic en el mapa, búsqueda por municipio o departamento, o coordenadas manuales | Validación y normalización de parámetros; cálculo de la llave de caché | Trayectoria (forward o backward) navegable con paneo y zoom libres |
| Fecha y hora de inicio, dirección (forward o backward) y duración | Solicitud asíncrona a la READY Web API y seguimiento del estado de la tarea | Ventanas emergentes por nodo con fecha, hora, altitud y coordenadas de la masa de aire |
| Altura o alturas de inicio (hasta tres por corrida, según la API) | Descarga y lectura de los resultados de HYSPLIT | Listado de departamentos y municipios atravesados por la trayectoria |
| Dataset meteorológico (GFS, GFS 0.25° o GDAS1 según la fecha) | Cruce espacial de la trayectoria con los límites administrativos del DANE | Capa de focos de calor FIRMS en el rango de fechas y la región consultados |
| Selección de capas a visualizar | Consulta a FIRMS por área y rango de fechas | Capa de estaciones SISAIRE |
| Datos de estaciones SISAIRE obtenidos del portal web del SISAIRE mediante la herramienta de scraping | Ejecución programada del scraping; validación, normalización y carga de estaciones a la base de datos | Histórico de corridas para reapertura y comparación en el mapa |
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
| RF7 | Mostrar la ubicación de las estaciones SISAIRE obtenidas mediante la herramienta de scraping. |
| RF8 | Permitir activar, desactivar y superponer las capas de forma independiente. |
| RF9 | Almacenar cada consulta resuelta, evitando repetir llamadas a la API, y mantener un histórico que permita reabrir y comparar corridas en el mapa. |
| RF10 | Informar al usuario el estado de cada solicitud asíncrona (en cola, calculando, completada o con error). |
| RF11 | Exportar los resultados en formatos .shp, .kmz y .tif conservando la tabla de atributos (parámetros de entrada, coordenadas, tiempos y altitudes). |
| RF12 | Registrar cada llamada a servicios externos y cada ejecución del scraping de SISAIRE (servicio, fecha, estado) para trazabilidad y control del consumo de la cuota diaria. |
| RF13 | Ejecutar de forma programada la herramienta de scraping de SISAIRE, validar y normalizar las estaciones obtenidas y registrar el resultado de cada ejecución, conservando la última carga válida ante una falla. |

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
| Tareas asíncronas | Celery + Redis | Ciclo de solicitud, seguimiento y descarga de HYSPLIT; consultas a FIRMS; ejecución programada del scraping de SISAIRE | Evita bloquear al usuario y centraliza el control de la cuota |
| Obtención de datos SISAIRE | Herramienta de scraping existente (repositorio), integrada como tarea programada con Celery Beat | Obtención periódica de las estaciones SISAIRE desde el portal web del IDEAM | SISAIRE no ofrece API pública; reutilizar una herramienta ya desarrollada reduce el esfuerzo de desarrollo |
| Procesamiento geoespacial | GDAL, GeoPandas y Rasterio | Conversión a .shp, .kmz y .tif; operaciones vectoriales | Herramientas estándar, compatibles con ArcGIS y QGIS |
| Almacenamiento de archivos | Disco local o MinIO | Archivos exportados disponibles para descarga | A definir con el equipo de infraestructura del IDEAM |
| Servidor de aplicación | Gunicorn | Ejecución de Django en producción detrás de Nginx | Despliegue estándar de aplicaciones Django |
| Empaquetado y control de versiones | Docker, docker-compose y Git | Despliegue reproducible y trabajo colaborativo | Facilita la transferencia del sistema al IDEAM |

*Tabla 4. Stack tecnológico propuesto. Elaboración propia.*

### Decisión de usar Django en el backend

Se selecciona Django porque su extensión GeoDjango integra de forma nativa las operaciones espaciales sobre PostGIS que requiere el sistema (cruce de trayectorias con límites del DANE y consulta de estaciones y focos cercanos). Además, su panel de administración permite revisar y corregir manualmente las estaciones SISAIRE obtenidas por scraping sin desarrollo adicional, y su sistema de autenticación y migraciones reduce el esfuerzo de mantenimiento. La naturaleza asíncrona de la integración con NOAA no depende del framework web, ya que se delega a Celery.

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
| EstacionSISAIRE | Estaciones obtenidas del portal SISAIRE mediante scraping | código, nombre, municipio, estado, fecha de última actualización | Punto |
| FocoCalor | Detecciones de FIRMS consultadas | fecha y hora, instrumento, nivel de confianza | Punto |
| Exportacion | Archivos generados para descarga | corrida, formato, ruta, fecha | No aplica |
| RegistroAPI | Auditoría de llamadas a servicios externos | servicio, estado de la respuesta, fecha, corrida asociada | No aplica |

*Tabla 5. Entidades principales del modelo de datos (versión preliminar, sujeta a la estructura de datos que entregue la herramienta de scraping). Elaboración propia.*

## 6.8. Restricciones técnicas y de datos

- **Cuota de la API de NOAA:** 250 llamadas diarias por usuario; las consultas de estado y las descargas también se cuentan.
- **Disponibilidad del servicio de NOAA:** el servidor de la READY Web API no opera en ambiente operacional y no garantiza disponibilidad ni tiempos de respuesta.
- **Resolución meteorológica:** para Colombia, los datasets disponibles en la API son globales (GFS, GFS 0.25° y GDAS1); los de mayor resolución cubren únicamente Estados Unidos. Esto limita la precisión local de las trayectorias.
- **Alcance temporal de los modelos:** las trayectorias admiten hasta 120 horas de duración y las corridas de dispersión hasta 24 horas.
- **Formato ráster:** la API no entrega .tif de forma directa; este formato solo puede obtenerse a partir de corridas de dispersión, procesando su salida de concentración.
- **Datos de SISAIRE:** no existe una API pública; los datos se obtienen mediante una herramienta de scraping ya desarrollada, por lo que el sistema depende de la estructura y la disponibilidad del portal web del SISAIRE y del correcto funcionamiento de dicha herramienta.
- **Infraestructura del IDEAM:** el servidor requiere salida a internet hacia los servicios de NOAA, NASA y el portal web del SISAIRE.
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
| Condiciones de uso del portal SISAIRE y licencia de la herramienta de scraping | La obtención automatizada de datos debe hacerse de forma responsable (frecuencia moderada, sin afectar la disponibilidad del portal) y con conocimiento del IDEAM; debe revisarse la licencia del repositorio utilizado. |
| Cláusulas del Project Charter | La cláusula de propiedad intelectual establece que el software tendrá carácter académico y de acceso abierto; las de dependencia de NOAA y limitación de responsabilidad establecen el carácter informativo de la herramienta. |
| ISO/IEC 25010:2011 | Referencia de calidad (fiabilidad, usabilidad, mantenibilidad) para las pruebas del sistema. |

*Tabla 6. Normas, políticas y su implicación en el diseño. Elaboración propia.*

## 6.10. Fuentes de incertidumbre y riesgos

| Riesgo | Probabilidad | Impacto | Mitigación |
| --- | --- | --- | --- |
| Indisponibilidad o cambios en la API de NOAA | Media | Alta | Caché e histórico siempre disponibles; reintentos espaciados; mensajes de estado claros; documentación de la versión de la API utilizada |
| Agotamiento de la cuota diaria | Media | Alta | Caché, deduplicación de solicitudes, seguimiento de estado con intervalos crecientes y límite de corridas nuevas por usuario |
| Cambios en la estructura del portal SISAIRE o fallas de la herramienta de scraping | Media | Alta | Aislar el scraper en un módulo independiente con validación de la estructura obtenida; conservar la última carga válida de estaciones; documentar el procedimiento de actualización |
| Dependencia de una herramienta existente cuyo mantenimiento y licencia no están garantizados | Media | Media | Revisar la licencia y el estado del repositorio; fijar una versión; cubrir el módulo con pruebas automatizadas |
| Demora en la obtención de credenciales de NOAA | Media | Media | Gestionar la solicitud de forma institucional desde la primera semana |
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
6. **Tolerancia a fallos:** ante la indisponibilidad simulada de NOAA o una falla del scraping de SISAIRE, el sistema informa el estado y continúa sirviendo consultas y estaciones almacenadas.
7. **Usabilidad:** personal de la Subdirección de Estudios Ambientales del IDEAM completa una consulta, la visualización de capas y una exportación sin asistencia.
8. **Despliegue:** el sistema se levanta completo en el servidor de pruebas del IDEAM mediante docker-compose.

## 6.12. Despliegue en servidores del IDEAM

Todos los componentes (frontend, backend, base de datos, Redis y trabajadores de Celery) se ejecutan en el servidor o máquina virtual que asigne el IDEAM, empaquetados en contenedores y orquestados con docker-compose. Nginx recibe el tráfico en los puertos estándar y lo distribuye hacia el frontend y la API.

Requisitos a coordinar con el equipo de infraestructura del IDEAM:

- Docker y Docker Compose instalados en el servidor.
- Definición del acceso: intranet o internet público.
- Dominio o subdominio interno y certificado SSL.
- Salida a internet habilitada hacia los servicios de NOAA, NASA y el portal web del SISAIRE.
- Espacio en disco para la base de datos, el histórico de corridas y los archivos exportados.
