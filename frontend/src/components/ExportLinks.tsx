const FORMATS = [
  {
    format: 'shp',
    label: 'Shapefile',
    title: 'Shapefile (.zip): trayectorias, nodos, estaciones SISAIRE y tabla de mediciones',
  },
  { format: 'kmz', label: 'KMZ', title: 'KMZ para Google Earth (estaciones con mediciones)' },
  {
    format: 'geojson',
    label: 'GeoJSON',
    title: 'GeoJSON con trayectorias, nodos, estaciones SISAIRE y mediciones',
  },
] as const

/** Enlaces de descarga de una corrida completada (el backend genera los archivos). */
interface ExportLinksProps {
  runId: number
  simulated: boolean
  /** Mientras se descargan las mediciones, los archivos llevan solo las disponibles. */
  measurementsPending: boolean
}

export function ExportLinks({ runId, simulated, measurementsPending }: ExportLinksProps) {
  return (
    <>
      {simulated && <span className="hint export-note">Archivos de una corrida simulada</span>}
      {measurementsPending && (
        <span className="hint export-note">Mediciones SISAIRE en descarga: incompletas</span>
      )}
      {FORMATS.map(({ format, label, title }) => (
        <a
          key={format}
          className="button-secondary export-link"
          href={`/api/runs/${runId}/export/${format}/`}
          title={title}
          download
        >
          ⬇ {label}
        </a>
      ))}
    </>
  )
}
