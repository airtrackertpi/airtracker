import { useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { RunStationCollection } from '../api/types'

/** Cada cuánto se revisa el avance mientras el backend descarga las mediciones. */
const POLL_MS = 5000

interface RunStationsState {
  runId: number | null
  data: RunStationCollection | null
  error: string | null
}

/**
 * Estaciones SISAIRE cercanas a una corrida completada, con sus mediciones.
 * La primera consulta pide al backend descargar lo que falte; mientras está
 * en curso ("loading") se vuelve a consultar.
 */
export function useRunStations(runId: number | null): Omit<RunStationsState, 'runId'> {
  const [state, setState] = useState<RunStationsState>({
    runId: null,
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
        const data = await api.runStations(id, controller.signal)
        setState({ runId: id, data, error: null })
        if (data.metadata.status === 'loading' || data.metadata.status === 'pending') {
          timer = window.setTimeout(tick, POLL_MS)
        }
      } catch (error) {
        if (isAbortError(error)) return
        setState((s) => ({
          runId: id,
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
  }, [runId])

  return state.runId === runId
    ? { data: state.data, error: state.error }
    : { data: null, error: null }
}
