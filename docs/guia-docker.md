# Guía de Docker para Air Tracker (Windows 11)

Esta guía explica cómo instalar Docker en Windows 11 y cómo usarlo para levantar Air Tracker en un equipo de desarrollo. No supone experiencia previa con Docker.

## Por qué Docker

Air Tracker tiene siete piezas que deben correr juntas: base de datos PostGIS, Redis, backend Django, worker y beat de Celery, frontend y Nginx. Docker empaqueta cada pieza en un **contenedor** con todo lo que necesita (incluidas librerías geoespaciales como GDAL, difíciles de instalar en Windows), y `docker compose` las arranca juntas con un solo comando. El mismo archivo `docker-compose.yml` sirve en los equipos del equipo y en el servidor del IDEAM.

Conceptos mínimos:

| Término | Qué es |
| --- | --- |
| Imagen | Plantilla de solo lectura (por ejemplo, PostGIS 17 o el backend ya instalado). |
| Contenedor | Una imagen en ejecución. Se puede detener, borrar y volver a crear sin perder datos si estos están en un volumen. |
| Volumen | Disco persistente administrado por Docker. Aquí vive la base de datos. |
| Servicio | Cada pieza definida en `docker-compose.yml` (`db`, `redis`, `backend`, `worker`, `beat`, `frontend`, `nginx`). |

## 1. Requisitos

- Windows 11 de 64 bits (Home, Pro o Education).
- 8 GB de RAM como mínimo (16 GB recomendados).
- Unos 15 GB libres en disco para imágenes y datos.
- **Virtualización activada** en el equipo. Para comprobarlo: Administrador de tareas → Rendimiento → CPU → "Virtualización: Habilitado".
  - Si aparece "Deshabilitado", hay que activarla en la BIOS/UEFI del equipo. La opción suele llamarse *Intel VT-x*, *Intel Virtualization Technology*, *AMD-V* o *SVM Mode*, y su ubicación depende del fabricante.

## 2. Instalar o actualizar WSL 2

Docker Desktop usa WSL 2 (el subsistema de Linux de Windows) para ejecutar los contenedores. No es necesario instalar una distribución de Linux: Docker crea la suya.

1. Abra **PowerShell como administrador** (clic derecho en Inicio → "Terminal (Administrador)").
2. Compruebe si WSL ya está instalado:

   ```powershell
   wsl --status
   ```

3. Según el resultado:
   - **Si el comando responde** (aunque diga que no hay distribuciones instaladas), actualícelo:

     ```powershell
     wsl --update
     wsl --set-default-version 2
     ```

   - **Si el comando no existe**, instálelo sin distribución:

     ```powershell
     wsl --install --no-distribution
     ```

4. Reinicie el equipo.

## 3. Instalar Docker Desktop

Use una de las dos opciones.

**Opción A: instalador (recomendada)**

1. Descargue Docker Desktop desde el sitio oficial: <https://www.docker.com/products/docker-desktop/>. Elija "Download for Windows – AMD64" (o "ARM64" si su equipo tiene procesador ARM, por ejemplo Snapdragon).
2. Ejecute `Docker Desktop Installer.exe`.
3. Cuando lo pregunte, deje marcada la opción **"Use WSL 2 instead of Hyper-V (recommended)"**.
4. Al terminar, cierre sesión o reinicie el equipo si el instalador lo pide.

**Opción B: winget (desde PowerShell)**

```powershell
winget install -e --id Docker.DockerDesktop
```

Después reinicie el equipo.

> **Licencia.** Docker Desktop es gratuito para uso personal, educativo, proyectos de código abierto no comerciales y empresas pequeñas (menos de 250 empleados y menos de 10 millones de dólares de ingresos anuales). El uso en este proyecto académico entra en esa categoría. En los servidores Linux del IDEAM no se usa Docker Desktop sino **Docker Engine**, que es software libre. Verifique los términos vigentes en <https://www.docker.com/pricing/faq/>.

## 4. Primer arranque de Docker Desktop

1. Abra **Docker Desktop** desde el menú Inicio.
2. Acepte los términos de servicio.
3. La cuenta de Docker es opcional: puede continuar sin iniciar sesión.
4. Espere a que el indicador de la esquina inferior izquierda muestre que el motor está en ejecución (en verde, "Engine running").
5. Opcional: en Settings → General puede activar o desactivar "Start Docker Desktop when you sign in". Si lo desactiva, recuerde abrir Docker Desktop antes de trabajar en el proyecto.

## 5. Verificar la instalación

Abra una **terminal nueva** (las terminales abiertas antes de instalar no reconocen el comando `docker`) y ejecute:

```powershell
docker --version
docker compose version
docker run --rm hello-world
```

El último comando descarga una imagen de prueba y debe mostrar el mensaje "Hello from Docker!".

> **Si trabaja en VS Code:** cierre y vuelva a abrir VS Code después de instalar Docker. Así sus terminales integradas (y Claude Code) encuentran el comando `docker`.

## 6. Ajuste opcional de memoria

