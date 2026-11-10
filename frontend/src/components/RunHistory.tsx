import type { Paginated, Quota, Run } from '../api/types'
import { formatColombia, formatUtc } from '../utils/time'

interface RunHistoryProps {
  page: Paginated<Run> | null
  error: string | null
  selectedId: number | null
  onSelect: (run: Run) => void
}

export function RunHistory({ page, error, selectedId, onSelect }: RunHistoryProps) {
  if (error) return <p className="alert alert-error">{error}</p>
  if (!page) return <p className="hint">Cargando histórico…</p>
  if (page.count === 0) return <p className="hint">Aún no hay corridas.</p>
  return (
    <>
      <p className="hint">
        {page.count} corridas guardadas
        {page.count > page.results.length && ` (se muestran las ${page.results.length} más recientes)`}
        .
      </p>
      <ul className="run-list">
        {page.results.map((run) => (
          <li key={run.id} className={run.id === selectedId ? 'selected' : undefined}>
            <span className="run-summary">
              <span>
                #{run.id} · {run.direction === 'backward' ? 'Retro' : 'Adelante'} ·{' '}
                {run.dataset} · {formatUtc(run.start_time)}
              </span>
              <small>
                {run.latitude.toFixed(2)}, {run.longitude.toFixed(2)} · {run.heights_m.join('/')} m
                · {run.duration_hours} h · {run.status_display}
                {run.meteorology === 'forecast' && ' · pronóstico'}
                {run.simulated && ' · simulada'}
              </small>
            </span>
            <button type="button" className="button-secondary" onClick={() => onSelect(run)}>
              Abrir
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

export function QuotaIndicator({ quota }: { quota: Quota | null }) {
  if (!quota) return null
  const percent = Math.min(100, Math.round((quota.used / Math.max(1, quota.limit)) * 100))
  return (
    <div className="quota">
      <p className="hint">
        Cuota diaria de NOAA: <strong>{quota.used}</strong> de {quota.limit} llamadas
        {quota.simulated && ' (simuladas)'}. Se reinicia el {formatColombia(quota.resets_at)}.
      </p>
      <div
        className="quota-bar"
        role="meter"
        aria-label="Uso de la cuota diaria de NOAA"
        aria-valuenow={quota.used}
        aria-valuemin={0}
        aria-valuemax={quota.limit}
      >
        <span style={{ width: `${percent}%` }} />
      </div>
      {!quota.can_submit && (
        <p className="notice">
          No queda cuota para corridas nuevas hoy. Las consultas ya resueltas siguen disponibles
          desde la caché.
        </p>
      )}
    </div>
  )
}
