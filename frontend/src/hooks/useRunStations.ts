import { useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { RunStationCollection } from '../api/types'

/** Cada cuánto se revisa el avance mientras el backend descarga las mediciones. */
const POLL_MS = 5000

interface RunStationsState {
  runId: number | null
  bufferKm: number | null
  data: RunStationCollection | null
  error: string | null
}

export interface RunStationsResult {
  data: RunStationCollection | null
  error: string | null
  /** Hay datos de la corrida, pero de otro radio: se está consultando el nuevo. */
  refreshing: boolean
}

/**
 * Estaciones SISAIRE a menos de bufferKm de una corrida completada, con sus
 * mediciones. La primera consulta pide al backend descargar lo que falte; mientras
 * está en curso ("loading") se vuelve a consultar. Al cambiar el radio se conservan
 * los datos anteriores hasta que llegan los nuevos.
 */
export function useRunStations(runId: number | null, bufferKm: number | null): RunStationsResult {
  const [state, setState] = useState<RunStationsState>({
    runId: null,
    bufferKm: null,
    data: null,
    error: null,
  })

  useEffect(() => {
    if (runId === null) return
    const id = runId
    const controller = new AbortController()
    let timer: number | undefined

    async function tick() {
      try {
        const data = await api.runStations(id, bufferKm, controller.signal)
        setState({ runId: id, bufferKm, data, error: null })
        if (data.metadata.status === 'loading' || data.metadata.status === 'pending') {
          timer = window.setTimeout(tick, POLL_MS)
        }
      } catch (error) {
        if (isAbortError(error)) return
        setState((s) => ({
          runId: id,
          bufferKm,
          data: s.runId === id ? s.data : null,
          error: errorMessage(error),
        }))
      }
    }

    void tick()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [runId, bufferKm])

  if (state.runId !== runId) return { data: null, error: null, refreshing: false }
  return { data: state.data, error: state.error, refreshing: state.bufferKm !== bufferKm }
}
