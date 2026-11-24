import type { RunHistoryQuery } from '@/api/types'

const DEFAULT_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const DEFAULT_TILE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

/** Mapa base; en los servidores del IDEAM puede configurarse otro proveedor. */
export const TILE_URL = import.meta.env.VITE_TILE_URL || DEFAULT_TILE_URL
export const TILE_ATTRIBUTION = import.meta.env.VITE_TILE_ATTRIBUTION || DEFAULT_TILE_ATTRIBUTION

export const INITIAL_CENTER: [number, number] = [4.5, -74.0]
export const INITIAL_ZOOM = 6

/** Trazos por altura (continua, guiones, puntos), segunda codificación junto al tono. */
export const TRAJECTORY_DASHES: (string | undefined)[] = [undefined, '10 6', '2 6']

/**
 * Color base de cada corrida abierta, por orden de apertura. Se eligieron tonos
 * distinguibles entre sí y con el daltonismo (Open Colors), y de alto contraste
 * sobre el fondo oscuro del mapa. Dentro de cada corrida el tono (claro, medio,
 * oscuro) distingue la altura.
 */
export const RUN_COLORS = [
  ['#ff8787', '#fa5252', '#c92a2a'], // rojo
  ['#74c0fc', '#339af0', '#1864ab'], // azul
  ['#69db7c', '#40c057', '#2b8a3e'], // verde
  ['#d0bfff', '#9775fa', '#6741d9'], // violeta
  ['#ffc078', '#ff922b', '#e8590c'], // naranja
  ['#66d9e8', '#22b8cf', '#0c8599'], // turquesa
]

function heightIndex(heights: number[], height: number): number {
  return Math.max(0, heights.indexOf(height))
}

/** Color base de la corrida según su orden de apertura (para muestras de color). */
export function runColor(runIndex: number): string {
  return RUN_COLORS[runIndex % RUN_COLORS.length][1]
}

/**
 * Color de una trayectoria: el tono dentro del color de la corrida depende de la
 * altura (claro, medio, oscuro); el trazo (ver trajectoryDash) es otra codificación.
 */
export function trajectoryColor(runIndex: number, heights: number[], height: number): string {
  const tones = RUN_COLORS[runIndex % RUN_COLORS.length]
  return tones[heightIndex(heights, height) % tones.length]
}

/** Patrón de línea (stroke-dasharray) de una altura; undefined es línea continua. */
export function trajectoryDash(heights: number[], height: number): string | undefined {
  return TRAJECTORY_DASHES[heightIndex(heights, height) % TRAJECTORY_DASHES.length]
}

/** Aviso para corridas con meteorología de pronóstico (pedido del IDEAM). */
export const FORECAST_NOTICE =
  'Pronóstico: la trayectoria se calculó con meteorología de pronóstico (GFS). Es un ' +
  'pronóstico del modelo, no una observación.'

/** Nombres de las capas en el control de capas. */
export const OVERLAYS = {
  hotspots: 'Puntos de calor (FIRMS)',
  runHotspots: 'Puntos de calor cercanos a la corrida',
  stations: 'Estaciones SISAIRE',
  runStations: 'Estaciones cercanas a la corrida',
  trajectories: 'Trayectorias HYSPLIT',
} as const

export const FIRMS_SOURCE_LABELS: Record<string, string> = {
  VIIRS_SNPP_NRT: 'VIIRS S-NPP (NRT)',
  VIIRS_NOAA20_NRT: 'VIIRS NOAA-20 (NRT)',
  VIIRS_NOAA21_NRT: 'VIIRS NOAA-21 (NRT)',
  MODIS_NRT: 'MODIS (NRT)',
  VIIRS_SNPP_SP: 'VIIRS S-NPP (SP, histórico)',
  VIIRS_NOAA20_SP: 'VIIRS NOAA-20 (SP, histórico)',
  MODIS_SP: 'MODIS (SP, histórico)',
}

/**
 * Parámetros de exportación con los radios elegidos (puntos de calor y estaciones), para
 * que el archivo traiga lo mismo que se ve. Cadena vacía: radios por defecto del backend.
 */
export function radiusQuery(hotspotsKm: number | null, stationsKm: number | null): string {
  const params = new URLSearchParams()
  if (hotspotsKm !== null) params.set('hotspots_km', String(hotspotsKm))
  if (stationsKm !== null) params.set('stations_km', String(stationsKm))
  return params.toString()
}

/** Histórico sin filtros (cadenas vacías: sin filtro). */
export const EMPTY_HISTORY_QUERY: RunHistoryQuery = {
  start_from: '',
  start_to: '',
  direction: '',
  place: '',
}
