import { useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'
import { api } from '../api/endpoints'
import type { Run, TrajectoryCollection } from '../api/types'

/**
 * Cada cuánto se consulta el estado en el backend de Air Tracker. No consume
 * cuota de NOAA: es el backend quien consulta a NOAA, con esperas crecientes.
 */
const POLL_MS = 3000

interface TrackingState {
  runId: number | null
  run: Run | null
  trajectories: TrajectoryCollection | null
  error: string | null
}

const EMPTY: TrackingState = { runId: null, run: null, trajectories: null, error: null }

/** Sigue el estado de una corrida hasta que termina y entonces carga sus trayectorias. */
export function useRunTracking(runId: number | null): Omit<TrackingState, 'runId'> {
  const [state, setState] = useState<TrackingState>(EMPTY)

  useEffect(() => {
    if (runId === null) return
    const id = runId
    const controller = new AbortController()
    let timer: number | undefined

    async function tick() {
      try {
        const run = await api.run(id, controller.signal)
        setState((s) => ({
          runId: id,
          run,
          trajectories: s.runId === id ? s.trajectories : null,
          error: null,
        }))
        if (run.is_pending) {
          timer = window.setTimeout(tick, POLL_MS)
        } else if (run.status === 'completed') {
          const trajectories = await api.trajectories(id, controller.signal)
          setState((s) => (s.runId === id ? { ...s, trajectories } : s))
        }
      } catch (error) {
        if (isAbortError(error)) return
        setState((s) => ({ ...(s.runId === id ? s : EMPTY), runId: id, error: errorMessage(error) }))
        timer = window.setTimeout(tick, POLL_MS * 2)
      }
    }

    void tick()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [runId])

  // Mientras llega la primera respuesta de otra corrida no se muestran datos viejos.
  const current = state.runId === runId ? state : EMPTY
  return { run: current.run, trajectories: current.trajectories, error: current.error }
}
