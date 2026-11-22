import L from 'leaflet'
import { Marker, Popup, useMap } from 'react-leaflet'
import type { RunStationCollection, RunStationProperties } from '../api/types'
import { formatCoordinates, formatNumber } from '../utils/popup'

function isIndicative(stationType: string): boolean {
  return stationType.trim().toLowerCase() === 'indicativa'
}

/** Mismo rombo de la capa general, más grande y con borde oscuro; la elegida, con halo. */
const icons = new Map<string, L.DivIcon>()
function runStationIcon(stationType: string, selected: boolean): L.DivIcon {
  const kind = isIndicative(stationType) ? 'station-indicative' : 'station-fixed'
  const key = `${kind}-${selected}`
  let icon = icons.get(key)
  if (!icon) {
    icon = L.divIcon({
      className: `station-icon station-run ${kind}${selected ? ' station-selected' : ''}`,
      html: '<span class="station-diamond"></span>',
      iconSize: [24, 24],
    })
    icons.set(key, icon)
  }
  return icon
}

function measurementCounts(station: RunStationProperties): string {
  const counts = station.pollutants.map(
    (p) => `${p}: ${(station.series[p]?.values.length ?? 0).toLocaleString('es-CO')}`,
  )
  return counts.join(' · ') || 'No mide contaminantes criterio'
}

interface StationPopupProps {
  station: RunStationProperties
  latitude: number
  longitude: number
  loading: boolean
  onShowValues: () => void
}

function StationPopup({ station, latitude, longitude, loading, onShowValues }: StationPopupProps) {
  const map = useMap()
  return (
    <div className="popup">
      <div className="popup-title">{station.name}</div>
      <table>
        <tbody>
          <tr>
            <th>Código</th>
            <td>{station.code}</td>
          </tr>
          <tr>
            <th>Tipo</th>
            <td>{station.station_type || 'Sin dato'}</td>
          </tr>
          <tr>
            <th>Municipio</th>
            <td>
              {station.municipality || 'Sin dato'}
              {station.department && station.department !== station.municipality
                ? ` (${station.department})`
                : ''}
            </td>
          </tr>
          <tr>
            <th>Distancia a la trayectoria</th>
            <td>{formatNumber(station.distance_km, 1, 'km')}</td>
          </tr>
          <tr>
            <th>Mediciones horarias</th>
            <td>
              {measurementCounts(station)}
              {loading && ' (descargando…)'}
            </td>
          </tr>
          <tr>
            <th>Coordenadas</th>
            <td>{formatCoordinates(latitude, longitude)}</td>
          </tr>
        </tbody>
      </table>
      <div className="popup-actions">
        <button
          type="button"
          className="link-button"
          onClick={() => {
            map.closePopup()
            onShowValues()
          }}
        >
          Ver valores en la tabla
        </button>
        {station.detail_url.startsWith('https://') && (
          <a href={station.detail_url} target="_blank" rel="noopener noreferrer">
            Ficha técnica
          </a>
        )}
      </div>
      <div className="popup-note popup-note-neutral">
        Dentro del radio elegido. La cercanía es un criterio espacial; no implica relación causal.
      </div>
    </div>
  )
}

interface RunStationLayerProps {
  data: RunStationCollection
  selectedCode: string | null
  /** Abre los valores de la estación en la tabla de atributos. */
  onSelect: (code: string) => void
}

/**
 * Estaciones SISAIRE a menos del radio elegido de la corrida abierta (las mismas de la
 * tabla de atributos y la exportación). Se dibujan con marcadores de React para que las
 * ventanas muestren los conteos al día mientras se descargan las mediciones.
 */
export function RunStationLayer({ data, selectedCode, onSelect }: RunStationLayerProps) {
  const loading = data.metadata.status === 'loading' || data.metadata.status === 'pending'
  return (
    <>
      {data.features.map((feature) => {
        const station = feature.properties
        const [longitude, latitude] = feature.geometry.coordinates
        const selected = station.code === selectedCode
        return (
          <Marker
            key={station.code}
            position={[latitude, longitude]}
            icon={runStationIcon(station.station_type, selected)}
            title={`${station.name} (cercana a la corrida)`}
            // Encima de la capa general de estaciones; la elegida, encima de todas.
            zIndexOffset={selected ? 2000 : 1000}
            bubblingMouseEvents={false}
          >
            <Popup>
              <StationPopup
                station={station}
                latitude={latitude}
                longitude={longitude}
                loading={loading}
                onShowValues={() => onSelect(station.code)}
              />
            </Popup>
          </Marker>
        )
      })}
    </>
  )
}