WSL 2 puede usar hasta la mitad de la RAM del equipo. Si el equipo se pone lento, cree el archivo `C:\Users\<su-usuario>\.wslconfig` con este contenido:

```ini
[wsl2]
memory=6GB
processors=4
```

Luego aplique el cambio con `wsl --shutdown` y vuelva a abrir Docker Desktop. Air Tracker funciona bien con 4 a 6 GB.

## 7. Levantar Air Tracker

### Primera vez

Los pasos completos están en la sección "Instalación local paso a paso" del [README](../README.md#instalación-local-paso-a-paso). En resumen, desde PowerShell:

```powershell
git clone https://github.com/airtrackertpi/airtracker.git
cd airtracker
Copy-Item .env.example .env
notepad .env
```

En `.env` escriba su clave de FIRMS en la línea `FIRMS_MAP_KEY=` y guarde. El archivo `.env` está excluido de git y nunca debe subirse al repositorio.

Luego construya y arranque todo en segundo plano:

```powershell
docker compose up --build -d
```

La primera vez tarda varios minutos: descarga las imágenes base (PostGIS, Redis, Node, Python, Nginx) e instala las dependencias. Las siguientes veces arranca en segundos. Con `docker compose ps` puede ver cuándo `backend`, `db` y `redis` quedan como *healthy*.

Si descargó los límites del DANE (ver [data/README.md](../data/README.md)), cárguelos una sola vez:

```powershell
docker compose exec backend python manage.py load_dane_boundaries
```

Luego abra en el navegador:

| Dirección | Qué es |
| --- | --- |
| <http://localhost:8080> | La aplicación (mapa) |
| <http://localhost:8080/api/health/> | Estado del backend, la base de datos y Redis |
| <http://localhost:8080/admin/> | Panel de administración de Django |

> Si prefiere ver los registros en la terminal, arranque sin `-d` (`docker compose up --build`) y detenga todo con `Ctrl + C`.

### Crear el usuario administrador

Con los contenedores en marcha:

```powershell
docker compose exec backend python manage.py createsuperuser
```

### Uso diario

| Tarea | Comando |
| --- | --- |
| Arrancar en segundo plano | `docker compose up -d` |
| Ver qué servicios están corriendo | `docker compose ps` |
| Ver registros (logs) en vivo | `docker compose logs -f backend worker` |
| Detener sin borrar nada | `docker compose stop` |
| Detener y borrar contenedores (los datos se conservan) | `docker compose down` |
| Ejecutar las pruebas del backend | `docker compose exec backend pytest` |
| Crear migraciones tras cambiar modelos | `docker compose exec backend python manage.py makemigrations` |
| Aplicar migraciones | `docker compose exec backend python manage.py migrate` |
| Recargar las estaciones SISAIRE | `docker compose exec backend python manage.py sync_stations` |
| Consola de Django | `docker compose exec backend python manage.py shell` |
| Consola de la base de datos | `docker compose exec db psql -U air_tracker -d air_tracker` |

### Cuándo reiniciar o reconstruir

| Cambio | Qué hacer |
| --- | --- |
| Código del backend | Nada: el backend se recarga solo. |
| Código de tareas Celery | `docker compose restart worker beat` |
| Código del frontend | Nada: el navegador se actualiza solo. |
| Archivo `.env` | `docker compose up -d --force-recreate` |
| `requirements.txt` del backend | `docker compose up -d --build backend worker beat` |
| `package.json` del frontend | `docker compose up -d --build --renew-anon-volumes frontend` |

### Borrar todo, incluida la base de datos

```powershell
docker compose down -v
```

**Cuidado:** `-v` borra los volúmenes, es decir, la base de datos con el histórico de corridas. Úselo solo para empezar desde cero.

## 8. Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| `docker : El término 'docker' no se reconoce...` | La terminal se abrió antes de instalar Docker. Abra una nueva o reinicie VS Code. |
| `error during connect` o `Cannot connect to the Docker daemon` | Docker Desktop no está abierto. Ábralo y espere a que el motor esté en ejecución. |
| "WSL 2 installation is incomplete" o "Virtualization support not detected" | Ejecute `wsl --update` como administrador, o active la virtualización en la BIOS (sección 1). |
| `Bind for 0.0.0.0:8080 failed: port is already allocated` | Otro programa usa el puerto 8080. Cambie `HTTP_PORT` en `.env` (por ejemplo, `8081`) y vuelva a arrancar. |
| `exec ... entrypoint.sh: no such file or directory` | El script quedó con finales de línea de Windows (CRLF). El repositorio ya fuerza LF (`.gitattributes`); ejecute `git add --renormalize .` y reconstruya con `docker compose build`. |
| El backend no arranca y los logs mencionan la base de datos | La base de datos aún no está lista o hay un error en `.env`. Revise con `docker compose logs db`. |
| Los cambios del frontend no aparecen | `docker compose restart frontend` y recargue el navegador con `Ctrl + F5`. |
| El disco se llena | `docker system df` muestra el uso. `docker system prune` borra imágenes y contenedores sin uso (no borra volúmenes). |
