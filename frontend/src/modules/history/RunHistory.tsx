import { useEffect, useMemo, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import type { Paginated, Quota, Run, RunHistoryQuery } from '@/api/types'
import { EMPTY_HISTORY_QUERY, runColor } from '@/config'
import { useRunsStore } from '@/modules/status/store'
import { ExportFormatLinks } from '@/modules/shared/ExportLinks'
import { formatColombia, formatUtc } from '@/utils/time'

/** Espera antes de buscar mientras se escribe el municipio. */
const PLACE_DEBOUNCE_MS = 400

function isQueryActive(query: RunHistoryQuery): boolean {
  return Object.values(query).some((value) => value !== '')
}

interface RunHistoryProps {
  page: Paginated<Run> | null
  error: string | null
  onSelect: (run: Run) => void
  /** Máximo de corridas en una exportación combinada (configuración del servidor). */
  maxExportRuns: number
  query: RunHistoryQuery
  onQueryChange: (query: RunHistoryQuery) => void
  /** Pide las siguientes corridas (se suman a las ya mostradas). */
  onLoadMore: () => void
  /** Radios elegidos para las exportaciones (hotspots_km y stations_km), sin el "?". */
  exportQuery: string
}

/** Corridas elegidas para exportar juntas, con los enlaces de descarga. */
function CombinedExport({
  ids,
  max,
  onClear,
  exportQuery,
}: {
  ids: number[]
  max: number
  onClear: () => void
  exportQuery: string
}) {
  if (ids.length === 0) {
    return (
      <p className="hint">
        Marque dos o más corridas completadas para exportarlas en un solo archivo (hasta {max}).
      </p>
    )
  }
  const query = `ids=${ids.join(',')}${exportQuery ? `&${exportQuery}` : ''}`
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
          <ExportFormatLinks href={(format) => `/api/runs/export/${format}/?${query}`} />
        </div>
      ) : (
        <p className="hint">Elija al menos una corrida más para exportarlas juntas.</p>
      )}
    </div>
  )
}

/** Filtros del histórico: fecha de inicio, dirección y municipio de origen. */
function HistoryFilters({
  query,
  onChange,
}: {
  query: RunHistoryQuery
  onChange: (query: RunHistoryQuery) => void
}) {
  const [place, setPlace] = useState(query.place)

  // El municipio se busca cuando se deja de escribir.
  useEffect(() => {
    if (place === query.place) return
    const timer = window.setTimeout(() => onChange({ ...query, place }), PLACE_DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [place, query, onChange])

  function clear() {
    setPlace('')
    onChange(EMPTY_HISTORY_QUERY)
  }

  return (
    <div className="history-filters" role="search" aria-label="Filtrar el histórico">
      <div className="field-row">
        <label>
          <span className="label-text">Inicio desde (UTC)</span>
          <input
            type="date"
            value={query.start_from}
            max={query.start_to || undefined}
            onChange={(event) => onChange({ ...query, start_from: event.target.value })}
          />
        </label>
        <label>
          <span className="label-text">Hasta</span>
          <input
            type="date"
            value={query.start_to}
            min={query.start_from || undefined}
            onChange={(event) => onChange({ ...query, start_to: event.target.value })}
          />
        </label>
      </div>
      <div className="field-row">
        <label>
          <span className="label-text">Dirección</span>
          <select
            value={query.direction}
            onChange={(event) =>
              onChange({ ...query, direction: event.target.value as RunHistoryQuery['direction'] })
            }
          >
            <option value="">Todas</option>
            <option value="backward">Retrotrayectoria</option>
            <option value="forward">Trayectoria</option>
          </select>
        </label>
        <label>
          <span className="label-text">Municipio de origen</span>
          <input
            type="search"
            value={place}
            placeholder="Ej.: bogota, boyaca"
            onChange={(event) => setPlace(event.target.value)}
          />
        </label>
      </div>
      {(isQueryActive(query) || place !== '') && (
        <button type="button" className="link-button" onClick={clear}>
          Quitar filtros
        </button>
      )}
    </div>
  )
}

function placeOf(run: Run): string {
  return run.origin_place ?? `${run.latitude.toFixed(2)}, ${run.longitude.toFixed(2)}`
}

export function RunHistory({
  page,
  error,
  onSelect,
  maxExportRuns,
  query,
  onQueryChange,
  onLoadMore,
  exportQuery,
}: RunHistoryProps) {
  // Las corridas abiertas y la activa vienen de la tienda global.
  const activeId = useRunsStore((state) => state.activeId)
  const runs = useRunsStore((state) => state.runs)
  const openIds = useRunsStore(
    useShallow((state) => state.runs.map((open) => open.run.id)),
  )
  /** Color de la corrida abierta con ese id; undefined si no está abierta. */
  const colorOf = useMemo(() => {
    const byId = new Map(runs.map((open) => [open.run.id, runColor(open.colorIndex)]))
    return (id: number) => byId.get(id)
  }, [runs])
  const [checked, setChecked] = useState<number[]>([])
  const filtered = isQueryActive(query)

  function toggle(id: number) {
    setChecked((current) =>
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id],
    )
  }

  let body
  if (error) {
    body = <p className="alert alert-error">{error}</p>
  } else if (!page) {
    body = <p className="hint">Cargando histórico…</p>
  } else if (page.count === 0) {
    body = (
      <p className="hint">
        {filtered ? 'Ninguna corrida coincide con los filtros.' : 'Aún no hay corridas.'}
      </p>
    )
  } else {
    // Solo corridas completadas y visibles en la lista.
    const completed = new Set(
      page.results.filter((r) => r.status === 'completed').map((r) => r.id),
    )
    const chosen = checked.filter((id) => completed.has(id))
    const full = chosen.length >= maxExportRuns
    body = (
      <>
        <p className="hint" aria-live="polite">
          {page.count} {page.count === 1 ? 'corrida' : 'corridas'}
          {filtered ? ' con estos filtros' : ' guardadas'}
          {page.count > page.results.length &&
            ` · se muestran las ${page.results.length} más recientes`}
          .
        </p>
        <ul className="run-list">
          {page.results.map((run) => {
            const open = openIds.includes(run.id)
            const color = colorOf(run.id)
            return (
              <li key={run.id} className={run.id === activeId ? 'selected' : undefined}>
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
                    {color && <span className="run-color" style={{ background: color }} aria-hidden="true" />}
                    #{run.id} · {run.direction === 'backward' ? 'Retrotrayectoria' : 'Trayectoria'} ·{' '}
                    {run.dataset} · {formatUtc(run.start_time)}
                  </span>
                  <small>
                    {placeOf(run)} · {run.heights_m.join('/')} m · {run.duration_hours} h ·{' '}
                    {run.status_display}
                    {run.meteorology === 'forecast' && ' · pronóstico'}
                    {run.simulated && ' · simulada'}
                  </small>
                </span>
                <button
                  type="button"
                  className="button-secondary"
                  disabled={open}
                  title={open ? 'La corrida ya está abierta' : undefined}
                  onClick={() => onSelect(run)}
                >
                  Abrir
                </button>
              </li>
            )
          })}
          {page.next && (
            <li className="run-list-more">
              <button type="button" className="button-secondary" onClick={onLoadMore}>
                Cargar más ({page.count - page.results.length} restantes)
              </button>
            </li>
          )}
        </ul>
        <CombinedExport
          ids={chosen}
          max={maxExportRuns}
          onClear={() => setChecked([])}
          exportQuery={exportQuery}
        />
      </>
    )
  }

  return (
    <>
      <HistoryFilters query={query} onChange={onQueryChange} />
      {body}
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
