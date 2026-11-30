import { apiFetch } from './client'
import type {
  AppConfig,
  HotspotCollection,
  Municipality,
  Paginated,
  Quota,
  Run,
  RunBatchResponse,
  RunRequest,
  RunHotspotCollection,
  RunHistoryQuery,
  RunRequestResponse,
  RunStationCollection,
  StationCollection,
  TrajectoryCollection,
} from './types'

export interface HotspotQuery {
  bbox: string
  start: string
  end: string
  sources: string[]
}

/** Enlace directo para descargar la plantilla de la carga masiva (sin fetch). */
export const RUN_TEMPLATE_URL = '/api/runs/upload/template/'

/** ?buffer_km= con el radio elegido; sin radio, el backend usa el de la configuración. */
function bufferQuery(bufferKm: number | null): string {
  return bufferKm === null ? '' : `?${new URLSearchParams({ buffer_km: String(bufferKm) })}`
}

export const api = {
  config: (signal?: AbortSignal) => apiFetch<AppConfig>('/config/', { signal }),

  hotspots: (query: HotspotQuery, signal?: AbortSignal) => {
    const params = new URLSearchParams({
      bbox: query.bbox,
      start: query.start,
      end: query.end,
      sources: query.sources.join(','),
    })
    return apiFetch<HotspotCollection>(`/hotspots/?${params}`, { signal })
  },

  stations: (signal?: AbortSignal) => apiFetch<StationCollection>('/stations/', { signal }),

  createRun: (request: RunRequest) =>
    apiFetch<RunRequestResponse>('/runs/', { method: 'POST', body: JSON.stringify(request) }),

  /** Carga masiva: un .xlsx con una corrida por fila. */
  uploadRuns: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return apiFetch<RunBatchResponse>('/runs/upload/', { method: 'POST', body: form })
  },

  run: (id: number, signal?: AbortSignal) => apiFetch<Run>(`/runs/${id}/`, { signal }),

  runs: (query: RunHistoryQuery & { page_size: number }, signal?: AbortSignal) => {
    const params = new URLSearchParams({ page_size: String(query.page_size) })
    for (const key of ['start_from', 'start_to', 'direction', 'place'] as const) {
      const value = query[key].trim()
      if (value) params.set(key, value)
    }
    return apiFetch<Paginated<Run>>(`/runs/?${params}`, { signal })
  },

  trajectories: (id: number, signal?: AbortSignal) =>
    apiFetch<TrajectoryCollection>(`/runs/${id}/trajectories/`, { signal }),

  runStations: (id: number, bufferKm: number | null, signal?: AbortSignal) =>
    apiFetch<RunStationCollection>(`/runs/${id}/stations/${bufferQuery(bufferKm)}`, { signal }),

  runHotspots: (id: number, bufferKm: number | null, signal?: AbortSignal) =>
    apiFetch<RunHotspotCollection>(`/runs/${id}/hotspots/${bufferQuery(bufferKm)}`, { signal }),

  quota: (signal?: AbortSignal) => apiFetch<Quota>('/hysplit/quota/', { signal }),

  searchMunicipalities: (query: string, signal?: AbortSignal) =>
    apiFetch<{ results: Municipality[] }>(
      `/municipalities/?${new URLSearchParams({ q: query })}`,
      { signal },
    ),

  municipalityAt: (lat: number, lng: number, signal?: AbortSignal) =>
    apiFetch<{ municipality: Municipality | null }>(
      `/municipalities/at/?${new URLSearchParams({ lat: String(lat), lon: String(lng) })}`,
      { signal },
    ),
}
