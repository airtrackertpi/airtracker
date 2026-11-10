import type { Point } from 'geojson'
import L from 'leaflet'
import { GeoJSON } from 'react-leaflet'
import type { StationCollection, StationProperties } from '../api/types'
import { formatCoordinates, popupContent, type PopupRow } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'

function isIndicative(stationType: string): boolean {
  return stationType.trim().toLowerCase() === 'indicativa'
}

function stationIcon(stationType: string): L.DivIcon {
  // Leaflet posiciona el ícono con transform; el rombo rota en un elemento interno.
  return L.divIcon({
    className: `station-icon ${isIndicative(stationType) ? 'station-indicative' : 'station-fixed'}`,
    html: '<span class="station-diamond"></span>',
    iconSize: [16, 16],
  })
}

function stationPopup(p: StationProperties, latitude: number, longitude: number): HTMLElement {
  const rows: PopupRow[] = [
    ['Código', p.code],
    ['Tipo', p.station_type || 'Sin dato'],
    ['Variables', p.variables || 'Sin dato'],
    ['Municipio', p.municipality || 'Sin dato'],
    ['Departamento', p.department || 'Sin dato'],
  ]
  if (p.network) rows.push(['Sistema de vigilancia', p.network])
  // La capa del IDEAM no informa estado ni fecha de actualización; solo se muestran si existen.
  if (p.status) rows.push(['Estado', p.status])
  if (p.last_updated) {
    rows.push([
      'Última actualización',
      `${formatUtc(p.last_updated)} (${formatColombia(p.last_updated)})`,
    ])
  }
  rows.push(['Coordenadas', formatCoordinates(latitude, longitude)])
  const note = p.source === 'fixture' ? 'Dato de ejemplo: no corresponde a una estación real.' : ''
  const link = p.detail_url ? { href: p.detail_url, label: 'Ficha técnica en SISAIRE' } : undefined
  return popupContent(p.name, rows, note, link)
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
          icon: stationIcon((feature.properties as StationProperties).station_type),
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
