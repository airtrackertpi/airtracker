import { useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { RunHotspotCollection } from '../api/types'

interface RunHotspotsState {
  runId: number | null
  bufferKm: number | null
  data: RunHotspotCollection | null
  error: string | null
}

export interface RunHotspotsResult {
  data: RunHotspotCollection | null
  /** Aún no hay respuesta para esta corrida. */
  loading: boolean
  /** Hay datos de la corrida, pero de otro radio: se está consultando el nuevo. */
  refreshing: boolean
  error: string | null
}

/**
 * Puntos de calor FIRMS a menos de bufferKm de una corrida completada, en las horas
 * de la corrida. Son los mismos de la capa puntos_calor de la exportación con ese
 * radio; la primera consulta puede tardar unos segundos porque el backend los
 * descarga de FIRMS. Al cambiar el radio se conservan los datos anteriores hasta
 * que llegan los nuevos.
 */
export function useRunHotspots(runId: number | null, bufferKm: number | null): RunHotspotsResult {
  const [state, setState] = useState<RunHotspotsState>({
    runId: null,
    bufferKm: null,
    data: null,
    error: null,
  })

  useEffect(() => {
    if (runId === null) return
    const id = runId
    const controller = new AbortController()
    api
      .runHotspots(id, bufferKm, controller.signal)
      .then((data) => setState({ runId: id, bufferKm, data, error: null }))
      .catch((error: unknown) => {
        if (isAbortError(error)) return
        setState((s) => ({
          runId: id,
          bufferKm,
          data: s.runId === id ? s.data : null,
          error: errorMessage(error),
        }))
      })
    return () => controller.abort()
  }, [runId, bufferKm])

  if (state.runId !== runId) {
    return { data: null, loading: runId !== null, refreshing: false, error: null }
  }
  return {
    data: state.data,
    loading: false,
    refreshing: state.bufferKm !== bufferKm,
    error: state.error,
  }
}
