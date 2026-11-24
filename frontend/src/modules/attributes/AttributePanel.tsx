import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type RefObject,
  type ReactNode,
} from 'react'
import { useShallow } from 'zustand/react/shallow'
import type { Point } from 'geojson'
import type {
  DivisionRef,
  Run,
  RunStationCollection,
  TrajectoryCollection,
  TrajectoryNodeProperties,
} from '@/api/types'
import { FORECAST_NOTICE, runColor, trajectoryColor, trajectoryDash } from '@/config'
import { HELP } from '@/help'
import {
  filtersNodes,
  heightVisible,
  nodeMatches,
  nodesByHeight,
  sameNode,
  NO_FILTER,
  type NodeRef,
  type TrajectoryFilter,
  type TrajectoryNode,
} from '@/utils/trajectory'
import { InfoTip } from '@/modules/shared/InfoTip'
import { NearbyStations } from '@/modules/stations/NearbyStations'
import { TrajectoryFilters } from './TrajectoryFilters'
import { VerticalProfile } from './VerticalProfile'
import { useActiveRun, useAttrOpen, useRunsStore } from '@/modules/status/store'
import { formatCoordinates, formatNumber } from '@/utils/popup'
import { formatColombia, formatUtc } from '@/utils/time'

interface AttributePanelProps {
  /** Botones de exportación (se muestran en la barra del panel). */
  actions?: ReactNode
  /** Estaciones SISAIRE cercanas a la corrida, con sus mediciones. */
  stations: { data: RunStationCollection | null; error: string | null; refreshing: boolean }
  /** Altura elegida por el usuario (px); null: la altura por defecto. */
  height: number | null
  onResize: (height: number | null) => void
}

/** Alturas mínimas del panel abierto y del mapa que queda encima (px). */
const MIN_PANEL_PX = 140
const MIN_MAP_PX = 200
const KEY_STEP_PX = 40

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), Math.max(min, max))
}

/** Barra para arrastrar el borde superior del panel y cambiar su altura. */
function ResizeHandle({
  panel,
  height,
  onResize,
}: {
  panel: RefObject<HTMLElement | null>
  height: number | null
  onResize: (height: number | null) => void
}) {
  function limits() {
    const area = panel.current?.parentElement
    return {
      bottom: area?.getBoundingClientRect().bottom ?? window.innerHeight,
      max: (area?.clientHeight ?? window.innerHeight) - MIN_MAP_PX,
    }
  }

  function startDrag(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return
    event.preventDefault()
    const handle = event.currentTarget
    handle.setPointerCapture(event.pointerId)
    const { bottom, max } = limits()
    const move = (e: PointerEvent) => onResize(clamp(bottom - e.clientY, MIN_PANEL_PX, max))
    const stop = () => {
      handle.removeEventListener('pointermove', move)
      handle.removeEventListener('pointerup', stop)
      handle.removeEventListener('pointercancel', stop)
    }
    handle.addEventListener('pointermove', move)
    handle.addEventListener('pointerup', stop)
    handle.addEventListener('pointercancel', stop)
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowUp: KEY_STEP_PX, ArrowDown: -KEY_STEP_PX }[event.key]
    if (step === undefined) return
    event.preventDefault()
    const current = height ?? panel.current?.getBoundingClientRect().height ?? MIN_PANEL_PX
    onResize(clamp(current + step, MIN_PANEL_PX, limits().max))
  }

  return (
    <div
      className="attr-resize"
      role="separator"
      aria-orientation="horizontal"
      aria-label="Altura de la tabla de atributos (flechas arriba y abajo)"
      tabIndex={0}
      title="Arrastre para cambiar la altura de la tabla; doble clic para volver al tamaño inicial"
      onPointerDown={startDrag}
      onKeyDown={onKeyDown}
      onDoubleClick={() => onResize(null)}
    />
  )
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <tr>
      <th scope="row">{label}</th>
      <td>{children}</td>
    </tr>
  )
}

function divisionList(items: DivisionRef[]): string {
  return items
    .map((item) =>
      item.department && item.department !== item.name
        ? `${item.name} (${item.department})`
        : item.name,
    )
    .join(', ')
}

