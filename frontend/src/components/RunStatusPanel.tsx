import type { ReactNode } from 'react'
import type { Run, RunOutcome } from '../api/types'
import { FIRMS_SOURCE_LABELS, FORECAST_NOTICE } from '../config'
import { HELP } from '../help'
import type { RunHotspotsResult } from '../hooks/useRunHotspots'
import { formatUtc } from '../utils/time'
import { InfoTip } from './InfoTip'

/** Cuántos puntos de calor cercanos tiene la corrida y de qué fuentes (los de la exportación). */
function RunHotspotsSummary({ data, loading, error }: RunHotspotsResult) {
  if (loading) {
    return <p className="hint">Consultando puntos de calor FIRMS cercanos a la corrida…</p>
  }
  if (error) {
    return <p className="notice">No se pudieron consultar los puntos de calor cercanos: {error}</p>
  }
  if (!data) return null
  const { count, buffer_km: buffer, sources, error: firmsError, truncated } = data.metadata
  const sourceNames = sources.map((s) => FIRMS_SOURCE_LABELS[s] ?? s).join(', ')
  return (
    <>
      <p className="hint">
        {count === 1
          ? '1 punto de calor FIRMS'
          : `${count.toLocaleString('es-CO')} puntos de calor FIRMS`}{' '}
        a menos de{' '}
        {buffer.toLocaleString('es-CO')} km de la trayectoria en las horas de la corrida
        {sourceNames && ` (${sourceNames})`}.{' '}
        <InfoTip label="puntos de calor cercanos a la corrida">{HELP.runHotspots}</InfoTip>
      </p>
      {firmsError && <p className="notice">Puntos de calor incompletos: {firmsError}</p>}
      {truncated && (
        <p className="notice">Se muestran solo los primeros puntos de calor (límite).</p>
      )}
    </>
  )
}

interface RunStatusPanelProps {
  run: Run
  outcome?: RunOutcome
  message?: string
  error: string | null
  hasTrajectories: boolean
  runHotspots: RunHotspotsResult
  onZoom: () => void
  /** Cierra la corrida y deja el mapa como al entrar, listo para una corrida nueva. */
  onClose: () => void
  /** Controles del radio de puntos de calor y estaciones (con la corrida completada). */
  radiusControls?: ReactNode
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
  radiusControls,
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
      {hasTrajectories && run.status === 'completed' && (
        <>
          <RunHotspotsSummary {...runHotspots} />
          {radiusControls}
        </>
      )}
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
