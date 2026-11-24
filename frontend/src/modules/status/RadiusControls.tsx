import type { AppConfig } from '@/api/types'
import { HELP } from '@/help'
import { InfoTip } from '@/modules/shared/InfoTip'

export interface Radii {
  hotspotsKm: number
  stationsKm: number
}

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
  config: AppConfig
  radii: Radii
  onChange: (radii: Radii) => void
  hotspotsUpdating: boolean
  stationsUpdating: boolean
}

/**
 * Radio de búsqueda alrededor de la trayectoria para los puntos de calor y las
 * estaciones SISAIRE. Cambia el mapa, la tabla de atributos y las exportaciones.
 */
export function RadiusControls({
  config,
  radii,
  onChange,
  hotspotsUpdating,
  stationsUpdating,
}: RadiusControlsProps) {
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
        onChange={(hotspotsKm) => onChange({ ...radii, hotspotsKm })}
      />
      <RadiusField
        id="radius-stations"
        label="Estaciones SISAIRE"
        value={radii.stationsKm}
        min={min}
        max={max}
        updating={stationsUpdating}
        onChange={(stationsKm) => onChange({ ...radii, stationsKm })}
      />
      {!isDefault && (
        <button
          type="button"
          className="link-button"
          onClick={() => onChange({ hotspotsKm: hotspotsDefault, stationsKm: stationsDefault })}
        >
          Volver a {hotspotsDefault === stationsDefault ? `${hotspotsDefault} km` : 'los valores por defecto'}
        </button>
      )}
    </fieldset>
  )
}
