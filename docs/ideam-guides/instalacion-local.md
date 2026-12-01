# Instalación local de Air Tracker en Windows

Esta guía explica cómo instalar Air Tracker en un computador con Windows usando el instalador, sin descargar el código ni usar la terminal. Está dirigida al personal técnico del IDEAM que usará la aplicación en su propio computador. Para instalarla en un servidor, vea el [despliegue en servidor](despliegue-servidor.md).

> **Herramienta informativa.** Air Tracker superpone trayectorias HYSPLIT, puntos de calor FIRMS y estaciones SISAIRE. No es un pronunciamiento oficial del IDEAM ni hace análisis estadístico, correlaciones ni atribución causal.

## Qué hay que saber antes

- **Cada computador funciona por separado.** Las corridas, el histórico y la caché quedan solo en el equipo donde se calcularon. Para compartirlos entre usuarios, use la instalación en servidor.
- **La key de HYSPLIT es de cada usuario o entidad.** El instalador no trae ninguna clave. Las 250 llamadas diarias de la READY Web API son por key: si varios equipos usan la misma, comparten ese límite.
- **El instalador no instala Docker.** Docker es un requisito que cada equipo instala por su cuenta, con su licencia (ver Requisitos).

## Requisitos

| Requisito | Detalle |
| --- | --- |
| Sistema | Windows 10 u 11 de 64 bits. |
| Docker | **Docker Desktop** u otro compatible (por ejemplo **Rancher Desktop**, gratuito), instalado y en ejecución. Docker Desktop es gratuito para uso personal, educativo y empresas pequeñas, pero **es de pago para organizaciones de más de 250 empleados o más de 10 millones de dólares de ingresos anuales**. La entidad debe revisar qué opción le corresponde. Docker necesita WSL 2 y la virtualización activa (BIOS), y para instalarlo se requieren permisos de administrador. |
| Memoria y disco | Al menos 8 GB de RAM y unos 6 GB libres. |
| Internet | Hacia `apps.arl.noaa.gov` (HYSPLIT), `firms.modaps.eosdis.nasa.gov` (FIRMS), `gis.ideam.gov.co` y `sisaire.ideam.gov.co` (estaciones y mediciones), `www.datos.gov.co` (mediciones de años cerrados), `ghcr.io` (descarga de la aplicación) y `tile.openstreetmap.org` (mapa base). |
| Key de HYSPLIT | **Obligatoria.** Se solicita a NOAA (ARL) por correo a arl.webmaster@noaa.gov. |
| MAP_KEY de FIRMS | Opcional y gratuita: <https://firms.modaps.eosdis.nasa.gov/api/map_key/>. Sin ella no se muestran los puntos de calor. |

## 1. Descargar el instalador

En la página de versiones del repositorio, <https://github.com/airtrackertpi/airtracker/releases>, descargue el archivo `AirTracker-Setup-X.Y.Z.exe` de la versión más reciente (unos 45 MB).

## 2. Instalar

1. Abra Docker y espere a que diga que está en ejecución.
2. Ejecute `AirTracker-Setup-X.Y.Z.exe`. **No pide permisos de administrador**: se instala solo para el usuario actual, en `%LOCALAPPDATA%\Programs\Air Tracker`.
   - Si Windows muestra **"Windows protegió su PC"**, haga clic en **Más información → Ejecutar de todas formas**. Aparece porque el instalador no tiene firma digital, que es un certificado de pago.
3. Lea la pantalla de requisitos y siga el asistente. Si no encuentra Docker, lo advierte y deja continuar para instalarlo después.
4. Al final, deje marcada la opción **"Configurar las claves e iniciar Air Tracker"** y haga clic en **Finalizar**.

## 3. Escribir las claves

Se abre esta ventana:

![Ventana de claves](../img/instalacion-local-claves.png)

- **Key de HYSPLIT:** obligatoria.
- **MAP_KEY de FIRMS:** opcional.
- **Puerto:** déjelo en 8080, salvo que otro programa ya lo use.

Haga clic en **Guardar**. Las claves quedan solo en este computador, en el archivo `.env` de la carpeta de instalación.

## 4. Primer inicio

Se abre una ventana negra que muestra el avance. **La primera vez tarda varios minutos:**

- descarga la aplicación (unos 2 GB);
- crea la base de datos;
- carga las estaciones SISAIRE del IDEAM y los límites del DANE.

No la cierre. Cuando termina, Air Tracker se abre en el navegador en <http://localhost:8080>. Los inicios siguientes tardan unos segundos.