function km(value: number): string {
  return formatNumber(value, 1, 'km')
}

function InputAttributes({ run, trajectories }: { run: Run; trajectories: TrajectoryCollection }) {
  const origin = trajectories.metadata.summary.origin_municipality
  const metFiles = trajectories.metadata.summary.meteorology_files
  return (
    <table className="attr-table">
      <tbody>
        <Row label="Lugar">
          {origin ? divisionList([origin]) : 'Sin municipio (fuera de Colombia o límites no cargados)'}
        </Row>
        <Row label="Coordenadas de origen">
          {formatCoordinates(run.latitude, run.longitude)}
        </Row>
        <Row label="Inicio">
          {formatUtc(run.start_time)}
          <br />
          <small>{formatColombia(run.start_time)}</small>
        </Row>
        <Row label="Dirección">{run.direction_display}</Row>
        <Row label="Duración">{run.duration_hours} h</Row>
        <Row label="Alturas iniciales">
          {run.heights_m.map((h) => h.toLocaleString('es-CO')).join(', ')} m sobre el terreno
        </Row>
        <Row label="Dataset">
          {run.dataset_display}
          {run.meteorology === 'forecast' && (
            <>
              {' '}
              <span className="badge badge-warning">Pronóstico</span>
            </>
          )}
        </Row>
        <tr>
          <th scope="row">
            Archivo meteorológico{' '}
            <InfoTip label="archivo meteorológico">{HELP.meteorologyFile}</InfoTip>
          </th>
          <td>
            {metFiles.length === 0
              ? 'No informado en la salida de HYSPLIT'
              : metFiles.map((file) => (
                  <span key={`${file.model}-${file.start}`} className="met-file">
                    <code>{file.label}</code>
                    {metFiles.length > 1 && (
                      <small>
                        {' '}
                        · {file.nodes.toLocaleString('es-CO')} nodos
                      </small>
                    )}
                  </span>
                ))}
          </td>
        </tr>
        <Row label="Periodo simulado">
          {formatUtc(run.period_start)} a {formatUtc(run.period_end)}
        </Row>
        <Row label="Corrida">
          #{run.id}
          {run.simulated ? ' · simulada (no proviene de HYSPLIT)' : ' · NOAA READY'}
          {run.completed_at && ` · calculada el ${formatColombia(run.completed_at)}`}
        </Row>
        <Row label="Vigencia en caché">
          {run.expires_at ? `Hasta ${formatColombia(run.expires_at)}` : 'Indefinida (datos de archivo)'}
        </Row>
      </tbody>
    </table>
  )
}

