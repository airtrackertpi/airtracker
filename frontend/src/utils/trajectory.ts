import type { Point } from 'geojson'
import type { TrajectoryCollection, TrajectoryNodeProperties } from '../api/types'

/** Identifica un nodo dentro de una corrida. */
export interface NodeRef {
  height_m: number
  sequence: number
}

export interface TrajectoryNode extends NodeRef {
  timestamp: string
  age_hours: number
  altitude_m: number
  pressure_hpa: number | null
  lat: number
  lon: number
}

export function sameNode(a: NodeRef | null, b: NodeRef | null): boolean {
  return a !== null && b !== null && a.height_m === b.height_m && a.sequence === b.sequence
}

/**
 * Nodos de cada trayectoria en orden cronológico (de la hora más antigua a la
 * más reciente). En una retrotrayectoria el orden es el inverso de la secuencia,
 * que empieza en el origen.
 */
export function nodesByHeight(data: TrajectoryCollection): Map<number, TrajectoryNode[]> {
  const result = new Map<number, TrajectoryNode[]>()
  for (const feature of data.features) {
    if (feature.properties.kind !== 'node') continue
    const p = feature.properties as TrajectoryNodeProperties
    const [lon, lat] = (feature.geometry as Point).coordinates
    const node: TrajectoryNode = {
      height_m: p.height_m,
      sequence: p.sequence,
      timestamp: p.timestamp,
      age_hours: p.age_hours,
      altitude_m: p.altitude_m,
      pressure_hpa: p.pressure_hpa,
      lat,
      lon,
    }
    const list = result.get(p.height_m)
    if (list) list.push(node)
    else result.set(p.height_m, [node])
  }
  for (const list of result.values()) list.sort((a, b) => a.age_hours - b.age_hours)
  return result
}

const RAD = Math.PI / 180

function mercatorY(lat: number): number {
  return Math.log(Math.tan(Math.PI / 4 + (lat * RAD) / 2))
}

/**
 * Rumbo en pantalla (grados, en sentido horario desde el norte) del tramo de a
 * hacia b en la proyección del mapa (Web Mercator). Mercator conserva los
 * ángulos, así que el rumbo no depende del zoom.
 */
export function screenBearing(a: { lat: number; lon: number }, b: { lat: number; lon: number }) {
  let dLon = b.lon - a.lon
  if (dLon > 180) dLon -= 360
  if (dLon < -180) dLon += 360
  return Math.atan2(dLon * RAD, mercatorY(b.lat) - mercatorY(a.lat)) / RAD
}

export interface Arrow {
  lat: number
  lon: number
  /** Grados en sentido horario desde el norte. */
  bearing: number
}

/**
 * Flechas a lo largo de una trayectoria, apuntando en el sentido en que avanza
 * el aire con el tiempo (en una retrotrayectoria, hacia el origen). Se ubican en
 * la mitad de un tramo cada cierto número de nodos, para unas `target` flechas.
 */
export function trajectoryArrows(chronological: TrajectoryNode[], target = 8): Arrow[] {
  const segments = chronological.length - 1
  if (segments < 1) return []
  const step = Math.max(1, Math.round(segments / target))
  const arrows: Arrow[] = []
  for (let i = Math.floor(step / 2); i < segments; i += step) {
    const a = chronological[i]
    const b = chronological[i + 1]
    if (a.lat === b.lat && a.lon === b.lon) continue
    arrows.push({ lat: (a.lat + b.lat) / 2, lon: (a.lon + b.lon) / 2, bearing: screenBearing(a, b) })
  }
  return arrows
}
