import { useCallback, useEffect, useState } from 'react'
import { errorMessage, isAbortError } from '../api/client'

interface ReloadableState<T> {
  data: T | null
  error: string | null
}

/** Carga un recurso de la API y permite volver a cargarlo bajo demanda. */
export function useReloadable<T>(
  load: (signal: AbortSignal) => Promise<T>,
): ReloadableState<T> & { reload: () => void } {
  const [state, setState] = useState<ReloadableState<T>>({ data: null, error: null })
  const [request, setRequest] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
      .then((data) => setState({ data, error: null }))
      .catch((error: unknown) => {
        if (isAbortError(error)) return
        setState((s) => ({ ...s, error: errorMessage(error) }))
      })
    return () => controller.abort()
  }, [load, request])

  const reload = useCallback(() => setRequest((n) => n + 1), [])
  return { ...state, reload }
}
