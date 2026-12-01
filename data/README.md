# Datos geográficos locales

Esta carpeta no se versiona (salvo este archivo). Se monta en solo lectura en
el backend como `/data`.

## Límites administrativos del DANE (MGN 2021)

1. Descargue "Marco geoestadístico nacional MGN2021" (ShapeFile) desde
   <https://www.dane.gov.co/files/geoportal-provisional/>.
2. De la carpeta `ADMINISTRATIVO/` copie a `data/dane/MGN2021/` los archivos
   `.shp`, `.shx`, `.dbf`, `.prj` y `.cpg` de `MGN_DPTO_POLITICO` y
   `MGN_MPIO_POLITICO` (unos 110 MB; el resto de la descarga no se usa).
3. Cargue los límites en la base de datos:

   ```powershell
   docker compose exec backend python manage.py load_dane_boundaries
   ```

El comando transforma las geometrías de MAGNA-SIRGAS (EPSG:4686) a WGS 84
(EPSG:4326) y se puede ejecutar de nuevo para actualizar los datos.

Con `DANE_LOAD_ON_START=true` el backend los carga solo al arrancar si la
tabla está vacía (`load_dane_boundaries --if-empty`). Así lo hacen la
instalación local de Windows, que trae los shapefiles en el instalador, y el
servidor ([docs/ideam-guides/despliegue-servidor.md](../docs/ideam-guides/despliegue-servidor.md)).
