import { useState, type FormEvent } from 'react'
import { ApiError, errorMessage } from '@/api/client'
import { api } from '@/api/endpoints'
import type { Direction, RunRequestResponse } from '@/api/types'
import { HELP } from '@/help'
import type { LatLng } from '@/utils/geo'
import { formatCoordinates } from '@/utils/popup'
import { formatColombia, shiftDate, todayUtc, utcDateTime } from '@/utils/time'
import { InfoTip } from '@/modules/shared/InfoTip'
import { useConfig } from '@/modules/config/store'

const HOURS = Array.from({ length: 24 }, (_, hour) => hour)

interface RunFormProps {
  origin: LatLng | null
  /** Municipio del origen, si se conoce. */
  originLabel: string | null
  onSubmitted: (response: RunRequestResponse) => void
}

export function RunForm({ origin, originLabel, onSubmitted }: RunFormProps) {
  // La configuración del backend viene de la tienda global.
  const config = useConfig()
  const [date, setDate] = useState(() => shiftDate(todayUtc(), -7))
  const [hour, setHour] = useState(12)
  const [direction, setDirection] = useState<Direction>('backward')
  const [duration, setDuration] = useState('48')
  const [heights, setHeights] = useState(['500', '1000', '1500'])
  const [dataset, setDataset] = useState('GDAS1')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})

  if (!config) return null
  const maxHeights = config.hysplit.max_heights

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!origin) return
    setSubmitting(true)
    setError(null)
    setFieldErrors({})
    try {
      const response = await api.createRun({
        latitude: origin.lat,
        longitude: origin.lng,
        start_date: date,
        start_hour: hour,
        direction,
        duration_hours: Number(duration),
        heights_m: heights.filter((h) => h.trim() !== '').map(Number),
        dataset,
      })
      onSubmitted(response)
    } catch (caught) {
      setError(errorMessage(caught))
      if (caught instanceof ApiError) setFieldErrors(caught.fieldErrors)
    } finally {
      setSubmitting(false)
    }
  }

  const fieldError = (name: string) =>
    fieldErrors[name] ? <p className="field-error">{fieldErrors[name]}</p> : null

  return (
    <form onSubmit={submit} noValidate>
      <p className="hint">
        Origen:{' '}
        {origin ? (
          <>
            <strong>{originLabel}</strong> · {formatCoordinates(origin.lat, origin.lng)}
          </>
        ) : (
          'seleccione un punto en el mapa o escriba sus coordenadas.'
        )}
      </p>
      {fieldError('latitude')}
      {fieldError('longitude')}

      <div className="field-row">
        <label>
          <span className="label-text">
            Fecha de inicio (UTC) <InfoTip label="fecha y hora de inicio">{HELP.startTime}</InfoTip>
          </span>
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        </label>
        <label>
          Hora (UTC)
          <select value={hour} onChange={(e) => setHour(Number(e.target.value))}>
            {HOURS.map((h) => (
              <option key={h} value={h}>
                {String(h).padStart(2, '0')}:00
              </option>
            ))}
          </select>
        </label>
      </div>
      {date && <p className="hint">Equivale a {formatColombia(utcDateTime(date, hour))}.</p>}
      {fieldError('start_date')}
      {fieldError('start_hour')}

      <fieldset className="radio-row">
        <legend>
          Dirección <InfoTip label="dirección">{HELP.direction}</InfoTip>
        </legend>
        <label>
          <input
            type="radio"
            name="direction"
            checked={direction === 'backward'}
            onChange={() => setDirection('backward')}
          />
          Retrotrayectoria (backward)
        </label>
        <label>
          <input
            type="radio"
            name="direction"
            checked={direction === 'forward'}
            onChange={() => setDirection('forward')}
          />
          Trayectoria (forward)
        </label>
      </fieldset>

      <div className="field-row">
        <label>
          <span className="label-text">
            Duración (h) <InfoTip label="duración">{HELP.duration}</InfoTip>
          </span>
          <input
            type="number"
            min={1}
            max={config.hysplit.max_duration_hours}
            value={duration}
            onChange={(e) => setDuration(e.target.value)}
          />
        </label>
        <label>
          <span className="label-text">
            Dataset <InfoTip label="dataset meteorológico">{HELP.dataset}</InfoTip>
          </span>
          <select value={dataset} onChange={(e) => setDataset(e.target.value)}>
            {config.hysplit.datasets.map((option) => (
              <option key={option.code} value={option.code}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {fieldError('duration_hours')}
      {fieldError('dataset')}
      <p className="hint">
        GDAS1 es un archivo histórico (desde diciembre de 2004) para fechas pasadas. GFS es un
        pronóstico, para fechas recientes o futuras.
      </p>

      <fieldset>
        <legend>
          Alturas iniciales (m sobre el terreno, hasta {maxHeights}){' '}
          <InfoTip label="alturas iniciales">{HELP.heights}</InfoTip>
        </legend>
        <div className="field-row">
          {heights.slice(0, maxHeights).map((value, index) => (
            <input
              key={index}
              type="number"
              min={1}
              max={config.hysplit.max_height_m}
              value={value}
              aria-label={`Altura ${index + 1}`}
              placeholder={index === 0 ? 'Obligatoria' : 'Opcional'}
              onChange={(e) =>
                setHeights((current) =>
                  current.map((item, i) => (i === index ? e.target.value : item)),
                )
              }
            />
          ))}
        </div>
      </fieldset>
      {fieldError('heights_m')}

      {error && (
        <p className="alert alert-error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="button-primary" disabled={!origin || submitting}>
        {submitting ? 'Enviando…' : 'Calcular trayectoria'}
      </button>
    </form>
  )
}
