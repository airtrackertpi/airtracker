import { FIRMS_SOURCE_LABELS } from '@/config'
import type { HotspotFilters, HotspotState } from '@/modules/hotspots/hooks/useHotspots'
import { todayUtc } from '@/utils/time'
import { HELP } from '@/help'
import { InfoTip } from '@/modules/shared/InfoTip'
import { useConfig } from '@/modules/config/store'

interface HotspotPanelProps {
  filters: HotspotFilters
  onChange: (filters: HotspotFilters) => void
  state: HotspotState
  enabled: boolean
  /** Corrida abierta: el filtro muestra su periodo y vuelve a los actuales al cerrarla. */
  runId?: number | null
}

function HotspotStatus({ state, enabled }: { state: HotspotState; enabled: boolean }) {
  if (!enabled) return <p className="hint">Capa desactivada en el control de capas.</p>
  if (state.notice) return <p className="notice">{state.notice}</p>
  if (state.error)
    return (
      <p className="alert alert-error" role="alert">
        {state.error}
      </p>
    )
  if (state.loading) return <p className="hint">Consultando FIRMS…</p>
  const metadata = state.data?.metadata
  if (!metadata) return null
  return (
    <>
      <p className="hint" aria-live="polite">
        {metadata.count.toLocaleString('es-CO')} puntos de calor en el área visible.
        {metadata.truncated && ' Se muestran solo los primeros resultados: reduzca el área o el rango.'}
      </p>
      {metadata.warnings.length > 0 && (
        <p className="notice">Algunas consultas a FIRMS fallaron: {metadata.warnings.join('; ')}</p>
      )}
    </>
  )
}

export function HotspotPanel({
  filters,
  onChange,
  state,
  enabled,
  runId = null,
}: HotspotPanelProps) {
  // La configuración del backend viene de la tienda global.
  const config = useConfig()
  const today = todayUtc()
  if (!config) return null

  function toggleSource(source: string, checked: boolean) {
    const sources = checked
      ? [...filters.sources, source]
      : filters.sources.filter((item) => item !== source)
    onChange({ ...filters, sources })
  }

  return (
    <>
      {runId !== null && (
        <p className="notice" role="note">
          Corrida #{runId} abierta: se muestran los puntos de calor de las fechas de la corrida,
          con las fuentes que tienen datos en esas fechas. Al cerrar la corrida vuelven los
          actuales.
        </p>
      )}
      <div className="field-row">
        <label>
          <span className="label-text">
            Desde (UTC) <InfoTip label="fechas de puntos de calor">{HELP.hotspotDates}</InfoTip>
          </span>
          <input
            type="date"
            value={filters.start}
            max={today}
            onChange={(e) => onChange({ ...filters, start: e.target.value })}
          />
        </label>
        <label>
          Hasta (UTC)
          <input
            type="date"
            value={filters.end}
            max={today}
            onChange={(e) => onChange({ ...filters, end: e.target.value })}
          />
        </label>
      </div>
      <fieldset className="checkbox-list">
        <legend>
          Fuentes <InfoTip label="fuentes FIRMS">{HELP.hotspotSources}</InfoTip>
        </legend>
        {config.firms.sources.map((source) => (
          <label key={source}>
            <input
              type="checkbox"
              checked={filters.sources.includes(source)}
              onChange={(e) => toggleSource(source, e.target.checked)}
            />
            {FIRMS_SOURCE_LABELS[source] ?? source}
          </label>
        ))}
      </fieldset>
      <p className="hint">
        Las fuentes NRT cubren el periodo reciente; para fechas antiguas use las fuentes SP.
        Datos: NASA FIRMS.
      </p>
      <HotspotStatus state={state} enabled={enabled} />
    </>
  )
}
