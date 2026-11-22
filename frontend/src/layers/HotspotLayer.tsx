import type { Point } from 'geojson'
import L from 'leaflet'
import { GeoJSON } from 'react-leaflet'
import type { HotspotCollection, HotspotProperties, RunHotspotCollection } from '../api/types'
import { formatCoordinates, formatNumber, popupContent, type PopupRow } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'
import { FIRMS_SOURCE_LABELS } from '../config'

const VIIRS_CONFIDENCE: Record<string, string> = { l: 'Baja', n: 'Nominal', h: 'Alta' }

function confidenceLabel(value: string): string {
  if (value in VIIRS_CONFIDENCE) return VIIRS_CONFIDENCE[value]
  return /^\d+$/.test(value) ? `${value} %` : value || 'Sin dato'
}

function hotspotPopup(
  p: HotspotProperties & { distance_km?: number },
  latitude: number,
  longitude: number,
): HTMLElement {
  const nearRun = p.distance_km !== undefined
  const title = nearRun ? 'Punto de calor cercano a la corrida (FIRMS)' : 'Punto de calor (FIRMS)'
  return popupContent(title, [
    ['Detección', formatUtc(p.acquired_at)],
    ['', formatColombia(p.acquired_at)],
    ['Fuente', FIRMS_SOURCE_LABELS[p.source] ?? p.source],
    ['Satélite', p.satellite || 'Sin dato'],
    ['Confianza', confidenceLabel(p.confidence)],
    ['Potencia radiativa', formatNumber(p.frp, 1, 'MW')],
    ['Temperatura de brillo', formatNumber(p.brightness, 1, 'K')],
    ['Día / noche', p.daynight === 'D' ? 'Día' : p.daynight === 'N' ? 'Noche' : 'Sin dato'],
    ['Coordenadas', formatCoordinates(latitude, longitude)],
    ...(nearRun
      ? ([['Distancia a la trayectoria', formatNumber(p.distance_km ?? null, 1, 'km')]] satisfies PopupRow[])
      : []),
  ])
}

/** Estilo del punto de calor: los cercanos a la corrida, más grandes y con borde oscuro. */
const STYLES = {
  map: { radius: 4, color: '#7f2704', weight: 0.6 },
  run: { radius: 6, color: '#1b1b1b', weight: 2 },
} as const

interface HotspotLayerProps {
  data: HotspotCollection | RunHotspotCollection
  /** Cambia con cada consulta: GeoJSON de react-leaflet no se actualiza solo. */
  version: number | string
  /** map: puntos de calor del área y las fechas del filtro; run: cercanos a la corrida. */
  variant?: keyof typeof STYLES
}

export function HotspotLayer({ data, version, variant = 'map' }: HotspotLayerProps) {
  const style = STYLES[variant]
  return (
    <GeoJSON
      key={version}
      data={data}
      attribution="Puntos de calor: NASA FIRMS"
      pointToLayer={(_feature, latlng) =>
        L.circleMarker(latlng, {
          ...style,
          fillColor: '#f76707',
          fillOpacity: 0.85,
          // Un clic sobre el punto de calor abre su ventana sin cambiar el origen.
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
