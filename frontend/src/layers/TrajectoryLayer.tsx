import type { Point } from 'geojson'
import L from 'leaflet'
import { useEffect, useMemo, useRef } from 'react'
import { CircleMarker, GeoJSON, Marker, useMap } from 'react-leaflet'
import type { TrajectoryCollection, TrajectoryNodeProperties } from '../api/types'
import { trajectoryColor, trajectoryDash } from '../config'
import { formatCoordinates, formatNumber, popupContent } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'
import {
  filtersNodes,
  heightVisible,
  nodeMatches,
  nodesByHeight,
  trajectoryArrows,
  type NodeRef,
  type TrajectoryFilter,
} from '../utils/trajectory'

const SIMULATED_NOTE = 'Trayectoria simulada: no proviene de un cálculo de HYSPLIT.'
const FORECAST_NOTE = 'Pronóstico (meteorología GFS): no es una observación.'

function nodePopup(
  p: TrajectoryNodeProperties,
  latitude: number,
  longitude: number,
  notes: string[],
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
    notes.length ? notes.join(' ') : undefined,
  )
}

/** Flecha que apunta al norte; se rota con el rumbo del tramo. Los colores son constantes. */
function arrowIcon(color: string, bearing: number): L.DivIcon {
  return L.divIcon({
    className: 'trajectory-arrow',
    iconSize: [16, 16],
    iconAnchor: [8, 8],
    html:
      `<svg viewBox="0 0 16 16" width="16" height="16" style="transform: rotate(${bearing.toFixed(1)}deg)" aria-hidden="true">` +
      `<path d="M8 1.5 L13.5 13.5 L8 10.5 L2.5 13.5 Z" fill="${color}" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/>` +
      '</svg>',
  })
}

/** Resalta el nodo elegido y, si quedó fuera de la vista, mueve el mapa hacia él. */
function SelectedNode({ lat, lon, color }: { lat: number; lon: number; color: string }) {
  const map = useMap()
  useEffect(() => {
    if (!map.getBounds().contains([lat, lon])) map.panTo([lat, lon])
  }, [map, lat, lon])
  return (
    <CircleMarker
      center={[lat, lon]}
      radius={8}
      interactive={false}
      pathOptions={{ color: '#fff', weight: 3, fillColor: color, fillOpacity: 1 }}
    />
  )
}

interface TrajectoryLayerProps {
  data: TrajectoryCollection
  /** Posición del color de esta corrida en RUN_COLORS (el tono dentro del color es por altura). */
  runIndex: number
  heights: number[]
  version: number
  selectedNode: NodeRef | null
  onSelectNode: (node: NodeRef) => void
  filter: TrajectoryFilter
}

export function TrajectoryLayer({
  data,
  runIndex,
  heights,
  version,
  selectedNode,
  onSelectNode,
  filter,
}: TrajectoryLayerProps) {
  const { simulated, meteorology } = data.metadata
  const notes = [
    ...(meteorology === 'forecast' ? [FORECAST_NOTE] : []),
    ...(simulated ? [SIMULATED_NOTE] : []),
  ]
  // GeoJSON registra los eventos una sola vez por versión: se usa la función más reciente.
  const onSelectRef = useRef(onSelectNode)
  useEffect(() => {
    onSelectRef.current = onSelectNode
  }, [onSelectNode])

  const nodes = useMemo(() => nodesByHeight(data), [data])
  const arrows = useMemo(
    () =>
      [...nodes.entries()]
        .filter(([height]) => heightVisible(filter, height))
        .flatMap(([height, list]) =>
          trajectoryArrows(list).map((arrow, index) => ({
            ...arrow,
            key: `${height}-${index}`,
            icon: arrowIcon(trajectoryColor(runIndex, heights, height), arrow.bearing),
          })),
        ),
    [nodes, heights, filter, runIndex],
  )
  // GeoJSON aplica filter y style al crearse: la clave cambia con el filtro.
  const filterKey = `${runIndex}-${JSON.stringify(filter)}`
  const partial = filtersNodes(filter)
  const selected = selectedNode
    ? nodes.get(selectedNode.height_m)?.find((n) => n.sequence === selectedNode.sequence)
    : undefined

  return (
    <>
      <GeoJSON
        key={`${version}-${filterKey}`}
        data={data}
        attribution={data.metadata.attribution}
        filter={(feature) =>
          feature.properties.kind === 'node'
            ? nodeMatches(filter, feature.properties as TrajectoryNodeProperties)
            : heightVisible(filter, feature.properties.height_m)
        }
        style={(feature) => {
          const height = feature?.properties.height_m
          const color = trajectoryColor(runIndex, heights, height)
          if (feature?.properties.kind === 'node') {
            return { color: '#fff', weight: 1, fillColor: color, fillOpacity: 1 }
          }
          // Un clic sobre la línea no cambia el origen.
          return {
            color,
            weight: 3,
            // Con filtros por departamento u horas, la línea queda de fondo como referencia.
            opacity: partial ? 0.35 : 0.9,
            dashArray: trajectoryDash(heights, height),
            bubblingMouseEvents: false,
          }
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
            layer.bindPopup(() => nodePopup(properties, latitude, longitude, notes))
            layer.on('click', () =>
              onSelectRef.current({ height_m: properties.height_m, sequence: properties.sequence }),
            )
          } else {
            layer.bindTooltip(`Trayectoria a ${properties.height_m.toLocaleString('es-CO')} m`, {
              sticky: true,
            })
          }
        }}
      />
      {arrows.map((arrow) => (
        <Marker
          key={`${version}-${arrow.key}`}
          position={[arrow.lat, arrow.lon]}
          icon={arrow.icon}
          interactive={false}
          keyboard={false}
        />
      ))}
      {selected && (
        <SelectedNode
          lat={selected.lat}
          lon={selected.lon}
          color={trajectoryColor(runIndex, heights, selected.height_m)}
        />
      )}
    </>
  )
}
