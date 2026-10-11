import { useEffect, useState } from 'react'
import { isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { Municipality } from '../api/types'
import type { LatLng } from '../utils/geo'

export type OriginPlace =
  | { status: 'none' }
  | { status: 'loading' }
  | { status: 'found'; municipality: Municipality }
  | { status: 'outside' }
  | { status: 'unavailable' }

interface PlaceState {
  key: string | null
  place: OriginPlace
}

function keyOf(origin: LatLng | null): string | null {
  return origin ? `${origin.lat},${origin.lng}` : null
}

/** Municipio del DANE donde está el origen (o si queda fuera de Colombia). */
export function useOriginPlace(origin: LatLng | null, boundariesLoaded: boolean): OriginPlace {
  const [state, setState] = useState<PlaceState>({ key: null, place: { status: 'none' } })
  const key = keyOf(origin)

  useEffect(() => {
    if (!origin || !boundariesLoaded) return
    const requestKey = keyOf(origin)
    const controller = new AbortController()
    api
      .municipalityAt(origin.lat, origin.lng, controller.signal)
      .then(({ municipality }) =>
        setState({
          key: requestKey,
          place: municipality ? { status: 'found', municipality } : { status: 'outside' },
        }),
      )
      .catch((error: unknown) => {
        if (!isAbortError(error)) setState({ key: requestKey, place: { status: 'unavailable' } })
      })
    return () => controller.abort()
  }, [origin, boundariesLoaded])

  if (!origin) return { status: 'none' }
  if (!boundariesLoaded) return { status: 'unavailable' }
  return state.key === key ? state.place : { status: 'loading' }
}

export function placeLabel(place: OriginPlace): string {
  switch (place.status) {
    case 'found':
      return place.municipality.department &&
        place.municipality.department !== place.municipality.name
        ? `${place.municipality.name} (${place.municipality.department})`
        : place.municipality.name
    case 'outside':
      return 'Fuera de Colombia'
    case 'loading':
      return 'Identificando municipio…'
    case 'unavailable':
      return 'Municipio no disponible'
    default:
      return 'Sin origen'
  }
}
