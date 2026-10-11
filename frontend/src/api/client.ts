/** Error de la API con el mensaje para el usuario y, si aplica, los errores por campo. */
export class ApiError extends Error {
  readonly status: number
  readonly fieldErrors: Record<string, string>

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

function toMessage(value: unknown): string {
  if (Array.isArray(value)) return value.map(String).join(' ')
  return String(value)
}

function buildError(status: number, body: unknown): ApiError {
  if (body && typeof body === 'object') {
    const data = body as Record<string, unknown>
    if (typeof data.detail === 'string') return new ApiError(status, data.detail)
    const fieldErrors = Object.fromEntries(
      Object.entries(data).map(([field, value]) => [field, toMessage(value)]),
    )
    const general = fieldErrors.non_field_errors
    return new ApiError(status, general ?? 'Revise los datos ingresados.', fieldErrors)
  }
  return new ApiError(status, `El servidor respondió con un error (${status}).`)
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (init.body) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, headers })
  } catch (error) {
    if (isAbortError(error)) throw error
    throw new ApiError(0, 'No fue posible conectar con el servidor de Air Tracker.')
  }

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) throw buildError(response.status, body)
  return body as T
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'Ocurrió un error inesperado.'
}
