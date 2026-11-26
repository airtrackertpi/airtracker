/** Error de la API con el mensaje para el usuario y, si aplica, los errores por campo. */
export class ApiError extends Error {
  readonly status: number
  readonly fieldErrors: Record<string, string>
  /** Cuerpo completo de la respuesta de error (para errores estructurados por vista). */
  readonly body: unknown

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}, body?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
    this.body = body
  }
}

function toMessage(value: unknown): string {
  if (Array.isArray(value)) return value.map(String).join(' ')
  return String(value)
}

function buildError(status: number, body: unknown): ApiError {
  if (body && typeof body === 'object') {
    const data = body as Record<string, unknown>
    if (typeof data.detail === 'string') return new ApiError(status, data.detail, {}, body)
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
  // Con FormData lo define el navegador (incluye el boundary del multipart).
  if (init.body && !(init.body instanceof FormData)) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, headers })
  } catch (error) {
    if (isAbortError(error)) throw error
    throw new ApiError(0, 'No fue posible conectar con el servidor de Air Tracker.')
  }

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) throw buildError(response.status, body)
  // Cuerpo vacío o no JSON con estado de éxito (por ejemplo, una conexión cortada
  // a mitad de respuesta): mejor fallar y reintentar que propagar un null que
  // envenena el estado de quien llama.
  if (body === null) throw new ApiError(response.status, 'La respuesta del servidor no es válida.')
  return body as T
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'Ocurrió un error inesperado.'
}
