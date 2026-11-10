export interface Bounds {
  west: number
  south: number
  east: number
  north: number
}

export interface LatLng {
  lat: number
  lng: number
}

/** Recorta el área visible a los límites válidos de WGS 84. */
export function clampBounds(bounds: Bounds): Bounds {
  return {
    west: Math.max(-180, bounds.west),
    south: Math.max(-90, bounds.south),
    east: Math.min(180, bounds.east),
    north: Math.min(90, bounds.north),
  }
}

export function areaDeg2(bounds: Bounds): number {
  return (bounds.east - bounds.west) * (bounds.north - bounds.south)
}

/** Formato "oeste,sur,este,norte" que espera la API. */
export function bboxParam(bounds: Bounds): string {
  return [bounds.west, bounds.south, bounds.east, bounds.north].map((v) => v.toFixed(4)).join(',')
}

export type Axis = 'lat' | 'lng'

/** Hemisferios válidos por eje: N/S para latitud; E y W u O (oeste) para longitud. */
const HEMISPHERES: Record<Axis, Record<string, 1 | -1>> = {
  lat: { N: 1, S: -1 },
  lng: { E: 1, W: -1, O: -1 },
}

/**
 * Lee una coordenada en grados decimales (4,61 o -74.08) o en grados, minutos y
 * segundos (4°36'35" N, 74 4 54,5 O, -74:04:54). Acepta coma o punto decimal,
 * como se escriben en Colombia. Devuelve null si el texto no es válido para el eje.
 */
export function parseCoordinate(text: string, axis: Axis): number | null {
  let normalized = text
    .trim()
    .toUpperCase()
    .replace(/,/g, '.')
    .replace(/[º˚]/g, '°')
    .replace(/[′’‘´`]/g, "'")
    .replace(/[″”“]|''/g, '"')
  if (normalized === '') return null

  // Hemisferio al principio o al final (una letra).
  let hemisphere: 1 | -1 | null = null
  const letter = normalized.match(/^([A-Z])\s*|\s*([A-Z])$/)
  if (letter) {
    const code = letter[1] ?? letter[2]
    hemisphere = HEMISPHERES[axis][code] ?? null
    if (hemisphere === null) return null
    normalized = normalized.replace(letter[0], '').trim()
  }

  let sign = 1
  if (/^[-+]/.test(normalized)) {
    sign = normalized[0] === '-' ? -1 : 1
    normalized = normalized.slice(1).trim()
  }
  // Un signo negativo junto con un hemisferio es ambiguo (por ejemplo, -4 S).
  if (hemisphere !== null && sign === -1) return null

  const parts = normalized.split(/\s*[°'":\s]\s*/).filter((part) => part !== '')
  if (parts.length === 0 || parts.length > 3) return null
  if (!parts.every((part) => /^\d+(\.\d+)?$/.test(part))) return null
  // Solo la última parte puede tener decimales (4°36.5' sí; 4.5°30' no).
  if (parts.slice(0, -1).some((part) => part.includes('.'))) return null
  const [degrees, minutes = 0, seconds = 0] = parts.map(Number)
  if (minutes >= 60 || seconds >= 60) return null

  const value = (degrees + minutes / 60 + seconds / 3600) * sign * (hemisphere ?? 1)
  const limit = axis === 'lat' ? 90 : 180
  return Math.abs(value) <= limit ? value : null
}

/** Grados, minutos y segundos con hemisferio: 4°36'35,2" N, 74°4'54,0" O. */
export function formatDms(value: number, axis: Axis): string {
  const hemisphere = axis === 'lat' ? (value < 0 ? 'S' : 'N') : value < 0 ? 'O' : 'E'
  let totalTenths = Math.round(Math.abs(value) * 36000)
  const degrees = Math.floor(totalTenths / 36000)
  totalTenths -= degrees * 36000
  const minutes = Math.floor(totalTenths / 600)
  const seconds = (totalTenths - minutes * 600) / 10
  const secondsText = seconds.toLocaleString('es-CO', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })
  return `${degrees}°${minutes}'${secondsText}" ${hemisphere}`
}

/** Tamaño aproximado (en km) de una diferencia en el último decimal de latitud. */
export function precisionKm(decimals: number): string {
  const km = 111.32 / 10 ** decimals
  return km >= 1
    ? `${km.toLocaleString('es-CO', { maximumFractionDigits: 1 })} km`
    : `${Math.round(km * 1000)} m`
}
