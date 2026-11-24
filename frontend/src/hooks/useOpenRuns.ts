import { useCallback, useState } from 'react'
import type { Run, RunOutcome } from '../api/types'
import { RUN_COLORS } from '../config'

/** Una corrida abierta, con el aviso con el que se abrió (cache, en curso, nueva). */
export interface OpenRun {
  run: Run
  outcome?: RunOutcome
  message?: string
  /**
   * Posición del color de la corrida en RUN_COLORS. Se fija al abrirla y no cambia
   * al cerrar otras, para que su trayectoria no cambie de color en el mapa.
   */
  colorIndex: number
}

interface OpenRunsState {
  runs: OpenRun[]
  activeId: number | null
}

/** Primer índice de color sin usar entre las corridas abiertas; pasado el ciclo, se reutiliza. */
function firstFreeColor(runs: OpenRun[]): number {
  const used = new Set(runs.map((open) => open.colorIndex))
  for (let index = 0; index < RUN_COLORS.length; index += 1) {
    if (!used.has(index)) return index
  }
  return runs.length
}

/**
 * Corridas abiertas a la vez, con una activa que gobierna la tabla de atributos y las
 * capas por corrida. Abrir agrega, no reemplaza; cerrar la activa deja ninguna activa.
 */
export function useOpenRuns() {
  const [state, setState] = useState<OpenRunsState>({ runs: [], activeId: null })

  const open = useCallback(
    (run: Run, extra?: { outcome?: RunOutcome; message?: string }) => {
      setState(({ runs }) => {
        // Ya abierta: se actualizan sus datos (y su aviso, si llega uno) y se activa.
        const next = runs.some((open) => open.run.id === run.id)
          ? runs.map((open) =>
              open.run.id === run.id
                ? {
                    ...open,
                    run,
                    outcome: extra?.outcome ?? open.outcome,
                    message: extra?.message ?? open.message,
                  }
                : open,
            )
          : [
              ...runs,
              {
                run,
                outcome: extra?.outcome,
                message: extra?.message,
                // Primer hueco libre de color; si no hay, la siguiente en ciclo.
                colorIndex: firstFreeColor(runs),
              },
            ]
        return { runs: next, activeId: run.id }
      })
    },
    [],
  )

  /** Datos nuevos de una corrida abierta (por ejemplo, del seguimiento de estado). */
  const update = useCallback((run: Run) => {
    setState(({ runs, activeId }) => {
      const existing = runs.find((open) => open.run.id === run.id)
      // Si no cambió nada visible no se reescribe la lista (evita renders en cada sondeo).
      if (
        existing &&
        existing.run.status === run.status &&
        existing.run.noaa_status === run.noaa_status &&
        existing.run.error_message === run.error_message &&
        existing.run.completed_at === run.completed_at
      )
        return { runs, activeId }
      return {
        runs: runs.map((open) => (open.run.id === run.id ? { ...open, run } : open)),
        activeId,
      }
    })
  }, [])

  const activate = useCallback((id: number) => {
    setState((current) => ({ ...current, activeId: id }))
  }, [])

  /** Cierra una corrida; si era la activa, ninguna queda activa hasta elegir otra. */
  const close = useCallback((id: number) => {
    setState(({ runs, activeId }) => ({
      runs: runs.filter((open) => open.run.id !== id),
      activeId: activeId === id ? null : activeId,
    }))
  }, [])

  const active = state.runs.find((open) => open.run.id === state.activeId) ?? null
  const isOpen = useCallback((id: number) => state.runs.some((open) => open.run.id === id), [state.runs])

  return {
    runs: state.runs,
    activeId: state.activeId,
    active,
    isOpen,
    open,
    update,
    activate,
    close,
  }
}

export type OpenRunsResult = ReturnType<typeof useOpenRuns>
