const formatOptions: Intl.DateTimeFormatOptions = {
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
}

const utcFormatter = new Intl.DateTimeFormat('es-CO', { ...formatOptions, timeZone: 'UTC' })
const colombiaFormatter = new Intl.DateTimeFormat('es-CO', {
  ...formatOptions,
  timeZone: 'America/Bogota',
})

function toDate(value: string | Date): Date {
  return value instanceof Date ? value : new Date(value)
}

/** Fecha y hora en UTC, como las usan HYSPLIT y FIRMS. */
export function formatUtc(value: string | Date): string {
  return `${utcFormatter.format(toDate(value))} UTC`
}

/** Fecha y hora de Colombia (UTC−5, sin horario de verano). */
export function formatColombia(value: string | Date): string {
  return `${colombiaFormatter.format(toDate(value))} hora Colombia`
}

/** Fecha de hoy en UTC (AAAA-MM-DD). */
export function todayUtc(): string {
  return new Date().toISOString().slice(0, 10)
}

/** Suma días a una fecha AAAA-MM-DD. */
export function shiftDate(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

export function utcDateTime(isoDate: string, hour: number): Date {
  return new Date(`${isoDate}T${String(hour).padStart(2, '0')}:00:00Z`)
}

/** Fecha AAAA-MM-DD (UTC) de un instante ISO. */
export function utcDateOf(value: string): string {
  return new Date(value).toISOString().slice(0, 10)
}
