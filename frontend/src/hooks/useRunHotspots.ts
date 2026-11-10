import { useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { RunHotspotCollection } from '../api/types'

interface RunHotspotsState {
  runId: number | null
  data: RunHotspotCollection | null
  error: string | null
}

/**
 * Focos FIRMS cercanos a una corrida completada, en las horas de la corrida.
 * Son los mismos de la capa focos de la exportación; la primera consulta puede
 * tardar unos segundos porque el backend los descarga de FIRMS.
 */
export function useRunHotspots(runId: number | null): {
  data: RunHotspotCollection | null
  loading: boolean
  error: string | null
} {
  const [state, setState] = useState<RunHotspotsState>({ runId: null, data: null, error: null })

  useEffect(() => {
    if (runId === null) return
    const id = runId
    const controller = new AbortController()
    api
      .runHotspots(id, controller.signal)
      .then((data) => setState({ runId: id, data, error: null }))
      .catch((error: unknown) => {
        if (isAbortError(error)) return
        setState({ runId: id, data: null, error: errorMessage(error) })
      })
    return () => controller.abort()
  }, [runId])

  // Mientras no llegue la respuesta de esta corrida, está cargando.
  return state.runId === runId
    ? { data: state.data, loading: false, error: state.error }
    : { data: null, loading: runId !== null, error: null }
}
