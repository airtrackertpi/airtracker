const DEFAULT_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const DEFAULT_TILE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

/** Mapa base; en los servidores del IDEAM puede configurarse otro proveedor. */
export const TILE_URL = import.meta.env.VITE_TILE_URL || DEFAULT_TILE_URL
export const TILE_ATTRIBUTION = import.meta.env.VITE_TILE_ATTRIBUTION || DEFAULT_TILE_ATTRIBUTION

export const INITIAL_CENTER: [number, number] = [4.5, -74.0]
export const INITIAL_ZOOM = 6

/** Colores por altura, en el orden que usa HYSPLIT en sus gráficos (rojo, azul, verde). */
export const TRAJECTORY_COLORS = ['#c92a2a', '#1971c2', '#2b8a3e']

/** Color de una altura según su posición entre las alturas (ordenadas) de la corrida. */
export function trajectoryColor(heights: number[], height: number): string {
  const index = Math.max(0, heights.indexOf(height))
  return TRAJECTORY_COLORS[index % TRAJECTORY_COLORS.length]
}

/** Nombres de las capas en el control de capas. */
export const OVERLAYS = {
  hotspots: 'Focos de calor (FIRMS)',
  stations: 'Estaciones SISAIRE',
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
