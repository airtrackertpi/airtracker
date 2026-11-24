import { useMemo } from 'react'
import { create } from 'zustand'
import type { Run, RunOutcome, TrajectoryCollection } from '@/api/types'
import { RUN_COLORS } from '@/config'
import type { HotspotFilters } from '@/modules/hotspots/hooks/useHotspots'
import type { NodeRef, TrajectoryFilter } from '@/utils/trajectory'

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

/** Trayectoria de una corrida abierta lista para dibujarse en el mapa. */
export interface TrajectoryDisplay {
  runId: number
  /** Posición del color de la corrida en RUN_COLORS. */
  colorIndex: number
  data: TrajectoryCollection
}

interface RunsState {
  /** Corridas abiertas, en el orden en que se abrieron. */
  runs: OpenRun[]
  /** Corrida activa: gobierna la tabla de atributos y las capas por corrida. */
  activeId: number | null
  /** Trayectorias ya cargadas de las corridas abiertas, por id. */
  trajectoryCache: Map<number, TrajectoryCollection>
  /** Nodo elegido en el mapa, el perfil o la tabla de puntos, por corrida. */
  nodeSelection: Record<number, NodeRef>
  /** Estación cuyos valores están abiertos en la tabla, por corrida. */
  stationSelection: Record<number, string>
  /** Filtros de trayectoria de cada corrida; se conservan al volver a ella. */
  filtersByRun: Record<number, TrajectoryFilter>
  /** Fechas y fuentes de puntos de calor elegidas, por corrida. */
  runFiltersByRun: Record<number, HotspotFilters>
  /** Decisión del usuario sobre el panel de atributos, por corrida. */
  attrOpenByRun: Record<number, boolean>

