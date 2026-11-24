import { useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '@/api/client'
import { api } from '@/api/endpoints'
import type { Run, TrajectoryCollection } from '@/api/types'
import { useRunsStore } from '../store'

/**
 * Cada cuánto se consulta el estado en el backend de Air Tracker. No consume
 * cuota de NOAA: es el backend quien consulta a NOAA, con esperas crecientes.
 */
const POLL_MS = 3000

interface TrackingState {
  /** Último estado conocido de cada corrida seguida. */
  runs: Record<number, Run>
  /** Trayectorias ya cargadas por corrida. */
  trajectories: Record<number, TrajectoryCollection>
  /** Error de consulta por corrida. */
  errors: Record<number, string>
}

const EMPTY: TrackingState = { runs: {}, trajectories: {}, errors: {} }

/**
 * Sigue el estado de varias corridas a la vez (todas las pendientes abiertas, más
 * la activa y las completadas sin trayectoria en caché) hasta que terminan y
 * entonces carga sus trayectorias. Cada corrida lleva su propio sondeo y sus
 * propios datos: cambiar la corrida activa no descarta lo conocido de las demás.
 */
export function useRunsTracking(runIds: number[]): TrackingState {
  const [state, setState] = useState<TrackingState>(EMPTY)

  useEffect(() => {
    const controllers = new Map<number, AbortController>()
    const timers = new Map<number, number>()

    function track(id: number) {
      const controller = new AbortController()
      controllers.set(id, controller)
      async function tick() {
        try {
          const run = await api.run(id, controller.signal)
          setState((s) => ({
            ...s,
            runs: { ...s.runs, [id]: run },
            errors: without(s.errors, id),
          }))
          if (run.is_pending) {
            timers.set(id, window.setTimeout(tick, POLL_MS))
          } else if (run.status === 'completed') {
            // El caché de la tienda decide: si ya tiene la trayectoria (o la pidieron
            // en un intento anterior exitoso) no se repite; si un intento se abortó
            // o falló, un rearranque o reintento lo vuelve a intentar.
            if (useRunsStore.getState().trajectoryCache.has(id)) return
            const trajectories = await api.trajectories(id, controller.signal)
            setState((s) => ({
              ...s,
              trajectories: { ...s.trajectories, [id]: trajectories },
            }))
          }
        } catch (error) {
          if (isAbortError(error)) return
          setState((s) => ({ ...s, errors: { ...s.errors, [id]: errorMessage(error) } }))
          timers.set(id, window.setTimeout(tick, POLL_MS * 2))
        }
      }
      void tick()
    }

    for (const id of runIds) track(id)
    return () => {
      for (const controller of controllers.values()) controller.abort()
      for (const timer of timers.values()) window.clearTimeout(timer)
    }
  }, [runIds])

  return state
}

function without(errors: Record<number, string>, id: number): Record<number, string> {
  if (!(id in errors)) return errors
  const next = { ...errors }
  delete next[id]
  return next
}
