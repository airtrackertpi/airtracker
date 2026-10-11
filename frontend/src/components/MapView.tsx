import type { LayersControlEvent, LeafletMouseEvent, Map as LeafletMap } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, type ReactNode } from 'react'
import { LayerGroup, LayersControl, MapContainer, TileLayer, useMapEvents } from 'react-leaflet'
import type { HotspotCollection, StationCollection } from '../api/types'
import { INITIAL_CENTER, INITIAL_ZOOM, OVERLAYS, TILE_ATTRIBUTION, TILE_URL } from '../config'
import { HotspotLayer } from '../layers/HotspotLayer'
import { OriginMarker } from '../layers/OriginMarker'
import { StationLayer } from '../layers/StationLayer'
import { clampBounds, type Bounds, type LatLng } from '../utils/geo'

export interface Versioned<T> {
  data: T
  version: number
}

function boundsOf(map: LeafletMap): Bounds {
  const b = map.getBounds()
  return clampBounds({
    west: b.getWest(),
    south: b.getSouth(),
    east: b.getEast(),
    north: b.getNorth(),
  })
}

interface MapEventsProps {
  onPickOrigin: (origin: LatLng) => void
  onBoundsChange: (bounds: Bounds) => void
  onOverlayToggle: (name: string, active: boolean) => void
}

function MapEvents({ onPickOrigin, onBoundsChange, onOverlayToggle }: MapEventsProps) {
  const map = useMapEvents({
    click: (event: LeafletMouseEvent) =>
      onPickOrigin({ lat: event.latlng.lat, lng: event.latlng.wrap().lng }),
    moveend: () => onBoundsChange(boundsOf(map)),
    overlayadd: (event: LayersControlEvent) => onOverlayToggle(event.name, true),
    overlayremove: (event: LayersControlEvent) => onOverlayToggle(event.name, false),
  })

  useEffect(() => {
    onBoundsChange(boundsOf(map))
  }, [map, onBoundsChange])

  return null
}

interface MapViewProps extends MapEventsProps {
  origin: LatLng | null
  hotspots: Versioned<HotspotCollection> | null
  stations: Versioned<StationCollection> | null
  children?: ReactNode
}

export function MapView({
  origin,
  hotspots,
  stations,
  children,
  onPickOrigin,
  onBoundsChange,
  onOverlayToggle,
}: MapViewProps) {
  return (
    <MapContainer center={INITIAL_CENTER} zoom={INITIAL_ZOOM} preferCanvas className="map">
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="OpenStreetMap">
          <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} />
        </LayersControl.BaseLayer>
        <LayersControl.Overlay checked name={OVERLAYS.hotspots}>
          <LayerGroup>
            {hotspots && <HotspotLayer data={hotspots.data} version={hotspots.version} />}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name={OVERLAYS.stations}>
          <LayerGroup>
            {stations && <StationLayer data={stations.data} version={stations.version} />}
          </LayerGroup>
        </LayersControl.Overlay>
        {children}
      </LayersControl>
      {origin && <OriginMarker origin={origin} />}
      <MapEvents
        onPickOrigin={onPickOrigin}
        onBoundsChange={onBoundsChange}
        onOverlayToggle={onOverlayToggle}
      />
    </MapContainer>
  )
}
