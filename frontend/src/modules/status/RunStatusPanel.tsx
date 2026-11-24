import type { ReactNode } from 'react'
import { FIRMS_SOURCE_LABELS, FORECAST_NOTICE, runColor } from '@/config'
import { HELP } from '@/help'
import type { RunHotspotsResult } from '@/modules/hotspots/hooks/useRunHotspots'
import { useRunsStore, useTrajectoryDisplays, type OpenRun } from './store'
import { CloseIcon } from '@/modules/shared/Sidebar/icons'
import { formatUtc } from '@/utils/time'
import { InfoTip } from '@/modules/shared/InfoTip'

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
  /** Error del seguimiento de la corrida activa. */
  error: string | null
  runHotspots: RunHotspotsResult
  /** Activa la corrida; si tiene trayectoria, además centra el mapa en ella. */
  onSelect: (runId: number) => void
  /** Cierra solo esa corrida; las demás siguen abiertas. */
  onClose: (runId: number) => void
  /** Controles del radio de puntos de calor y estaciones (con la corrida activa completada). */
  radiusControls?: ReactNode
}

/** Lista de corridas abiertas con seleccionar y cerrar por cada una. */
function RunList({
  runs,
  activeId,
  trajectoryIds,
  onSelect,
  onClose,
}: {
  runs: OpenRun[]
  activeId: number | null
  trajectoryIds: number[]
  onSelect: (runId: number) => void
  onClose: (runId: number) => void
}) {
  return (
    <ul className="run-open-list">
      {runs.map((open) => {
        const active = open.run.id === activeId
        return (
          <li key={open.run.id} className={active ? 'active' : undefined}>
            <span className="run-open-summary">
              <span className="run-color" style={{ background: runColor(open.colorIndex) }} aria-hidden="true" />
              <span className="run-open-text">
                <span>
                  #{open.run.id} · {open.run.direction === 'backward' ? 'Retrotrayectoria' : 'Trayectoria'} ·{' '}
                  {open.run.duration_hours} h
                </span>
                <small>
                  {open.run.status_display}
                  {open.run.meteorology === 'forecast' && ' · pronóstico'}
                  {open.run.simulated && ' · simulada'}
                </small>
              </span>
            </span>
            <span className="run-open-actions">
              <button
                type="button"
                className="button-secondary"
                disabled={active}
                title={
                  active
                    ? `La corrida #${open.run.id} ya está seleccionada`
                    : trajectoryIds.includes(open.run.id)
                      ? `Seleccionar la corrida #${open.run.id}: activa su estado y centra el mapa en su trayectoria`
                      : `Seleccionar la corrida #${open.run.id}: activa su estado; aún no tiene trayectoria que mostrar en el mapa`
                }
                onClick={() => onSelect(open.run.id)}
              >
                {active ? 'Seleccionada' : 'Seleccionar'}
              </button>
              <button
                type="button"
                className="icon-button icon-button-danger"
                aria-label={`Cerrar la corrida #${open.run.id}`}
                title={`Cerrar la corrida #${open.run.id}; las demás siguen abiertas`}
                onClick={() => onClose(open.run.id)}
              >
                <CloseIcon />
              </button>
            </span>
          </li>
        )
      })}
    </ul>
  )
}

export function RunStatusPanel({
  error,
  runHotspots,
  onSelect,
  onClose,
  radiusControls,
}: RunStatusPanelProps) {
  // Las corridas abiertas vienen de la tienda global, no de props.
  const runs = useRunsStore((state) => state.runs)
  const activeId = useRunsStore((state) => state.activeId)
  const trajectoryIds = useTrajectoryDisplays().map((item) => item.runId)
  const hasTrajectories = useRunsStore((state) =>
    activeId !== null ? state.trajectoryCache.has(activeId) : false,
  )
  const active = runs.find((open) => open.run.id === activeId) ?? null
  const run = active?.run ?? null
  const outcome = active?.outcome
  return (
    <>
      <RunList runs={runs} activeId={activeId} trajectoryIds={trajectoryIds} onSelect={onSelect} onClose={onClose} />
      {!run && <p className="hint">Ninguna corrida activa: elija una de la lista.</p>}
      {run && (
        <>
          {active?.message && (
            <p className={outcome === 'cache_hit' ? 'alert alert-success' : 'alert alert-info'}>
              {active.message}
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
        </>
      )}
    </>
  )
}
