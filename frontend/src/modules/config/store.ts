import { create } from 'zustand'
import { api } from '@/api/endpoints'
import { errorMessage, isAbortError } from '@/api/client'
import type { AppConfig } from '@/api/types'

/** Radios elegidos por el usuario (km) para puntos de calor y estaciones cercanas. */
export interface Radii {
  hotspotsKm: number
  stationsKm: number
}

interface ConfigState {
  /** Configuración del backend (datasets, límites, radios por defecto, fuentes). */
  config: AppConfig | null
  /** Error al cargar la configuración; se muestra en toda la interfaz. */
  error: string | null
  /** Radios elegidos; null: los de la configuración del backend. */
  radiiChoice: Radii | null
  /** Carga la configuración una sola vez al entrar a la aplicación. */
  load: () => void
  setRadii: (radii: Radii | null) => void
}

/**
 * Estado global de la configuración del backend y de los radios elegidos. Lo
 * consumen el formulario de corridas, el panel de puntos de calor, los controles
 * del radio de búsqueda y las exportaciones.
 */
export const useConfigStore = create<ConfigState>()((set, get) => ({
  config: null,
  error: null,
  radiiChoice: null,

  load: () => {
    // Ya cargada (o carga en curso): no se vuelve a pedir.
    if (get().config) return () => {}
    const controller = new AbortController()
    void api
      .config(controller.signal)
      .then((loaded) => set({ config: loaded, error: null }))
      .catch((error: unknown) => {
        if (!isAbortError(error)) set({ error: errorMessage(error) })
      })
    return () => controller.abort()
  },

  setRadii: (radiiChoice) => set({ radiiChoice }),
}))

/** La configuración del backend (null mientras carga o si falló). */
export function useConfig(): AppConfig | null {
  return useConfigStore((state) => state.config)
}

/**
 * Radios vigentes: los elegidos por el usuario, o los de la configuración del
 * backend mientras no haya elección.
 */
export function useRadii(): Radii | null {
  const config = useConfigStore((state) => state.config)
  const radiiChoice = useConfigStore((state) => state.radiiChoice)
  return (
    radiiChoice ??
    (config
      ? {
          hotspotsKm: config.run_buffers.hotspots_km,
          stationsKm: config.run_buffers.stations_km,
        }
      : null)
  )
}
