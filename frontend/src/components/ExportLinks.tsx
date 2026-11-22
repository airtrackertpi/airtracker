const FORMATS = [
  {
    format: 'shp',
    label: 'Shapefile',
    title:
      'Shapefile (.zip): trayectorias, nodos, estaciones SISAIRE, tabla de mediciones y puntos de calor FIRMS',
  },
  {
    format: 'kmz',
    label: 'KMZ',
    title: 'KMZ para Google Earth (estaciones con mediciones y puntos de calor FIRMS)',
  },
  {
    format: 'geojson',
    label: 'GeoJSON',
    title: 'GeoJSON con trayectorias, nodos, estaciones SISAIRE, mediciones y puntos de calor FIRMS',
  },
] as const

export type ExportFormat = (typeof FORMATS)[number]['format']

/** Botones de descarga en Shapefile, KMZ y GeoJSON; href da la URL de cada formato. */
export function ExportFormatLinks({ href }: { href: (format: ExportFormat) => string }) {
  return (
    <>
      {FORMATS.map(({ format, label, title }) => (
        <a key={format} className="button-secondary export-link" href={href(format)} title={title} download>
          ⬇ {label}
        </a>
      ))}
    </>
  )
}

/** Enlaces de descarga de una corrida completada (el backend genera los archivos). */
interface ExportLinksProps {
  runId: number
  simulated: boolean
  /** Mientras se descargan las mediciones, los archivos llevan solo las disponibles. */
  measurementsPending: boolean
  /** Radios elegidos (hotspots_km y stations_km), sin el "?"; vacío: por defecto. */
  exportQuery: string
}

export function ExportLinks({
  runId,
  simulated,
  measurementsPending,
  exportQuery,
}: ExportLinksProps) {
  return (
    <>
      {simulated && <span className="hint export-note">Archivos de una corrida simulada</span>}
      {measurementsPending && (
        <span className="hint export-note">Mediciones SISAIRE en descarga: incompletas</span>
      )}
      <ExportFormatLinks
        href={(format) =>
          `/api/runs/${runId}/export/${format}/${exportQuery ? `?${exportQuery}` : ''}`
        }
      />
    </>
  )
}
