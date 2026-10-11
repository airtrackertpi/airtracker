import { useCallback, useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { StationCollection } from '../api/types'

interface StationState {
  data: StationCollection | null
  version: number
  error: string | null
}

/** Estaciones SISAIRE de la última carga válida. */
export function useStations(): StationState & { reload: () => void } {
  const [state, setState] = useState<StationState>({ data: null, version: 0, error: null })
  const [request, setRequest] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    api
      .stations(controller.signal)
      .then((data) => setState((s) => ({ data, version: s.version + 1, error: null })))
      .catch((error: unknown) => {
        if (isAbortError(error)) return
        setState((s) => ({ ...s, error: errorMessage(error) }))
      })
    return () => controller.abort()
  }, [request])

  const reload = useCallback(() => setRequest((n) => n + 1), [])
  return { ...state, reload }
}
