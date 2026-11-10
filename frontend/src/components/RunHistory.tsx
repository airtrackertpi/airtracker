import { useState } from 'react'
import type { Paginated, Quota, Run } from '../api/types'
import { ExportFormatLinks } from './ExportLinks'
import { formatColombia, formatUtc } from '../utils/time'

interface RunHistoryProps {
  page: Paginated<Run> | null
  error: string | null
  selectedId: number | null
  onSelect: (run: Run) => void
  /** Máximo de corridas en una exportación combinada (configuración del servidor). */
  maxExportRuns: number
}

/** Corridas elegidas para exportar juntas, con los enlaces de descarga. */
function CombinedExport({
  ids,
  max,
  onClear,
}: {
  ids: number[]
  max: number
  onClear: () => void
}) {
  if (ids.length === 0) {
    return (
      <p className="hint">
        Marque dos o más corridas completadas para exportarlas en un solo archivo (hasta {max}).
      </p>
    )
  }
  const query = ids.join(',')
  return (
    <div className="combined-export" aria-live="polite">
      <p className="hint">
        <strong>{ids.length}</strong> {ids.length === 1 ? 'corrida elegida' : 'corridas elegidas'}{' '}
        (#{ids.join(', #')}).{' '}
        <button type="button" className="link-button" onClick={onClear}>
          Quitar selección
        </button>
      </p>
      {ids.length >= 2 ? (
        <div className="combined-export-links">
          <ExportFormatLinks href={(format) => `/api/runs/export/${format}/?ids=${query}`} />
        </div>
      ) : (
        <p className="hint">Elija al menos una corrida más para exportarlas juntas.</p>
      )}
    </div>
  )
}

export function RunHistory({ page, error, selectedId, onSelect, maxExportRuns }: RunHistoryProps) {
  const [checked, setChecked] = useState<number[]>([])
  if (error) return <p className="alert alert-error">{error}</p>
  if (!page) return <p className="hint">Cargando histórico…</p>
  if (page.count === 0) return <p className="hint">Aún no hay corridas.</p>

  // Solo corridas completadas y visibles en la página actual.
  const completed = new Set(page.results.filter((r) => r.status === 'completed').map((r) => r.id))
  const chosen = checked.filter((id) => completed.has(id))
  const full = chosen.length >= maxExportRuns

  function toggle(id: number) {
    setChecked((current) =>
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id],
    )
  }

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
            <input
              type="checkbox"
              className="run-check"
              aria-label={`Incluir la corrida #${run.id} en la exportación combinada`}
              title={
                run.status !== 'completed'
                  ? 'Solo se exportan corridas completadas'
                  : 'Incluir en la exportación combinada'
              }
              checked={chosen.includes(run.id)}
              disabled={run.status !== 'completed' || (full && !chosen.includes(run.id))}
              onChange={() => toggle(run.id)}
            />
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
      <CombinedExport ids={chosen} max={maxExportRuns} onClear={() => setChecked([])} />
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
