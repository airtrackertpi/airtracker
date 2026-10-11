import L from 'leaflet'
import { Marker, Tooltip } from 'react-leaflet'
import type { LatLng } from '../utils/geo'
import { formatCoordinates } from '../utils/popup'

const originIcon = L.divIcon({ className: 'origin-icon', iconSize: [22, 22] })

export function OriginMarker({ origin }: { origin: LatLng }) {
  return (
    <Marker position={[origin.lat, origin.lng]} icon={originIcon} keyboard={false}>
      <Tooltip direction="top" offset={[0, -10]}>
        Origen: {formatCoordinates(origin.lat, origin.lng)}
      </Tooltip>
    </Marker>
  )
}
