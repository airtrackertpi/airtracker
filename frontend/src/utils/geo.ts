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

/** Acepta coma o punto decimal, como se escriben las coordenadas en Colombia. */
export function parseCoordinate(text: string): number | null {
  const normalized = text.trim().replace(',', '.')
  if (normalized === '' || !/^[-+]?\d+(\.\d+)?$/.test(normalized)) return null
  return Number(normalized)
}

/** Tamaño aproximado (en km) de una diferencia en el último decimal de latitud. */
export function precisionKm(decimals: number): string {
  const km = 111.32 / 10 ** decimals
  return km >= 1
    ? `${km.toLocaleString('es-CO', { maximumFractionDigits: 1 })} km`
    : `${Math.round(km * 1000)} m`
}
