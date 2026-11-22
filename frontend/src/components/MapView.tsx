import L, { type LayersControlEvent, type LeafletMouseEvent, type Map as LeafletMap } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect } from 'react'
import {
  LayerGroup,
  LayersControl,
  MapContainer,
  TileLayer,
  useMap,
  useMapEvents,
} from 'react-leaflet'
import type {
  HotspotCollection,
  RunHotspotCollection,
  RunStationCollection,
  StationCollection,
  TrajectoryCollection,
} from '../api/types'
import { INITIAL_CENTER, INITIAL_ZOOM, OVERLAYS, TILE_ATTRIBUTION, TILE_URL } from '../config'
import { HotspotLayer } from '../layers/HotspotLayer'
import { OriginMarker } from '../layers/OriginMarker'
import { RunStationLayer } from '../layers/RunStationLayer'
import { StationLayer } from '../layers/StationLayer'
import { TrajectoryLayer } from '../layers/TrajectoryLayer'
import { clampBounds, type Bounds, type LatLng } from '../utils/geo'
import type { NodeRef, TrajectoryFilter } from '../utils/trajectory'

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

/** Pedido de centrar el mapa; key cambia en cada pedido. */
export interface FocusRequest {
  lat: number
  lng: number
  zoom: number
  key: number
}

function FlyTo({ request }: { request: FocusRequest }) {
  const map = useMap()
  useEffect(() => {
    map.flyTo([request.lat, request.lng], Math.max(map.getZoom(), request.zoom), {
      duration: 0.8,
    })
  }, [map, request])
  return null
}

/** Recalcula el tamaño del mapa cuando cambia el espacio disponible. */
function InvalidateSize({ layoutKey }: { layoutKey: string }) {
  const map = useMap()
  useEffect(() => {
    const frame = window.requestAnimationFrame(() => map.invalidateSize())
    return () => window.cancelAnimationFrame(frame)
  }, [map, layoutKey])
  return null
}

/** Vuelve a la vista inicial del mapa cada vez que request aumenta. */
function ResetView({ request }: { request: number }) {
  const map = useMap()
  useEffect(() => {
    if (request > 0) map.setView(INITIAL_CENTER, INITIAL_ZOOM)
  }, [map, request])
  return null
}

/** Encuadra el mapa en la trayectoria cada vez que cambia trigger. */
function FitToTrajectory({ data, trigger }: { data: TrajectoryCollection; trigger: string }) {
  const map = useMap()
  useEffect(() => {
    const bounds = L.geoJSON(data).getBounds()
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 9 })
  }, [map, data, trigger])
  return null
}

interface MapViewProps extends MapEventsProps {
  origin: LatLng | null
  hotspots: Versioned<HotspotCollection> | null
  /** Puntos de calor cercanos a la corrida abierta, en sus horas (los de la exportación). */
  runHotspots: RunHotspotCollection | null
  stations: Versioned<StationCollection> | null
  /** Estaciones a menos del radio elegido de la corrida abierta (las de la tabla). */
  runStations: RunStationCollection | null
  selectedStation: string | null
  onSelectStation: (code: string) => void
  trajectories: Versioned<TrajectoryCollection> | null
  trajectoryHeights: number[]
  selectedNode: NodeRef | null
  onSelectNode: (node: NodeRef) => void
  trajectoryFilter: TrajectoryFilter
  /** Se incrementa para volver a encuadrar la trayectoria a pedido del usuario. */
  fitRequest: number
  /** Se incrementa para volver a la vista inicial (al cerrar una corrida). */
  resetView: number
  focus: FocusRequest | null
  /** Cambia cuando cambia el espacio del mapa (por ejemplo, al abrir el panel inferior). */
  layoutKey: string
}

export function MapView({
  origin,
  hotspots,
  runHotspots,
  stations,
  runStations,
  selectedStation,
  onSelectStation,
  trajectories,
  trajectoryHeights,
  selectedNode,
  onSelectNode,
  trajectoryFilter,
  fitRequest,
  resetView,
  focus,
  layoutKey,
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
        <LayersControl.Overlay checked name={OVERLAYS.runHotspots}>
          <LayerGroup>
            {runHotspots && (
              <HotspotLayer
                data={runHotspots}
                version={`run-${runHotspots.metadata.run_id}-${runHotspots.metadata.buffer_km}`}
                variant="run"
              />
            )}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name={OVERLAYS.stations}>
          <LayerGroup>
            {stations && <StationLayer data={stations.data} version={stations.version} />}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name={OVERLAYS.runStations}>
          <LayerGroup>
            {runStations && (
              <RunStationLayer
                data={runStations}
                selectedCode={selectedStation}
                onSelect={onSelectStation}
              />
            )}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name={OVERLAYS.trajectories}>
          <LayerGroup>
            {trajectories && (
              <TrajectoryLayer
                data={trajectories.data}
                heights={trajectoryHeights}
                version={trajectories.version}
                selectedNode={selectedNode}
                onSelectNode={onSelectNode}
                filter={trajectoryFilter}
              />
            )}
          </LayerGroup>
        </LayersControl.Overlay>
      </LayersControl>
      {origin && <OriginMarker origin={origin} />}
      {focus && <FlyTo key={focus.key} request={focus} />}
      <InvalidateSize layoutKey={layoutKey} />
      <ResetView request={resetView} />
      {trajectories && (
        <FitToTrajectory
          data={trajectories.data}
          trigger={`${trajectories.version}-${fitRequest}`}
        />
      )}
      <MapEvents
        onPickOrigin={onPickOrigin}
        onBoundsChange={onBoundsChange}
        onOverlayToggle={onOverlayToggle}
      />
    </MapContainer>
  )
}
