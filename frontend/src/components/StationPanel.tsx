import type { StationCollection } from '../api/types'
import { formatColombia } from '../utils/time'

interface StationPanelProps {
  data: StationCollection | null
  error: string | null
  onReload: () => void
}

export function StationPanel({ data, error, onReload }: StationPanelProps) {
  if (error) {
    return (
      <div className="alert alert-error" role="alert">
        {error}{' '}
        <button type="button" className="link-button" onClick={onReload}>
          Reintentar
        </button>
      </div>
    )
  }
  if (!data) return <p className="hint">Cargando estaciones…</p>
  const { metadata } = data
  return (
    <>
      <p className="hint">
        {metadata.count} estaciones.
        {metadata.last_sync && ` Última sincronización: ${formatColombia(metadata.last_sync)}.`}
      </p>
      {metadata.is_example_data && (
        <p className="notice">
          Son estaciones de ejemplo mientras se integra la herramienta de scraping de SISAIRE; no
          corresponden a estaciones reales.
        </p>
      )}
    </>
  )
}
