import { apiFetch } from './client'
import type {
  AppConfig,
  HotspotCollection,
  Municipality,
  Paginated,
  Quota,
  Run,
  RunRequest,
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

  run: (id: number, signal?: AbortSignal) => apiFetch<Run>(`/runs/${id}/`, { signal }),

  runs: (signal?: AbortSignal) => apiFetch<Paginated<Run>>('/runs/', { signal }),

  trajectories: (id: number, signal?: AbortSignal) =>
    apiFetch<TrajectoryCollection>(`/runs/${id}/trajectories/`, { signal }),

  runStations: (id: number, signal?: AbortSignal) =>
    apiFetch<RunStationCollection>(`/runs/${id}/stations/`, { signal }),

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
