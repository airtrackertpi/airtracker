import type { Point } from 'geojson'
import L from 'leaflet'
import { GeoJSON } from 'react-leaflet'
import type { TrajectoryCollection, TrajectoryNodeProperties } from '../api/types'
import { trajectoryColor } from '../config'
import { formatCoordinates, formatNumber, popupContent } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'

function nodePopup(
  p: TrajectoryNodeProperties,
  latitude: number,
  longitude: number,
  simulated: boolean,
): HTMLElement {
  return popupContent(
    `Trayectoria a ${p.height_m.toLocaleString('es-CO')} m · nodo ${p.sequence}`,
    [
      ['Fecha y hora', formatUtc(p.timestamp)],
      ['', formatColombia(p.timestamp)],
      ['Horas desde el inicio', formatNumber(p.age_hours, 0, 'h')],
      ['Altitud', formatNumber(p.altitude_m, 0, 'm sobre el terreno')],
      ['Presión', formatNumber(p.pressure_hpa, 1, 'hPa')],
      ['Coordenadas', formatCoordinates(latitude, longitude)],
    ],
    simulated ? 'Trayectoria simulada: no proviene de un cálculo de HYSPLIT.' : undefined,
  )
}

interface TrajectoryLayerProps {
  data: TrajectoryCollection
  heights: number[]
  version: number
}

export function TrajectoryLayer({ data, heights, version }: TrajectoryLayerProps) {
  const simulated = data.metadata.simulated
  return (
    <GeoJSON
      key={version}
      data={data}
      attribution={data.metadata.attribution}
      style={(feature) => {
        const color = trajectoryColor(heights, feature?.properties.height_m)
        if (feature?.properties.kind === 'node') {
          return { color: '#fff', weight: 1, fillColor: color, fillOpacity: 1 }
        }
        // Un clic sobre la línea no cambia el origen.
        return { color, weight: 3, opacity: 0.9, bubblingMouseEvents: false }
      }}
      pointToLayer={(_feature, latlng) =>
        L.circleMarker(latlng, { radius: 4, bubblingMouseEvents: false })
      }
      onEachFeature={(feature, layer) => {
        const properties = feature.properties as
          | TrajectoryNodeProperties
          | { kind: 'trajectory'; height_m: number }
        if (properties.kind === 'node') {
          const [longitude, latitude] = (feature.geometry as Point).coordinates
          layer.bindPopup(() => nodePopup(properties, latitude, longitude, simulated))
        } else {
          layer.bindTooltip(`Trayectoria a ${properties.height_m.toLocaleString('es-CO')} m`, {
            sticky: true,
          })
        }
      }}
    />
  )
}
