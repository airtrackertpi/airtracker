import type { Run, RunOutcome } from '../api/types'
import { formatCoordinates } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'

interface RunStatusPanelProps {
  run: Run
  outcome?: RunOutcome
  message?: string
  error: string | null
  hasTrajectories: boolean
  onUsePeriod: () => void
  onZoom: () => void
}

function expiryText(run: Run): string {
  if (run.status !== 'completed') return 'Se define al completarse'
  return run.expires_at ? `Hasta ${formatColombia(run.expires_at)}` : 'Indefinida (datos de archivo)'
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
      {run.simulated && (
        <p className="notice">
          Corrida simulada (HYSPLIT_MODE=mock): la trayectoria no proviene de un cálculo de HYSPLIT.
        </p>
      )}
      <table className="details">
        <tbody>
          <tr>
            <th>Origen</th>
            <td>{formatCoordinates(run.latitude, run.longitude)}</td>
          </tr>
          <tr>
            <th>Inicio</th>
            <td>
              {formatUtc(run.start_time)}
              <br />
              <small>{formatColombia(run.start_time)}</small>
            </td>
          </tr>
          <tr>
            <th>Dirección</th>
            <td>{run.direction_display}</td>
          </tr>
          <tr>
            <th>Duración</th>
            <td>{run.duration_hours} h</td>
          </tr>
          <tr>
            <th>Alturas</th>
            <td>{run.heights_m.map((h) => h.toLocaleString('es-CO')).join(', ')} m</td>
          </tr>
          <tr>
            <th>Dataset</th>
            <td>{run.dataset_display}</td>
          </tr>
          <tr>
            <th>Periodo simulado</th>
            <td>
              {formatUtc(run.period_start)} a<br />
              {formatUtc(run.period_end)}
            </td>
          </tr>
          <tr>
            <th>Vigencia en caché</th>
            <td>{expiryText(run)}</td>
          </tr>
        </tbody>
      </table>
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
