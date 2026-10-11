const FORMATS = [
  { format: 'shp', label: 'Shapefile', title: 'Shapefile (.zip): capas de trayectorias y nodos' },
  { format: 'kmz', label: 'KMZ', title: 'KMZ para Google Earth' },
  { format: 'geojson', label: 'GeoJSON', title: 'GeoJSON con trayectorias y nodos' },
] as const

/** Enlaces de descarga de una corrida completada (el backend genera los archivos). */
export function ExportLinks({ runId, simulated }: { runId: number; simulated: boolean }) {
  return (
    <>
      {simulated && <span className="hint export-note">Archivos de una corrida simulada</span>}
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
