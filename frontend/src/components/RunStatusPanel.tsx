import type { Run, RunOutcome } from '../api/types'
import { FORECAST_NOTICE } from '../config'
import { formatUtc } from '../utils/time'

interface RunStatusPanelProps {
  run: Run
  outcome?: RunOutcome
  message?: string
  error: string | null
  hasTrajectories: boolean
  onUsePeriod: () => void
  onZoom: () => void
}

export function RunStatusPanel({
  run,
  outcome,
  message,
  error,
  hasTrajectories,
  onUsePeriod,
  onZoom,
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
      {hasTrajectories && (
        <div className="field-row">
          <button type="button" className="button-secondary" onClick={onZoom}>
            Acercar a la trayectoria
          </button>
          <button type="button" className="button-secondary" onClick={onUsePeriod}>
            Ver focos del periodo
          </button>
        </div>
      )}
    </>
  )
}
