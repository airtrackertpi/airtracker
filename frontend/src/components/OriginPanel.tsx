import { useId, useState, type FormEvent, type KeyboardEvent } from 'react'
import { placeLabel, type OriginPlace } from '../hooks/useOriginPlace'
import { parseCoordinate, precisionKm, type LatLng } from '../utils/geo'
import { formatCoordinates } from '../utils/popup'
import { HELP } from '../help'
import { InfoTip } from './InfoTip'
import { MunicipalitySearch } from './MunicipalitySearch'

type Tab = 'click' | 'municipality' | 'coordinates'

const TABS: { id: Tab; label: string }[] = [
  { id: 'click', label: 'Clic en mapa' },
  { id: 'municipality', label: 'Municipio' },
  { id: 'coordinates', label: 'Lat / Lon' },
]

interface CoordinateFormProps {
  initial: LatLng | null
  onSubmit: (origin: LatLng) => void
}

function CoordinateForm({ initial, onSubmit }: CoordinateFormProps) {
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
      onSubmit({ lat, lng })
    }
  }

  return (
    <form onSubmit={submit} noValidate>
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
      <p className="hint">Grados decimales en WGS 84; acepta coma o punto decimal.</p>
    </form>
  )
}

interface OriginPanelProps {
  origin: LatLng | null
  place: OriginPlace
  boundariesLoaded: boolean
  coordDecimals: number | null
  /** focus: centrar el mapa en el nuevo origen. */
  onPick: (origin: LatLng, focus: boolean) => void
}

export function OriginPanel({
  origin,
  place,
  boundariesLoaded,
  coordDecimals,
  onPick,
}: OriginPanelProps) {
  const [tab, setTab] = useState<Tab>('click')
  const baseId = useId()

  function handleTabKeys(event: KeyboardEvent<HTMLDivElement>) {
    const index = TABS.findIndex((item) => item.id === tab)
    const offset = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (offset === 0) return
    event.preventDefault()
    const next = TABS[(index + offset + TABS.length) % TABS.length]
    setTab(next.id)
    document.getElementById(`${baseId}-tab-${next.id}`)?.focus()
  }

  return (
    <>
      <div
        className="tabs"
        role="tablist"
        aria-label="Forma de elegir el origen"
        onKeyDown={handleTabKeys}
      >
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`${baseId}-tab-${item.id}`}
            aria-selected={tab === item.id}
            aria-controls={`${baseId}-panel`}
            tabIndex={tab === item.id ? 0 : -1}
            className={tab === item.id ? 'tab active' : 'tab'}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`${baseId}-panel`}
        aria-labelledby={`${baseId}-tab-${tab}`}
        className="tab-panel"
      >
        {tab === 'click' && <p className="hint">Haga clic sobre el mapa para fijar el origen.</p>}
        {tab === 'municipality' &&
          (boundariesLoaded ? (
            <MunicipalitySearch
              onSelect={(m) => onPick({ lat: m.latitude, lng: m.longitude }, true)}
            />
          ) : (
            <p className="notice">
              Los límites del DANE no están cargados en el servidor. Ejecute el comando
              load_dane_boundaries (ver data/README.md).
            </p>
          ))}
        {tab === 'coordinates' && (
          // La clave reinicia el formulario cuando el origen cambia por otra vía.
          <CoordinateForm
            key={origin ? `${origin.lat},${origin.lng}` : 'sin-origen'}
            initial={origin}
            onSubmit={(value) => onPick(value, true)}
          />
        )}
      </div>

      <div className="origin-summary" aria-live="polite">
        <span className="hint">Origen actual</span>
        {origin ? (
          <>
            <strong>{placeLabel(place)}</strong>
            <span className="hint">{formatCoordinates(origin.lat, origin.lng)}</span>
          </>
        ) : (
          <strong>Sin definir</strong>
        )}
      </div>

      {coordDecimals !== null && (
        <p className="hint">
          Para aprovechar la caché, las coordenadas se redondean a {coordDecimals} decimales (≈{' '}
          {precisionKm(coordDecimals)}) antes de calcular la trayectoria.{' '}
          <InfoTip label="caché de corridas">{HELP.cache}</InfoTip>
        </p>
      )}
    </>
  )
}
