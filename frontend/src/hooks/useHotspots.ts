import { useEffect, useMemo, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { AppConfig, HotspotCollection } from '../api/types'
import { areaDeg2, bboxParam, type Bounds } from '../utils/geo'
import { todayUtc } from '../utils/time'

export interface HotspotFilters {
  start: string
  end: string
  sources: string[]
}

interface FetchState {
  data: HotspotCollection | null
  version: number
  loading: boolean
  error: string | null
}

export interface HotspotState extends FetchState {
  /** Motivo por el que no se consulta (área muy grande, fechas inválidas...). */
  notice: string | null
}

const DEBOUNCE_MS = 600

function days(start: string, end: string): number {
  return (Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86_400_000 + 1
}

function blockedReason(
  bounds: Bounds | null,
  filters: HotspotFilters,
  config: AppConfig | null,
): string | null {
  if (!config || !bounds) return null
  if (!config.firms.configured) {
    return 'FIRMS no está configurado: falta FIRMS_MAP_KEY en el archivo .env del servidor.'
  }
  if (filters.sources.length === 0) return 'Seleccione al menos una fuente.'
  if (!filters.start || !filters.end) return 'Indique el rango de fechas.'
  if (filters.start > filters.end) return 'La fecha inicial debe ser anterior o igual a la final.'
  if (filters.end > todayUtc()) return 'La fecha final no puede ser posterior a hoy (UTC).'
  if (days(filters.start, filters.end) > config.firms.max_days) {
    return `El rango máximo es de ${config.firms.max_days} días.`
  }
  const area = areaDeg2(bounds)
  if (area > config.firms.max_area_deg2) {
    return (
      `Acerque el mapa para ver puntos de calor: el área visible (${Math.round(area)} grados²) ` +
      `supera el máximo de ${config.firms.max_area_deg2} grados².`
    )
  }
  return null
}

/** Puntos de calor del área visible del mapa, consultados al moverlo o cambiar filtros. */
export function useHotspots(
  bounds: Bounds | null,
  filters: HotspotFilters,
  enabled: boolean,
  config: AppConfig | null,
): HotspotState {
  const [state, setState] = useState<FetchState>({
    data: null,
    version: 0,
    loading: false,
    error: null,
  })
  const notice = blockedReason(bounds, filters, config)
  const sourcesKey = filters.sources.join(',')
  const query = useMemo(
    () =>
      bounds && !notice
        ? { bbox: bboxParam(bounds), start: filters.start, end: filters.end, sources: sourcesKey }
        : null,
    [bounds, notice, filters.start, filters.end, sourcesKey],
  )

  useEffect(() => {
    if (!enabled || !config || !query) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      setState((s) => ({ ...s, loading: true, error: null }))
      api
        .hotspots({ ...query, sources: query.sources.split(',') }, controller.signal)
        .then((data) =>
          setState((s) => ({ data, version: s.version + 1, loading: false, error: null })),
        )
        .catch((error: unknown) => {
          if (isAbortError(error)) return
          setState((s) => ({ ...s, loading: false, error: errorMessage(error) }))
        })
    }, DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [enabled, config, query])

  return { ...state, notice }
}
