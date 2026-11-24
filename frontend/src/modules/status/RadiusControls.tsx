import { HELP } from '@/help'
import { useConfig, useConfigStore, useRadii } from '@/modules/config/store'
import { InfoTip } from '@/modules/shared/InfoTip'

interface RadiusFieldProps {
  id: string
  label: string
  value: number
  min: number
  max: number
  updating: boolean
  onChange: (value: number) => void
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, Math.round(value)))
}

/** Deslizador y casilla numérica enlazados, en km enteros. */
function RadiusField({ id, label, value, min, max, updating, onChange }: RadiusFieldProps) {
  function handle(raw: string) {
    const parsed = Number(raw)
    if (raw.trim() !== '' && Number.isFinite(parsed)) onChange(clamp(parsed, min, max))
  }
  return (
    <div className="radius-field">
      <label htmlFor={`${id}-range`}>{label}</label>
      <div className="radius-inputs">
        <input
          id={`${id}-range`}
          type="range"
          min={min}
          max={max}
          step={1}
          value={value}
          onChange={(event) => handle(event.target.value)}
        />
        <input
          type="number"
          aria-label={`${label} en kilómetros`}
          min={min}
          max={max}
          step={1}
          value={value}
          onChange={(event) => handle(event.target.value)}
        />
        <span>km</span>
      </div>
      {updating && (
        <small className="hint" role="status">
          Actualizando…
        </small>
      )}
    </div>
  )
}

interface RadiusControlsProps {
  hotspotsUpdating: boolean
  stationsUpdating: boolean
}

/**
 * Radio de búsqueda alrededor de la trayectoria para los puntos de calor y las
 * estaciones SISAIRE. Cambia el mapa, la tabla de atributos y las exportaciones.
 * La configuración y los radios elegidos vienen de la tienda global.
 */
export function RadiusControls({
  hotspotsUpdating,
  stationsUpdating,
}: RadiusControlsProps) {
  const config = useConfig()
  const radii = useRadii()
  const setRadii = useConfigStore((state) => state.setRadii)
  if (!config || !radii) return null
  const { min_km: min, max_km: max, hotspots_km: hotspotsDefault, stations_km: stationsDefault } =
    config.run_buffers
  const isDefault = radii.hotspotsKm === hotspotsDefault && radii.stationsKm === stationsDefault
  return (
    <fieldset className="radius-controls">
      <legend>
        Radio de búsqueda <InfoTip label="radio de búsqueda">{HELP.radius}</InfoTip>
      </legend>
      <RadiusField
        id="radius-hotspots"
        label="Puntos de calor"
        value={radii.hotspotsKm}
        min={min}
        max={max}
        updating={hotspotsUpdating}
        onChange={(hotspotsKm) => setRadii({ ...radii, hotspotsKm })}
      />
      <RadiusField
        id="radius-stations"
        label="Estaciones SISAIRE"
        value={radii.stationsKm}
        min={min}
        max={max}
        updating={stationsUpdating}
        onChange={(stationsKm) => setRadii({ ...radii, stationsKm })}
      />
      {!isDefault && (
        <button
          type="button"
          className="link-button"
          onClick={() => setRadii(null)}
        >
          Volver a {hotspotsDefault === stationsDefault ? `${hotspotsDefault} km` : 'los valores por defecto'}
        </button>
      )}
    </fieldset>
  )
}
