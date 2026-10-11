import { useState, type FormEvent } from 'react'
import { parseCoordinate, precisionKm, type LatLng } from '../utils/geo'

interface LocationFormProps {
  initial: LatLng | null
  onChange: (origin: LatLng) => void
}

function LocationForm({ initial, onChange }: LocationFormProps) {
  const [latText, setLatText] = useState(initial ? initial.lat.toFixed(5) : '')
  const [lngText, setLngText] = useState(initial ? initial.lng.toFixed(5) : '')
  const [error, setError] = useState<string | null>(null)

  function submit(event: FormEvent) {
    event.preventDefault()
    const lat = parseCoordinate(latText)
    const lng = parseCoordinate(lngText)
    if (lat === null || lng === null) {
      setError('Escriba la latitud y la longitud en grados decimales (por ejemplo, 4,61 y -74,08).')
    } else if (lat < -90 || lat > 90) {
      setError('La latitud debe estar entre -90 y 90.')
    } else if (lng < -180 || lng > 180) {
      setError('La longitud debe estar entre -180 y 180.')
    } else {
      setError(null)
      onChange({ lat, lng })
    }
  }

  return (
    <form className="location-form" onSubmit={submit} noValidate>
      <div className="field-row">
        <label>
          Latitud
          <input
            inputMode="decimal"
            value={latText}
            onChange={(e) => setLatText(e.target.value)}
            placeholder="4,61"
          />
        </label>
        <label>
          Longitud
          <input
            inputMode="decimal"
            value={lngText}
            onChange={(e) => setLngText(e.target.value)}
            placeholder="-74,08"
          />
        </label>
        <button type="submit" className="button-secondary">
          Ubicar
        </button>
      </div>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
    </form>
  )
}

interface LocationPanelProps {
  origin: LatLng | null
  onChange: (origin: LatLng) => void
  coordDecimals: number | null
}

export function LocationPanel({ origin, onChange, coordDecimals }: LocationPanelProps) {
  return (
    <>
      <p className="hint">
        Haga clic en el mapa o escriba las coordenadas en grados decimales (WGS 84).
      </p>
      {/* La clave reinicia el formulario cuando el origen cambia desde el mapa. */}
      <LocationForm
        key={origin ? `${origin.lat},${origin.lng}` : 'sin-origen'}
        initial={origin}
        onChange={onChange}
      />
      {coordDecimals !== null && (
        <p className="hint">
          Para aprovechar la caché, las coordenadas se redondean a {coordDecimals} decimales
          (≈ {precisionKm(coordDecimals)}) antes de calcular la trayectoria.
        </p>
      )}
    </>
  )
}