Para usar la aplicación, vea el [manual de usuario](manual-de-usuario.md).

## Uso diario

El instalador deja estos accesos en el menú Inicio, en la carpeta **Air Tracker**:

| Acceso | Qué hace |
| --- | --- |
| **Air Tracker** | Inicia la aplicación (abre Docker si hace falta) y la abre en el navegador. También queda en el escritorio si se eligió. |
| **Detener Air Tracker** | La apaga para liberar memoria. Las corridas y los datos se conservan. |
| **Configurar claves de Air Tracker** | Cambia las claves o el puerto. Si la aplicación está abierta, aplica el cambio de inmediato. |
| **Diagnóstico de Air Tracker** | Guarda en el escritorio un archivo con el estado y los registros, para enviarlo a soporte. **No incluye las claves.** |
| **Desinstalar Air Tracker** | Ver más abajo. |

Mientras Docker esté abierto, Air Tracker sigue funcionando aunque se cierre el navegador. Si Docker se inicia con Windows, Air Tracker también arranca solo, salvo que se haya detenido con **Detener Air Tracker**. La dirección es siempre <http://localhost:8080> (o el puerto elegido) y solo es accesible desde el propio computador.

## Actualizar a una versión nueva

Descargue el instalador nuevo y ejecútelo. Por defecto se instala en la misma carpeta, y **las claves, el histórico y la caché se conservan**. Al terminar, la ventana de claves aparece ya llena: solo hay que hacer clic en **Guardar**. Luego se descarga la versión nueva de la aplicación.

## Desinstalar

Use **Desinstalar Air Tracker** del menú Inicio, o *Configuración → Aplicaciones*. Con Docker en ejecución, el desinstalador:

- quita los contenedores y las imágenes de la aplicación, lo que libera unos 2 GB;
- pregunta si borra también los datos (histórico de corridas y caché).
  - Si responde **No**, los datos y las claves se conservan y vuelven a aparecer al reinstalar.
  - Si responde **Sí**, se borra todo.

Docker no se desinstala; si ya no lo necesita, desinstálelo aparte.

## Problemas frecuentes

| Síntoma | Solución |
| --- | --- |
| "No se encontró Docker en este computador" | Instale Docker Desktop (u otro compatible) y vuelva a abrir Air Tracker. |
| "Docker está instalado, pero no responde" | Abra Docker y espere a que esté en ejecución. Si no arranca, revise que WSL 2 y la virtualización estén activos (requiere al área de TI). |
| "El puerto 8080 ya lo usa otro programa" | En **Configurar claves de Air Tracker**, cambie el puerto (por ejemplo, 8090). |
| La ventana negra se cierra de inmediato o dice que la ejecución de scripts está deshabilitada | Una directiva del equipo bloquea los scripts de PowerShell. El área de TI debe permitir la ejecución de `air-tracker.ps1` en la carpeta de instalación. |
| No se pudo iniciar (error al descargar) | Revise la conexión a internet y que `ghcr.io` no esté bloqueado por el proxy o el firewall. |
| Las corridas terminan en error | Revise la key de HYSPLIT en **Configurar claves**. La READY Web API de NOAA no tiene garantía de disponibilidad; si el error es de NOAA, intente más tarde. |
| "FIRMS no está configurado" en la capa de puntos de calor | Falta la MAP_KEY de FIRMS: agréguela en **Configurar claves**. |
| Cualquier otro problema | Use **Diagnóstico de Air Tracker** y envíe el archivo que guarda en el escritorio. |

## Para soporte técnico

- La carpeta de instalación es `%LOCALAPPDATA%\Programs\Air Tracker`. Contiene:
  - `compose.yml`: la definición de los servicios, la misma que [deploy/compose.yml](../../deploy/compose.yml) del repositorio;
  - `.env`: las claves y las contraseñas generadas;
  - `air-tracker.ps1`: el lanzador;
  - `data\dane\MGN2021`: los límites del DANE.
- Los contenedores forman el proyecto `air-tracker-app`. Con una terminal en esa carpeta se pueden ver los registros:

  ```powershell
  docker compose --env-file .env logs -f backend worker
  ```
- El panel de administración (<http://localhost:8080/admin/>) requiere un usuario, que se crea con:

  ```powershell
  docker compose --env-file .env exec backend python manage.py createsuperuser
  ```
- Decisiones de diseño de esta instalación: [decisiones-tecnicas.md, sección 24](../decisiones-tecnicas.md#24-instalador-local-para-windows).
