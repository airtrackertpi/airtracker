import type { FeatureCollection, LineString, Point } from 'geojson'

/** Colección GeoJSON con el bloque "metadata" que agrega la API. */
export type Collection<G extends Point | LineString, P, M> = FeatureCollection<G, P> & {
  metadata: M
}

export interface AppConfig {
  hysplit: {
    mode: string
    datasets: { code: string; label: string }[]
    max_duration_hours: number
    max_heights: number
    max_height_m: number
    coord_decimals: number
  }
  firms: {
    configured: boolean
    sources: string[]
    default_sources: string[]
    max_days: number
    max_area_deg2: number
  }
  sisaire: { mode: string }
  /** Radios (km) por defecto y límites para los puntos de calor y estaciones de una corrida. */
  run_buffers: { hotspots_km: number; stations_km: number; min_km: number; max_km: number }
  boundaries: { loaded: boolean }
  exports: { max_runs: number }
}

/** Municipio del DANE con su centroide (o un punto interior). */
export interface Municipality {
  dane_code: string
  name: string
  department: string | null
  type: string
  latitude: number
  longitude: number
}

export interface HotspotProperties {
  source: string
  acquired_at: string
  satellite: string
  instrument: string
  confidence: string
  brightness: number | null
  frp: number | null
  daynight: string
}

export interface HotspotMetadata {
  bbox: string
  start: string
  end: string
  sources: string[]
  count: number
  truncated: boolean
  downloaded_blocks: number
  cached_blocks: number
  warnings: string[]
  attribution: string
}

export type HotspotCollection = Collection<Point, HotspotProperties, HotspotMetadata>

/** Punto de calor cercano a una corrida: el mismo de la capa puntos_calor de la exportación. */
export interface RunHotspotProperties extends HotspotProperties {
  distance_km: number
}

export interface RunHotspotMetadata {
  run_id: number
  buffer_km: number
  window_start: string
  window_end: string
  /** Fuentes usadas: SP donde FIRMS ya lo publicó y NRT después. */
  sources: string[]
  count: number
  truncated: boolean
  error: string
  attribution: string
}

export type RunHotspotCollection = Collection<Point, RunHotspotProperties, RunHotspotMetadata>

export interface StationProperties {
  code: string
  name: string
  municipality: string
  municipality_code: string
  department: string
  status: string
  station_type: string
  variables: string
  network: string
  detail_url: string
  last_updated: string | null
  source: string
}

export interface StationMetadata {
  count: number
  is_example_data: boolean
  last_sync: string | null
  attribution: string
}

export type StationCollection = Collection<Point, StationProperties, StationMetadata>

/** Serie horaria de un contaminante: [inicio UTC, valor]. */
export interface MeasurementSeries {
  unit: string
  sources: string[]
  values: [string, number][]
}

export interface RunStationProperties {
  code: string
  name: string
  municipality: string
  department: string
  station_type: string
  variables: string
  network: string
  detail_url: string
  distance_km: number
  pollutants: string[]
  series: Record<string, MeasurementSeries>
}

export type MeasurementState = 'complete' | 'loading' | 'pending' | 'error'

export interface RunStationsMetadata {
  window_start: string
  window_end: string
  buffer_km: number
  status: MeasurementState
  missing_days: number
  error: string
  attribution: string
}

export type RunStationCollection = Collection<Point, RunStationProperties, RunStationsMetadata>

export type RunStatus = 'queued' | 'running' | 'completed' | 'failed'
export type Direction = 'forward' | 'backward'
/** archive: análisis de archivo (GDAS1). forecast: pronóstico (GFS); el resultado es un pronóstico. */
export type Meteorology = 'archive' | 'forecast'

export interface Run {
  id: number
  /** Municipio (y departamento) del origen según el DANE; null fuera de Colombia. */
  origin_place: string | null
  status: RunStatus
  status_display: string
  is_pending: boolean
  noaa_status: string
  error_message: string
  simulated: boolean
  latitude: number
  longitude: number
  start_time: string
  direction: Direction
  direction_display: string
  duration_hours: number
  heights_m: number[]
  dataset: string
  dataset_display: string
  meteorology: Meteorology
  run_type: string
  period_start: string
  period_end: string
  cache_key: string
  created_at: string
  submitted_at: string | null
  completed_at: string | null
  expires_at: string | null
}

export type RunOutcome = 'cache_hit' | 'in_progress' | 'created'

export interface RunRequestResponse {
  outcome: RunOutcome
  message: string
  run: Run
}

export interface RunRequest {
  latitude: number
  longitude: number
  start_date: string
  start_hour: number
  direction: Direction
  duration_hours: number
  heights_m: number[]
  dataset: string
}

/** Respuesta de la carga masiva: una corrida por fila del archivo. */
export interface RunBatchResponse {
  runs: Run[]
}

/** Error de una fila del archivo de carga masiva (el número de fila del Excel). */
export interface RunBatchRowError {
  row: number
  errors: Record<string, string[]>
}

/** Cuerpo del rechazo completo de un archivo de carga masiva. */
export interface RunBatchErrorResponse {
  detail: string
  rows: RunBatchRowError[]
}

/** Filtros del histórico (cadenas vacías: sin filtro). */
export interface RunHistoryQuery {
  start_from: string
  start_to: string
  direction: '' | 'forward' | 'backward'
  place: string
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface TrajectoryLineProperties {
  kind: 'trajectory'
  height_m: number
}

export interface TrajectoryNodeProperties {
  kind: 'node'
  height_m: number
  sequence: number
  timestamp: string
  age_hours: number
  altitude_m: number
  pressure_hpa: number | null
  /** Municipio y departamento (DANE) del nodo; null fuera de Colombia o sin límites cargados. */
  municipality: string | null
  department: string | null
  department_code: string | null
}

export interface DivisionRef {
  dane_code: string
  name: string
  department?: string | null
}

export interface TrajectorySummary {
  height_m: number
  distance_km: number
  altitude_min_m: number
  altitude_max_m: number
  points: number
  end: { timestamp: string; latitude: number; longitude: number; altitude_m: number }
  departments: DivisionRef[]
  municipalities: DivisionRef[]
}

/** Archivo meteorológico que HYSPLIT declara en su salida (encabezado del tdump). */
export interface MeteorologyFile {
  /** Nombre para mostrar: gdas1.feb25.w3, "… (o current7days)" o modelo e inicio. */
  label: string
  /** Archivo semanal GDAS1, si aplica. */
  name: string | null
  model: string
  start: string
  /** Nodos (de todas las alturas) calculados con este archivo. */
  nodes: number
  maybe_current7days: boolean
}

/** Atributos de salida calculados por el backend (sin análisis ni atribución). */
export interface RunSummary {
  boundaries_loaded: boolean
  origin_municipality: Municipality | null
  meteorology_files: MeteorologyFile[]
  trajectories: TrajectorySummary[]
  departments: DivisionRef[]
  municipalities: DivisionRef[]
}

export interface TrajectoryMetadata {
  run_id: number
  dataset: string
  meteorology: Meteorology
  direction: Direction
  simulated: boolean
  attribution: string
  summary: RunSummary
}

export type TrajectoryCollection = Collection<
  Point | LineString,
  TrajectoryLineProperties | TrajectoryNodeProperties,
  TrajectoryMetadata
>

export interface Quota {
  limit: number
  used: number
  remaining: number
  reserve: number
  reported_by_noaa: number | null
  can_submit: boolean
  simulated: boolean
  day_start: string
  resets_at: string
}
