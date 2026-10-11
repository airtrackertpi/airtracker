import type { Point } from 'geojson'
import L from 'leaflet'
import { GeoJSON } from 'react-leaflet'
import type { HotspotCollection, HotspotProperties } from '../api/types'
import { formatCoordinates, formatNumber, popupContent } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'
import { FIRMS_SOURCE_LABELS } from '../config'

const VIIRS_CONFIDENCE: Record<string, string> = { l: 'Baja', n: 'Nominal', h: 'Alta' }

function confidenceLabel(value: string): string {
  if (value in VIIRS_CONFIDENCE) return VIIRS_CONFIDENCE[value]
  return /^\d+$/.test(value) ? `${value} %` : value || 'Sin dato'
}

function hotspotPopup(p: HotspotProperties, latitude: number, longitude: number): HTMLElement {
  return popupContent('Foco de calor (FIRMS)', [
    ['Detección', formatUtc(p.acquired_at)],
    ['', formatColombia(p.acquired_at)],
    ['Fuente', FIRMS_SOURCE_LABELS[p.source] ?? p.source],
    ['Satélite', p.satellite || 'Sin dato'],
    ['Confianza', confidenceLabel(p.confidence)],
    ['Potencia radiativa', formatNumber(p.frp, 1, 'MW')],
    ['Temperatura de brillo', formatNumber(p.brightness, 1, 'K')],
    ['Día / noche', p.daynight === 'D' ? 'Día' : p.daynight === 'N' ? 'Noche' : 'Sin dato'],
    ['Coordenadas', formatCoordinates(latitude, longitude)],
  ])
}

interface HotspotLayerProps {
  data: HotspotCollection
  /** Cambia con cada consulta: GeoJSON de react-leaflet no se actualiza solo. */
  version: number
}

export function HotspotLayer({ data, version }: HotspotLayerProps) {
  return (
    <GeoJSON
      key={version}
      data={data}
      attribution="Focos de calor: NASA FIRMS"
      pointToLayer={(_feature, latlng) =>
        L.circleMarker(latlng, {
          radius: 4,
          color: '#7f2704',
          weight: 0.6,
          fillColor: '#f76707',
          fillOpacity: 0.85,
          // Un clic sobre el foco abre su ventana sin cambiar el origen.
          bubblingMouseEvents: false,
        })
      }
      onEachFeature={(feature, layer) => {
        const [longitude, latitude] = (feature.geometry as Point).coordinates
        layer.bindPopup(() =>
          hotspotPopup(feature.properties as HotspotProperties, latitude, longitude),
        )
      }}
    />
  )
}
