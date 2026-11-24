import L, { type LayersControlEvent, type LeafletEvent, type LeafletMouseEvent, type Map as LeafletMap } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo, useRef } from 'react'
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
} from '@/api/types'
import { INITIAL_CENTER, INITIAL_ZOOM, OVERLAYS, TILE_ATTRIBUTION, TILE_URL } from '@/config'
import { HotspotLayer } from '@/modules/hotspots/layers/HotspotLayer'
import { OriginMarker } from '@/modules/map/layers/OriginMarker'
import { RunStationLayer } from '@/modules/stations/layers/RunStationLayer'
import { StationLayer } from '@/modules/stations/layers/StationLayer'
import { TrajectoryLayer } from '@/modules/map/layers/TrajectoryLayer'
import { clampBounds, type Bounds } from '@/utils/geo'
import { NO_FILTER, type NodeRef, type TrajectoryFilter } from '@/utils/trajectory'
import { useRunsStore, useTrajectoryDisplays, type TrajectoryDisplay } from '@/modules/status/store'
import { useMapStore, type FocusRequest } from '@/modules/map/store'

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

/** Eventos del mapa: escriben el origen, el área visible y las capas en la tienda. */
function MapEvents() {
  // Handlers estables: con getState() no capturan nada del render y Leaflet no
  // tiene que re-registrar los listeners en cada re-render.
  const handlers = useMemo(
    () => ({
      click: (event: LeafletMouseEvent) =>
        useMapStore
          .getState()
          .pickOrigin({ lat: event.latlng.lat, lng: event.latlng.wrap().lng }),
      moveend: (event: LeafletEvent) =>
        useMapStore.getState().setBounds(boundsOf(event.target as LeafletMap)),
      overlayadd: (event: LayersControlEvent) =>
        useMapStore.getState().toggleOverlay(event.name, true),
      overlayremove: (event: LayersControlEvent) =>
        useMapStore.getState().toggleOverlay(event.name, false),
    }),
    [],
  )
  const map = useMapEvents(handlers)

  useEffect(() => {
    useMapStore.getState().setBounds(boundsOf(map))
  }, [map])

  return null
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

interface MapViewProps {
  hotspots: Versioned<HotspotCollection> | null
  /** Puntos de calor cercanos a la corrida abierta, en sus horas (los de la exportación). */
  runHotspots: RunHotspotCollection | null
  stations: Versioned<StationCollection> | null
  /** Estaciones a menos del radio elegido de la corrida abierta (las de la tabla). */
  runStations: RunStationCollection | null
  /** Cambia cuando cambia el espacio del mapa (por ejemplo, al abrir el panel inferior). */
  layoutKey: string
}

/**
 * Encuadra la trayectoria de una corrida: cuando llega un objeto de trayectorias
 * nuevo (al abrir o calcular) y cuando el usuario pide "acercar" sobre una corrida
 * de la lista.
 */
function FitToTrajectory({
  items,
  fitRequest,
  activeId,
}: {
  items: TrajectoryDisplay[]
  fitRequest: number
  activeId: number | null
}) {
  const map = useMap()
  // La frescura se marca por identidad del objeto de datos: reabrir una corrida
  // cerrada vuelve a entregar un objeto nuevo y el mapa se centra en él otra vez.
  const seen = useRef(new WeakSet<object>())
  const lastFit = useRef('')
  useEffect(() => {
    function fitTo(item: TrajectoryDisplay) {
      const bounds = L.geoJSON(item.data).getBounds()
      if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 9 })
    }
    // Trayectoria nueva (corrida abierta, cálculo terminado o reabierta): se centra.
    const fresh = items.find((item) => !seen.current.has(item.data))
    for (const item of items) seen.current.add(item.data)
    if (fresh) {
      fitTo(fresh)
      lastFit.current = `load-${fresh.runId}`
      return
    }
    // "Acercar" de la lista de estado: se centra la corrida activa.
    if (fitRequest > 0 && activeId !== null) {
      const trigger = `zoom-${activeId}-${fitRequest}`
      const target = items.find((item) => item.runId === activeId)
      if (lastFit.current !== trigger && target) {
        fitTo(target)
        lastFit.current = trigger
      }
    }
  }, [map, items, fitRequest, activeId])
  return null
}

