import type { Run, RunHotspotCollection, RunOutcome } from '../api/types'
import { FIRMS_SOURCE_LABELS, FORECAST_NOTICE } from '../config'
import { HELP } from '../help'
import { formatUtc } from '../utils/time'
import { InfoTip } from './InfoTip'

interface RunHotspotsSummaryProps {
  data: RunHotspotCollection | null
  loading: boolean
  error: string | null
}

/** Cuántos focos cercanos tiene la corrida y de qué fuentes (los mismos de la exportación). */
function RunHotspotsSummary({ data, loading, error }: RunHotspotsSummaryProps) {
  if (loading) return <p className="hint">Consultando focos FIRMS cercanos a la corrida…</p>
  if (error) return <p className="notice">No se pudieron consultar los focos cercanos: {error}</p>
  if (!data) return null
  const { count, buffer_km: buffer, sources, error: firmsError, truncated } = data.metadata
  const sourceNames = sources.map((s) => FIRMS_SOURCE_LABELS[s] ?? s).join(', ')
  return (
    <>
      <p className="hint">
        {count === 1 ? '1 foco FIRMS' : `${count.toLocaleString('es-CO')} focos FIRMS`} a menos de{' '}
        {buffer.toLocaleString('es-CO')} km de la trayectoria en las horas de la corrida
        {sourceNames && ` (${sourceNames})`}.{' '}
        <InfoTip label="focos cercanos a la corrida">{HELP.runHotspots}</InfoTip>
      </p>
      {firmsError && <p className="notice">Focos incompletos: {firmsError}</p>}
      {truncated && <p className="notice">Se muestran solo los primeros focos (límite).</p>}
    </>
  )
}

interface RunStatusPanelProps {
  run: Run
  outcome?: RunOutcome
  message?: string
  error: string | null
  hasTrajectories: boolean
  runHotspots: RunHotspotsSummaryProps
  onZoom: () => void
  /** Cierra la corrida y deja el mapa como al entrar, listo para una corrida nueva. */
  onClose: () => void
}

export function RunStatusPanel({
  run,
  outcome,
  message,
  error,
  hasTrajectories,
  runHotspots,
  onZoom,
  onClose,
}: RunStatusPanelProps) {
  return (
    <>
      {message && (
        <p className={outcome === 'cache_hit' ? 'alert alert-success' : 'alert alert-info'}>
          {message}
        </p>
      )}
      <p aria-live="polite">
        <span className={`badge badge-${run.status}`}>
          {run.is_pending && <span className="spinner" aria-hidden="true" />}
          {run.status_display}
        </span>{' '}
        <span className="hint">
          Corrida #{run.id}
          {run.noaa_status && ` · estado en NOAA: ${run.noaa_status}`}
        </span>
      </p>
      {run.status === 'failed' && run.error_message && (
        <p className="alert alert-error" role="alert">
          {run.error_message}
        </p>
      )}
      {error && <p className="notice">No se pudo actualizar el estado: {error}</p>}
      {run.meteorology === 'forecast' && <p className="notice">{FORECAST_NOTICE}</p>}
      {run.simulated && (
        <p className="notice">
          Corrida simulada (HYSPLIT_MODE=mock): la trayectoria no proviene de un cálculo de HYSPLIT.
        </p>
      )}
      <p className="hint">
        {run.direction_display} · {run.dataset} · {formatUtc(run.start_time)} ·{' '}
        {run.duration_hours} h · {run.heights_m.join(' / ')} m
      </p>
      {hasTrajectories && (
        <p className="hint">El detalle de entrada y salida está en la tabla de atributos.</p>
      )}
      {hasTrajectories && run.status === 'completed' && <RunHotspotsSummary {...runHotspots} />}
      <div className="field-row">
        {hasTrajectories && (
          <button type="button" className="button-secondary" onClick={onZoom}>
            Acercar a la trayectoria
          </button>
        )}
        <button
          type="button"
          className="button-secondary"
          onClick={onClose}
          title="Cierra la corrida y deja el mapa como al entrar, listo para una corrida nueva"
        >
          Cerrar corrida
        </button>
      </div>
    </>
  )
}
