import type { Point } from 'geojson'
import L from 'leaflet'
import { GeoJSON } from 'react-leaflet'
import type { StationCollection, StationProperties } from '../api/types'
import { formatCoordinates, popupContent } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'

function isActive(status: string): boolean {
  return status.trim().toLowerCase() === 'activa'
}

function stationIcon(status: string): L.DivIcon {
  // Leaflet posiciona el ícono con transform; el rombo rota en un elemento interno.
  return L.divIcon({
    className: `station-icon ${isActive(status) ? 'station-active' : 'station-inactive'}`,
    html: '<span class="station-diamond"></span>',
    iconSize: [16, 16],
  })
}

function stationPopup(p: StationProperties, latitude: number, longitude: number): HTMLElement {
  const updated = p.last_updated
    ? `${formatUtc(p.last_updated)} (${formatColombia(p.last_updated)})`
    : 'Sin dato'
  const note = p.source === 'fixture' ? 'Dato de ejemplo: no corresponde a una estación real.' : ''
  return popupContent(
    p.name,
    [
      ['Código', p.code],
      ['Municipio', p.municipality || 'Sin dato'],
      ['Departamento', p.department || 'Sin dato'],
      ['Estado', p.status || 'Sin dato'],
      ['Última actualización', updated],
      ['Coordenadas', formatCoordinates(latitude, longitude)],
    ],
    note,
  )
}

interface StationLayerProps {
  data: StationCollection
  version: number
}

export function StationLayer({ data, version }: StationLayerProps) {
  return (
    <GeoJSON
      key={version}
      data={data}
      attribution="Estaciones: SISAIRE – IDEAM"
      pointToLayer={(feature, latlng) =>
        L.marker(latlng, {
          icon: stationIcon((feature.properties as StationProperties).status),
          title: (feature.properties as StationProperties).name,
        })
      }
      onEachFeature={(feature, layer) => {
        const [longitude, latitude] = (feature.geometry as Point).coordinates
        layer.bindPopup(() =>
          stationPopup(feature.properties as StationProperties, latitude, longitude),
        )
      }}
    />
  )
}