/** Capa de trayectoria de una corrida abierta: sus alturas y su filtro, no los de la activa. */
function TrajectoryForRun({
  item,
  selectedNode,
  onSelectNode,
  filter,
}: {
  item: TrajectoryDisplay
  selectedNode: NodeRef | null
  onSelectNode: (runId: number, node: NodeRef) => void
  filter: TrajectoryFilter
}) {
  const heights = useMemo(
    () =>
      [...item.data.metadata.summary.trajectories]
        .map((t) => t.height_m)
        .sort((a, b) => a - b),
    [item.data],
  )
  return (
    <TrajectoryLayer
      data={item.data}
      runIndex={item.colorIndex}
      heights={heights}
      version={item.runId}
      selectedNode={selectedNode}
      onSelectNode={(node) => onSelectNode(item.runId, node)}
      filter={filter}
    />
  )
}

export function MapView({
  hotspots,
  runHotspots,
  stations,
  runStations,
  layoutKey,
}: MapViewProps) {
  // Origen y encuadres vienen de la tienda global del mapa.
  const origin = useMapStore((state) => state.origin)
  const fitRequest = useMapStore((state) => state.fitRequest)
  const resetRequest = useMapStore((state) => state.resetRequest)
  const focus = useMapStore((state) => state.focus)
  // Las corridas abiertas, sus selecciones y sus filtros vienen de la tienda global.
  const trajectories = useTrajectoryDisplays()
  const activeRunId = useRunsStore((state) => state.activeId)
  const selectedNode = useRunsStore((state) =>
    activeRunId !== null ? state.nodeSelection[activeRunId] ?? null : null,
  )
  const selectedStation = useRunsStore((state) =>
    activeRunId !== null ? state.stationSelection[activeRunId] ?? null : null,
  )
  const trajectoryFilter = useRunsStore((state) =>
    activeRunId !== null ? state.filtersByRun[activeRunId] ?? NO_FILTER : NO_FILTER,
  )
  // Un punto de trayectoria de una corrida la activa, la deja seleccionada y abre
  // la tabla de atributos; una estación elegida en el mapa también la abre.
  const handleSelectNode = (runId: number, node: NodeRef) => {
    const store = useRunsStore.getState()
    store.activate(runId)
    store.selectNode(runId, node)
    store.setAttrOpen(runId, true)
  }
  const handleSelectStation = (code: string) => {
    const store = useRunsStore.getState()
    if (store.activeId === null) return
    store.selectStation(store.activeId, code)
    store.setAttrOpen(store.activeId, true)
  }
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
                onSelect={handleSelectStation}
              />
            )}
          </LayerGroup>
        </LayersControl.Overlay>
        <LayersControl.Overlay checked name={OVERLAYS.trajectories}>
          <LayerGroup>
            {trajectories.map((item) => (
              <TrajectoryForRun
                key={item.runId}
                item={item}
                // El filtro gobierna la corrida activa; las demás se ven completas.
                filter={item.runId === activeRunId ? trajectoryFilter : NO_FILTER}
                selectedNode={item.runId === activeRunId ? selectedNode : null}
                onSelectNode={handleSelectNode}
              />
            ))}
          </LayerGroup>
        </LayersControl.Overlay>
      </LayersControl>
      {origin && <OriginMarker origin={origin} />}
      {focus && <FlyTo key={focus.key} request={focus} />}
      <InvalidateSize layoutKey={layoutKey} />
      <ResetView request={resetRequest} />
      {trajectories.length > 0 && (
        <FitToTrajectory items={trajectories} fitRequest={fitRequest} activeId={activeRunId} />
      )}
      <MapEvents />
    </MapContainer>
  )
}