function OutputAttributes({
  trajectories,
  heights,
  colorIndex,
}: {
  trajectories: TrajectoryCollection
  heights: number[]
  colorIndex: number
}) {
  const summary = trajectories.metadata.summary
  return (
    <>
      <table className="attr-grid">
        <thead>
          <tr>
            <th scope="col">Altura</th>
            <th scope="col">Distancia</th>
            <th scope="col">Altitud mín.–máx.</th>
            <th scope="col">Punto final</th>
            <th scope="col">Municipios</th>
          </tr>
        </thead>
        <tbody>
          {summary.trajectories.map((item) => (
            <tr key={item.height_m}>
              <td>
                <span
                  className="legend-symbol legend-line"
                  style={{ background: trajectoryColor(colorIndex, heights, item.height_m) }}
                />{' '}
                {item.height_m.toLocaleString('es-CO')} m
              </td>
              <td>{km(item.distance_km)}</td>
              <td>
                {item.altitude_min_m.toLocaleString('es-CO')}–
                {item.altitude_max_m.toLocaleString('es-CO')} m
              </td>
              <td>
                {formatUtc(item.end.timestamp)}
                <br />
                <small>{formatCoordinates(item.end.latitude, item.end.longitude)}</small>
              </td>
              <td>{summary.boundaries_loaded ? item.municipalities.length : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {summary.boundaries_loaded ? (
        <table className="attr-table">
          <tbody>
            <Row label="Departamentos atravesados">
              {summary.departments.length ? divisionList(summary.departments) : 'Ninguno'}
            </Row>
          </tbody>
        </table>
      ) : (
        <p className="notice">
          Los límites del DANE no están cargados: no se pueden listar departamentos y municipios.
        </p>
      )}
      <p className="hint">
        Solo se listan divisiones de Colombia, en orden desde el origen. La distancia se mide sobre
        el elipsoide terrestre.
      </p>
    </>
  )
}

function PointsTable({
  trajectories,
  heights,
  colorIndex,
  selectedNode,
  onSelectNode,
  filter,
}: {
  trajectories: TrajectoryCollection
  heights: number[]
  colorIndex: number
  selectedNode: NodeRef | null
  onSelectNode: (node: NodeRef) => void
  filter: TrajectoryFilter
}) {
  const [selected, setSelected] = useState(heights[0])
  // Al elegir un nodo en el mapa o en el perfil, la tabla pasa a su trayectoria.
  const [lastNode, setLastNode] = useState(selectedNode)
  if (selectedNode !== lastNode) {
    setLastNode(selectedNode)
    if (selectedNode) setSelected(selectedNode.height_m)
  }
  const visibleHeights = heights.filter((h) => heightVisible(filter, h))
  const height = visibleHeights.includes(selected) ? selected : visibleHeights[0]
  const scroller = useRef<HTMLDivElement>(null)
  const selectedRow = useRef<HTMLTableRowElement>(null)
  // Desplaza solo la tabla (no el panel) para que la fila elegida quede a la vista.
  useEffect(() => {
    const container = scroller.current
    const row = selectedRow.current
    if (!container || !row) return
    const box = container.getBoundingClientRect()
    const rowBox = row.getBoundingClientRect()
    if (rowBox.top < box.top + rowBox.height || rowBox.bottom > box.bottom) {
      container.scrollTop += rowBox.top - box.top - box.height / 2
    }
  }, [selectedNode])
  const summary = trajectories.metadata.summary.trajectories.find((t) => t.height_m === height)
  const allNodes = trajectories.features.filter(
    (feature) =>
      feature.properties.kind === 'node' && feature.properties.height_m === height,
  )
  const nodes = allNodes.filter((feature) =>
    nodeMatches(filter, feature.properties as TrajectoryNodeProperties),
  )

  return (
    <>
      <div className="height-chips" role="radiogroup" aria-label="Altura de la trayectoria">
        {visibleHeights.map((h) => (
          <button
            key={h}
            type="button"
            role="radio"
            aria-checked={h === height}
            className={h === height ? 'chip active' : 'chip'}
            onClick={() => setSelected(h)}
          >
            <span
              className="legend-symbol legend-line"
              style={{ background: trajectoryColor(colorIndex, heights, h) }}
            />
            {h.toLocaleString('es-CO')} m
          </button>
        ))}
      </div>
      {summary && summary.municipalities.length > 0 && (
        <p className="hint">
          <strong>Municipios atravesados:</strong> {divisionList(summary.municipalities)}
        </p>
      )}
      {nodes.length < allNodes.length && (
        <p className="hint">
          Con los filtros se muestran {nodes.length} de {allNodes.length} nodos de esta
          trayectoria.
        </p>
      )}
      <div className="points-scroll" ref={scroller}>
        <table className="attr-grid">
          <thead>
            <tr>
              <th scope="col">Hora rel.</th>
              <th scope="col">Fecha y hora (UTC)</th>
              <th scope="col">Hora Colombia</th>
              <th scope="col">Latitud</th>
              <th scope="col">Longitud</th>
              <th scope="col">Municipio</th>
              <th scope="col">Altitud (m s. t.)</th>
              <th scope="col">Presión (hPa)</th>
            </tr>
          </thead>
          <tbody>
            {nodes.map((feature) => {
              const p = feature.properties as TrajectoryNodeProperties
              const [lon, lat] = (feature.geometry as Point).coordinates
              const node = { height_m: p.height_m, sequence: p.sequence }
              const isSelected = sameNode(node, selectedNode)
              return (
                <tr
                  key={p.sequence}
                  ref={isSelected ? selectedRow : undefined}
                  className={isSelected ? 'selected' : undefined}
                >
                  <td>
                    <button
                      type="button"
                      className="link-button"
                      aria-pressed={isSelected}
                      title="Ubicar este nodo en el mapa y en el perfil vertical"
                      onClick={() => onSelectNode(node)}
                    >
                      {p.age_hours > 0 ? '+' : ''}
                      {p.age_hours} h
                    </button>
                  </td>
                  <td>{formatUtc(p.timestamp).replace(' UTC', '')}</td>
                  <td>{formatColombia(p.timestamp).replace(' hora Colombia', '')}</td>
                  <td>{lat.toFixed(4)}</td>
                  <td>{lon.toFixed(4)}</td>
                  <td>
                    {p.municipality ? (
                      <>
                        {p.municipality}
                        <br />
                        <small>{p.department}</small>
                      </>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td>{Math.round(p.altitude_m).toLocaleString('es-CO')}</td>
                  <td>{formatNumber(p.pressure_hpa, 1)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}

function Profile({
  nodes,
  heights,
  colorIndex,
  selectedNode,
  onSelectNode,
  filter,
}: {
  nodes: Map<number, TrajectoryNode[]>
  heights: number[]
  colorIndex: number
  selectedNode: NodeRef | null
  onSelectNode: (node: NodeRef) => void
  filter: TrajectoryFilter
}) {
  const series = heights
    .filter((h) => nodes.has(h) && heightVisible(filter, h))
    .map((h) => ({
      height_m: h,
      color: trajectoryColor(colorIndex, heights, h),
      dash: trajectoryDash(heights, h),
      nodes: nodes.get(h) ?? [],
    }))
  return (
    <VerticalProfile
      series={series}
      selected={selectedNode}
      onSelect={onSelectNode}
      highlight={filtersNodes(filter) ? (node) => nodeMatches(filter, node) : undefined}
    />
  )
}

export function AttributePanel({
  actions,
  stations,
  height,
  onResize,
}: AttributePanelProps) {
  // La corrida activa y sus selecciones vienen de la tienda global.
  const activeEntry = useActiveRun()
  const run = activeEntry?.run ?? null
  const activeRunId = activeEntry?.run.id ?? null
  const trajectories = useRunsStore((state) =>
    activeRunId !== null ? state.trajectoryCache.get(activeRunId) ?? null : null,
  )
  const open = useAttrOpen()
  const completedRuns = useRunsStore(
    useShallow((state) => state.runs.filter((entry) => entry.run.status === 'completed')),
  )
  const selectedStation = useRunsStore((state) =>
    activeRunId !== null ? state.stationSelection[activeRunId] ?? null : null,
  )
  const selectedNode = useRunsStore((state) =>
    activeRunId !== null ? state.nodeSelection[activeRunId] ?? null : null,
  )
  const filter = useRunsStore((state) =>
    activeRunId !== null ? state.filtersByRun[activeRunId] ?? NO_FILTER : NO_FILTER,
  )
  // Métodos estables de la tienda.
  const activateRun = useRunsStore((state) => state.activate)
  const selectNode = useRunsStore((state) => state.selectNode)
  const selectStation = useRunsStore((state) => state.selectStation)
  const setFilter = useRunsStore((state) => state.setFilter)
  const setAttrOpen = useRunsStore((state) => state.setAttrOpen)

  const panelRef = useRef<HTMLElement>(null)
  const ready = run !== null && trajectories !== null && trajectories.metadata.run_id === run.id
  const heights = run ? [...run.heights_m].sort((a, b) => a - b) : []
  // Posición del color de la corrida activa (el mismo con el que se dibuja en el mapa).
  const colorIndex = activeEntry?.colorIndex ?? 0
  const nodes = useMemo(
    () => (trajectories ? nodesByHeight(trajectories) : new Map<number, TrajectoryNode[]>()),
    [trajectories],
  )
  const badge = ready
    ? `Corrida #${run.id} · ${trajectories.metadata.summary.trajectories
        .map((t) => km(t.distance_km))
        .join(' / ')}`
    : 'Sin resultados'

  return (
    <section
      ref={panelRef}
      className={open ? 'attr-panel open' : 'attr-panel'}
      aria-label="Tabla de atributos"
      style={open && height !== null ? { height, maxHeight: `calc(100% - ${MIN_MAP_PX}px)` } : undefined}
    >
      {open && <ResizeHandle panel={panelRef} height={height} onResize={onResize} />}
      <div className="attr-bar">
        <button
          type="button"
          className="attr-toggle"
          aria-expanded={open}
          onClick={() => {
            if (activeRunId !== null) setAttrOpen(activeRunId, !open)
          }}
        >
          <span className="chevron" aria-hidden="true">
            ▲
          </span>
          Tabla de atributos
          <span className="badge attr-badge">{badge}</span>
        </button>
        {completedRuns.length > 0 && (
          <label className="attr-run-select">
            <span className="label-text">Corrida activa</span>
            <span className="run-color" style={{ background: runColor(colorIndex) }} aria-hidden="true" />
            <select
              value={activeRunId ?? ''}
              onChange={(event) => activateRun(Number(event.target.value))}
            >
              {/* Con la activa en cola o calculando no está en la lista: se muestra su estado. */}
              {!completedRuns.some((open) => open.run.id === activeRunId) && run && (
                <option value={run.id} disabled>
                  #{run.id} · {run.status_display}
                </option>
              )}
              {completedRuns.map((open) => (
                <option key={open.run.id} value={open.run.id}>
                  #{open.run.id} · {open.run.direction === 'backward' ? 'Retrotrayectoria' : 'Trayectoria'} ·{' '}
                  {open.run.duration_hours} h
                </option>
              ))}
            </select>
          </label>
        )}
        {ready && actions && <div className="attr-actions">{actions}</div>}
      </div>
      {open && (
        <div className="attr-body">
          {ready ? (
            <>
              {run.meteorology === 'forecast' && (
                <p className="notice" role="note">
                  {FORECAST_NOTICE}
                </p>
              )}
              <h3>
                Perfil vertical <InfoTip label="perfil vertical">{HELP.profile}</InfoTip>
              </h3>
              <Profile
                nodes={nodes}
                heights={heights}
                colorIndex={colorIndex}
                selectedNode={selectedNode}
                onSelectNode={(node) => {
                  if (activeRunId !== null) selectNode(activeRunId, node)
                }}
                filter={filter}
              />
              <div className="attr-columns">
                <div>
                  <h3>Atributos de entrada</h3>
                  <InputAttributes run={run} trajectories={trajectories} />
                </div>
                <div>
                  <h3>
                    Atributos de salida{' '}
                    <InfoTip label="atributos de salida">{HELP.outputAttributes}</InfoTip>
                  </h3>
                  <OutputAttributes trajectories={trajectories} heights={heights} colorIndex={colorIndex} />
                </div>
              </div>
              <h3>
                Filtros <InfoTip label="filtros">{HELP.filters}</InfoTip>
              </h3>
              <TrajectoryFilters
                heights={heights}
                nodes={nodes}
                colorIndex={colorIndex}
                boundariesLoaded={trajectories.metadata.summary.boundaries_loaded}
                filter={filter}
                onChange={(next) => { if (activeRunId !== null) setFilter(activeRunId, next) }}
              />
              <h3>
                Puntos de la trayectoria{' '}
                <InfoTip label="puntos de la trayectoria">{HELP.points}</InfoTip>
              </h3>
              <PointsTable
                key={run.id}
                trajectories={trajectories}
                heights={heights}
                colorIndex={colorIndex}
                selectedNode={selectedNode}
                onSelectNode={(node) => {
                  if (activeRunId !== null) selectNode(activeRunId, node)
                }}
                filter={filter}
              />
              <h3>
                Estaciones SISAIRE cercanas{' '}
                <InfoTip label="estaciones SISAIRE cercanas">{HELP.nearbyStations}</InfoTip>
              </h3>
              <NearbyStations
                key={`stations-${run.id}`}
                data={stations.data}
                error={stations.error}
                refreshing={stations.refreshing}
                selectedCode={selectedStation}
                onSelect={(code) => { if (activeRunId !== null) selectStation(activeRunId, code) }}
              />
            </>
          ) : (
            <p className="hint">
              Aún no hay resultados. Defina un origen y calcule una trayectoria, o abra una corrida
              completada del histórico.
            </p>
          )}
        </div>
      )}
    </section>
  )
}
