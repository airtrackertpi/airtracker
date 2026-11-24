import { create } from 'zustand'
import { OVERLAYS } from '@/config'
import type { Bounds, LatLng } from '@/utils/geo'

/** Pedido de centrar el mapa; key cambia en cada pedido. */
export interface FocusRequest {
  lat: number
  lng: number
  zoom: number
  key: number
}

interface MapState {
  /** Origen elegido (clic en el mapa, municipio o coordenadas). */
  origin: LatLng | null
  /** Límites visibles del mapa, para consultar los puntos de calor del área. */
  bounds: Bounds | null
  /** Capas activadas o desactivadas por el usuario en el control del mapa. */
  overlays: Record<string, boolean>
  /** Se incrementa para volver a encuadrar la trayectoria a pedido del usuario. */
  fitRequest: number
  /** Se incrementa para volver a la vista inicial (al cerrar la última corrida). */
  resetRequest: number
  /** Pedido de centrar el mapa (coordenadas escritas o municipio elegido). */
  focus: FocusRequest | null
  /** Cambia al resetear la vista, para que el origen y el formulario vuelvan a empezar. */
  formKey: number

  /** Fija el origen; con focusMap centra el mapa en él. */
  pickOrigin: (next: LatLng, focusMap?: boolean) => void
  setBounds: (bounds: Bounds) => void
  toggleOverlay: (name: string, active: boolean) => void
  /** Pide centrar el mapa en la trayectoria de la corrida activa. */
  requestFit: () => void
  /** Deja la vista como al entrar a la aplicación (al cerrar la última corrida). */
  resetAll: () => void
}

/**
 * Estado global del mapa: origen, área visible, capas y encuadres. Lo consumen el
 * mapa, el panel de origen, el formulario de corridas y la consulta de puntos de
 * calor del área visible.
 */
export const useMapStore = create<MapState>()((set) => ({
  origin: null,
  bounds: null,
  overlays: {
    [OVERLAYS.hotspots]: true,
    [OVERLAYS.stations]: true,
    [OVERLAYS.trajectories]: true,
  },
  fitRequest: 0,
  resetRequest: 0,
  focus: null,
  formKey: 0,

  pickOrigin: (next, focusMap = false) =>
    set((state) => ({
      ...state,
      origin: next,
      focus: focusMap
        ? { ...next, zoom: 9, key: (state.focus?.key ?? 0) + 1 }
        : state.focus,
    })),

  setBounds: (bounds) => set((state) => ({ ...state, bounds })),

  toggleOverlay: (name, active) =>
    set((state) => ({ ...state, overlays: { ...state.overlays, [name]: active } })),

  requestFit: () => set((state) => ({ ...state, fitRequest: state.fitRequest + 1 })),

  resetAll: () =>
    set((state) => ({
      ...state,
      origin: null,
      focus: null,
      formKey: state.formKey + 1,
      resetRequest: state.resetRequest + 1,
    })),
}))
