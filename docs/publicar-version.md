# Publicar una versión (instalador e imágenes)

Guía para el equipo de desarrollo. Explica cómo se generan el instalador de Windows ([instalacion-local.md](ideam-guides/instalacion-local.md)) y las imágenes de Docker que usan la instalación local y el servidor ([despliegue-servidor.md](ideam-guides/despliegue-servidor.md)).

## Cómo funciona

Al subir a GitHub una etiqueta `vX.Y.Z`, el flujo [.github/workflows/release.yml](../.github/workflows/release.yml) hace dos cosas:

1. **Imágenes de Docker.** Compila y sube a GitHub Container Registry:
   - `ghcr.io/airtrackertpi/airtracker-backend:X.Y.Z`: Django, Celery y GDAL, sin las herramientas de prueba;
   - `ghcr.io/airtrackertpi/airtracker-web:X.Y.Z`: el frontend compilado servido por Nginx ([deploy/web.Dockerfile](../deploy/web.Dockerfile)).

   Las dos también quedan con la etiqueta `latest`.
2. **Instalador.** Compila `AirTracker-Setup-X.Y.Z.exe` con Inno Setup ([deploy/windows/air-tracker.iss](../deploy/windows/air-tracker.iss)) y lo adjunta a la versión en *Releases*. El instalador fija esa versión de las imágenes en el archivo `VERSION`; el lanzador la usa al iniciar.

| Archivo | Para qué sirve |
| --- | --- |
| `deploy/compose.yml` | Servicios con imágenes publicadas (local y servidor). |
| `deploy/compose.server.yml` | HTTPS en el servidor. |
| `deploy/env.template` | Plantilla del `.env`; el lanzador genera las contraseñas. |
| `deploy/windows/air-tracker.ps1` | Lanzador: iniciar, detener, configurar claves, diagnóstico, desinstalar. |
| `deploy/windows/air-tracker.iss` | Script del instalador. |
| `deploy/windows/requisitos.txt` | Pantalla de requisitos del instalador. |
| `nginx/app.conf` | Nginx de la imagen web (HTTP). |

## Preparación (una sola vez)

1. **Límites del DANE.** No están en git (unos 110 MB). Se suben una vez como archivo adjunto de una versión especial:
   1. Cree el zip con los 10 archivos de `data/dane/MGN2021/` (`MGN_DPTO_POLITICO.*` y `MGN_MPIO_POLITICO.*`), sin carpetas dentro:

      ```powershell
      Compress-Archive -Path data/dane/MGN2021/MGN_DPTO_POLITICO.*, data/dane/MGN2021/MGN_MPIO_POLITICO.* -DestinationPath build/dane-mgn2021.zip
      ```
   2. En GitHub, en *Releases → Draft a new release*:
      - cree la etiqueta `datos-dane`;
      - use el título "Datos: límites del DANE (MGN 2021)";
      - adjunte `dane-mgn2021.zip`;
      - marque **Set as a pre-release**, para que no aparezca como la versión más reciente;
      - publique.

      El flujo descarga el zip de ahí en cada versión. Fuente: DANE, Marco Geoestadístico Nacional 2021.
2. **Visibilidad de las imágenes.** Después de la primera publicación, revise en la organización, en *Packages*, que `airtracker-backend` y `airtracker-web` sean **públicos**. Si no, los equipos del IDEAM no las pueden descargar. Se cambia en *Package settings → Change visibility*. Solo hace falta la primera vez.
3. **Permisos del flujo.** El flujo pide sus permisos en el propio archivo (`contents: write` para crear la versión y `packages: write` para subir las imágenes), así que no hace falta cambiar *Workflow permissions*. Sí hay que revisar dos cosas:
   - En *Settings → Actions → General → Actions permissions* debe estar permitido usar acciones de terceros (`docker/*`, `softprops/action-gh-release`).
   - Si el flujo falla con `Resource not accessible by integration` o `installation not allowed to create organization package`, un owner debe revisar la configuración de *Actions* y de *Packages* de la organización.

## Publicar una versión

1. Verifique que todo pasa:

   ```powershell
   docker compose exec backend pytest
   docker compose exec backend ruff check .
   docker compose exec frontend npm run typecheck
   docker compose exec frontend npm run lint
   ```
2. Cree y suba la etiqueta desde `main` actualizado:

   ```powershell
   git tag v1.0.0
   git push origin v1.0.0
   ```
3. Siga el avance en la pestaña *Actions* (unos 10 minutos). Al terminar, el instalador queda en *Releases*, en la versión `v1.0.0`.

Si un flujo falla, corrija, borre la etiqueta (`git push origin :refs/tags/v1.0.0` y `git tag -d v1.0.0`) y vuelva a crearla.

## Probar el instalador en su equipo antes de publicar

Requiere Inno Setup 6 (`winget install JRSoftware.InnoSetup`) y los límites del DANE en `data/dane/MGN2021/`.

```powershell
# Imágenes locales con la versión de prueba que usa el instalador por defecto
docker build --build-arg INSTALL_DEV=false -t ghcr.io/airtrackertpi/airtracker-backend:0.0.0-local backend
docker build -f deploy/web.Dockerfile -t ghcr.io/airtrackertpi/airtracker-web:0.0.0-local .

# Instalador (queda en build/)
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" deploy\windows\air-tracker.iss
```

- Al instalar `build/AirTracker-Setup-0.0.0-local.exe`, el lanzador usa esas imágenes locales y no las descarga.
- Si el entorno de desarrollo está abierto, el puerto 8080 está ocupado: elija otro en la ventana de claves.
- Para probar sin ventanas: `air-tracker.ps1 configure -NoGui -HysplitKey ... -Port 8090` y luego `air-tracker.ps1 start -NoGui`.
- La imagen de la ventana de claves de la guía se regenera con `air-tracker.ps1 configure -SnapshotPath docs/img/instalacion-local-claves.png`.