  /** Agrega una corrida (o actualiza la ya abierta) y la deja activa. */
  open: (run: Run, extra?: { outcome?: RunOutcome; message?: string }) => void
  /** Datos nuevos de una corrida abierta (por ejemplo, del seguimiento de estado). */
  update: (run: Run) => void
  activate: (id: number) => void
  /** Cierra una corrida con todo lo suyo; si era la activa, ninguna queda activa. */
  close: (id: number) => void
  /** Guarda en el caché las trayectorias que llegan del seguimiento. */
  rememberTrajectories: (trajectories: TrajectoryCollection) => void
  selectNode: (runId: number, node: NodeRef) => void
  selectStation: (runId: number, code: string | null) => void
  setFilter: (runId: number, filter: TrajectoryFilter) => void
  setRunFilters: (runId: number, filters: HotspotFilters) => void
  setAttrOpen: (runId: number, open: boolean) => void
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
 * Estado global de las corridas abiertas a la vez, con una activa. Abrir agrega, no
 * reemplaza; cerrar la activa deja ninguna activa. Lo consumen el estado de la
 * corrida, la tabla de atributos, el histórico y el mapa.
 */
export const useRunsStore = create<RunsState>()((set) => ({
  runs: [],
  activeId: null,
  trajectoryCache: new Map(),
  nodeSelection: {},
  stationSelection: {},
  filtersByRun: {},
  runFiltersByRun: {},
  attrOpenByRun: {},

  open: (run, extra) =>
    set((state) => {
      // Ya abierta: se actualizan sus datos (y su aviso, si llega uno) y se activa.
      const next = state.runs.some((open) => open.run.id === run.id)
        ? state.runs.map((open) =>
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
            ...state.runs,
            {
              run,
              outcome: extra?.outcome,
              message: extra?.message,
              colorIndex: firstFreeColor(state.runs),
            },
          ]
      return { ...state, runs: next, activeId: run.id }
    }),

  update: (run) =>
    set((state) => {
      const existing = state.runs.find((open) => open.run.id === run.id)
      // Corrida que no está abierta: nada que actualizar (llegará por open()).
      if (!existing) return state
      // Si no cambió nada visible no se reescribe la lista (evita renders en cada sondeo).
      if (
        existing.run.status === run.status &&
        existing.run.noaa_status === run.noaa_status &&
        existing.run.error_message === run.error_message &&
        existing.run.completed_at === run.completed_at
      )
        return state
      return {
        ...state,
        runs: state.runs.map((open) => (open.run.id === run.id ? { ...open, run } : open)),
      }
    }),

  activate: (id) => set((state) => ({ ...state, activeId: id })),

  close: (id) =>
    set((state) => {
      const runs = state.runs.filter((open) => open.run.id !== id)
      const trajectoryCache = new Map(state.trajectoryCache)
      trajectoryCache.delete(id)
      const withoutRun = <T,>(selection: Record<number, T>): Record<number, T> => {
        const next = { ...selection }
        delete next[id]
        return next
      }
      return {
        runs,
        trajectoryCache,
        // Si era la activa, ninguna queda activa hasta elegir otra.
        activeId: state.activeId === id ? null : state.activeId,
        nodeSelection: withoutRun(state.nodeSelection),
        stationSelection: withoutRun(state.stationSelection),
        filtersByRun: withoutRun(state.filtersByRun),
        runFiltersByRun: withoutRun(state.runFiltersByRun),
        attrOpenByRun: withoutRun(state.attrOpenByRun),
      }
    }),

  rememberTrajectories: (trajectories) =>
    set((state) => {
      const runId = trajectories.metadata.run_id
      if (state.trajectoryCache.get(runId) === trajectories) return state
      const trajectoryCache = new Map(state.trajectoryCache)
      trajectoryCache.set(runId, trajectories)
      return { ...state, trajectoryCache }
    }),

  selectNode: (runId, node) =>
    set((state) => ({ ...state, nodeSelection: { ...state.nodeSelection, [runId]: node } })),

  selectStation: (runId, code) =>
    set((state) => {
      const stationSelection = { ...state.stationSelection }
      if (code === null) delete stationSelection[runId]
      else stationSelection[runId] = code
      return { ...state, stationSelection }
    }),

  setFilter: (runId, filter) =>
    set((state) => ({ ...state, filtersByRun: { ...state.filtersByRun, [runId]: filter } })),

  setRunFilters: (runId, filters) =>
    set((state) => ({
      ...state,
      runFiltersByRun: { ...state.runFiltersByRun, [runId]: filters },
    })),

  setAttrOpen: (runId, open) =>
    set((state) => ({ ...state, attrOpenByRun: { ...state.attrOpenByRun, [runId]: open } })),
}))

/** La corrida activa (entrada completa, con aviso y color). */
export function useActiveRun(): OpenRun | null {
  return useRunsStore((state) => state.runs.find((open) => open.run.id === state.activeId) ?? null)
}

/**
 * Decide si la tabla de atributos está abierta para la corrida activa: la abre sola
 * cuando la corrida tiene trayectorias nuevas; después respeta lo que elija el
 * usuario, por corrida.
 */
export function useAttrOpen(): boolean {
  const activeId = useRunsStore((state) => state.activeId)
  return useRunsStore((state) => {
    const trajectories = activeId !== null ? state.trajectoryCache.get(activeId) : null
    return activeId !== null ? state.attrOpenByRun[activeId] ?? trajectories !== null : false
  })
}

/** Trayectorias listas para el mapa: una por cada corrida abierta con datos. */
export function useTrajectoryDisplays(): TrajectoryDisplay[] {
  // Se derivan con useMemo sobre las referencias estables de la tienda: el arreglo
  // solo cambia cuando entra, sale o se actualiza una trayectoria.
  const runs = useRunsStore((state) => state.runs)
  const trajectoryCache = useRunsStore((state) => state.trajectoryCache)
  return useMemo(
    () =>
      runs.flatMap((open) => {
        const data = trajectoryCache.get(open.run.id)
        return data ? [{ runId: open.run.id, colorIndex: open.colorIndex, data }] : []
      }),
    [runs, trajectoryCache],
  )
}
