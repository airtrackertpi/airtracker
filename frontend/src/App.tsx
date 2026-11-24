import { useCallback, useEffect, useMemo, useState } from "react"
import { errorMessage, isAbortError } from "@/api/client"
import { api } from "@/api/endpoints"
import type {
  AppConfig,
  Run,
  RunHistoryQuery,
  RunRequestResponse,
  RunStatus,
  TrajectoryCollection,
} from "@/api/types"
import { AttributePanel } from "@/modules/attributes/AttributePanel"
import { ExportLinks } from "@/modules/shared/ExportLinks"
import { InfoTip } from "@/modules/shared/InfoTip"
import { HELP } from "./help"
import { Disclaimer, Header } from "@/modules/shared/Header"
import { HotspotPanel } from "@/modules/hotspots/HotspotPanel"
import { Legend } from "@/modules/map/Legend"
import { MapView, type FocusRequest, type TrajectoryDisplay } from "@/modules/map/MapView"
import { OriginPanel } from "@/modules/origin/OriginPanel"
import { RadiusControls, type Radii } from "@/modules/status/RadiusControls"
import { RunForm } from "@/modules/run/RunForm"
import { QuotaIndicator, RunHistory } from "@/modules/history/RunHistory"
import { RunStatusPanel } from "@/modules/status/RunStatusPanel"
import {
  Sidebar,
  SectionCard,
  useRailSection,
  type RailSectionId,
} from "@/modules/shared/Sidebar/index"
import { StationPanel } from "@/modules/stations/StationPanel"
import { EMPTY_HISTORY_QUERY, OVERLAYS, radiusQuery, runColor } from "./config"
import { useDebounced } from "@/modules/shared/hooks/useDebounced"
import { useHotspots, type HotspotFilters } from "@/modules/hotspots/hooks/useHotspots"
import { placeLabel, useOriginPlace } from "@/modules/origin/hooks/useOriginPlace"
import { useOpenRuns } from "@/modules/status/hooks/useOpenRuns"
import { useReloadable } from "@/modules/shared/hooks/useReloadable"
import { useRunHotspots } from "@/modules/hotspots/hooks/useRunHotspots"
import { useRunStations } from "@/modules/stations/hooks/useRunStations"
import { useRunTracking } from "@/modules/status/hooks/useRunTracking"
import { useStations } from "@/modules/stations/hooks/useStations"
import type { Bounds, LatLng } from "@/utils/geo"
import { shiftDate, todayUtc, utcDateOf } from "@/utils/time"
import {
  NO_FILTER,
  type NodeRef,
  type TrajectoryFilter,
} from "@/utils/trajectory"

/** Corridas por página del histórico; "cargar más" suma otra página. */
const HISTORY_PAGE_SIZE = 20

const RUN_BADGE_CLASS: Record<RunStatus, string> = {
  queued: "rail-spinner rail-spinner-queued",
  running: "rail-spinner rail-spinner-running",
  completed: "rail-dot rail-dot-completed",
  failed: "rail-dot rail-dot-failed",
}
/** Espera tras mover el radio antes de consultar, para no pedir cada kilómetro. */
const RADIUS_DEBOUNCE_MS = 400
const ATTR_HEIGHT_KEY = "airtracker.attrPanelHeight"

function storedAttrHeight(): number | null {
  try {
    const value = Number(window.localStorage.getItem(ATTR_HEIGHT_KEY))
    return Number.isFinite(value) && value > 0 ? value : null
  } catch {
    return null
  }
}

/** Filtro de puntos de calor con las fechas de la corrida y las fuentes que tienen datos en ellas. */
function runPeriodFilters(
  run: Run,
  sources: string[],
  fallback: string[],
): HotspotFilters {
  const today = todayUtc()
  const start = utcDateOf(run.period_start)
  const end = utcDateOf(run.period_end)
  return {
    start: start > today ? today : start,
    end: end > today ? today : end,
    sources: sources.length > 0 ? sources : fallback,
  }
}

function App() {
  const [config, setConfig] = useState<AppConfig | null>(null)
  const [configError, setConfigError] = useState<string | null>(null)
  const [origin, setOrigin] = useState<LatLng | null>(null)
  const [bounds, setBounds] = useState<Bounds | null>(null)
  const [overlays, setOverlays] = useState<Record<string, boolean>>({
    [OVERLAYS.hotspots]: true,
    [OVERLAYS.stations]: true,
    [OVERLAYS.trajectories]: true,
  })
  const [liveFilters, setLiveFilters] = useState<HotspotFilters>(() => ({
    start: shiftDate(todayUtc(), -1),
    end: todayUtc(),
    sources: [],
  }))
  const [runFiltersByRun, setRunFiltersByRun] = useState<Record<number, HotspotFilters>>({})
  // Corridas abiertas a la vez, con una activa; abrir agrega, no reemplaza.
  const openRuns = useOpenRuns()
  // Métodos del hook; son estables y se usan en callbacks y efectos.
  const { open: openRun, update: updateRun, activate: activateRun, close: closeRunEntry, isOpen: isRunOpen } =
    openRuns
  const [fitRequest, setFitRequest] = useState(0)
  const [resetView, setResetView] = useState(0)
  // Cambia al cerrar la última corrida, para que el origen y el formulario vuelvan a empezar.
  const [formKey, setFormKey] = useState(0)
  // Radios elegidos por el usuario; null: los de la configuración del backend.
  const [radiiChoice, setRadiiChoice] = useState<Radii | null>(null)
  const [historyQuery, setHistoryQuery] =
    useState<RunHistoryQuery>(EMPTY_HISTORY_QUERY)
  const [historySize, setHistorySize] = useState(HISTORY_PAGE_SIZE)
  const [attrHeight, setAttrHeight] = useState<number | null>(storedAttrHeight)
  // Trayectorias ya cargadas de las corridas abiertas, por id: al cambiar de corrida
  // activa no se vuelven a pedir ni se pierden las de las demás.
  const [trajectoryBase, setTrajectoryBase] = useState<Map<number, TrajectoryCollection>>(
    () => new Map(),
  )
  const {
    open: openSection,
    setOpen: setOpenSection,
    toggle: toggleSection,
  } = useRailSection()
  const [focus, setFocus] = useState<FocusRequest | null>(null)
  // Decisión del usuario sobre el panel de atributos, por corrida.
  const [attrOpenByRun, setAttrOpenByRun] = useState<Record<number, boolean>>({})
  // Nodo elegido en el mapa, el perfil vertical o la tabla de puntos, por corrida.
  const [nodeSelection, setNodeSelection] = useState<Record<number, NodeRef>>({})
  // Estación cuyos valores están abiertos en la tabla, por corrida.
  const [stationSelection, setStationSelection] = useState<Record<number, string>>({})
  // Filtros de cada corrida; se conservan al volver a ella.
  const [filtersByRun, setFiltersByRun] = useState<Record<number, TrajectoryFilter>>({})

  useEffect(() => {
    const controller = new AbortController()
    api
      .config(controller.signal)
      .then((loaded) => {
        setConfig(loaded)
        setLiveFilters((current) => ({
          ...current,
          sources: loaded.firms.default_sources,
        }))
      })
      .catch((error: unknown) => {
        if (!isAbortError(error)) setConfigError(errorMessage(error))
      })
    return () => controller.abort()
  }, [])

  const boundariesLoaded = config?.boundaries.loaded ?? false
  const originPlace = useOriginPlace(origin, boundariesLoaded)

  /** Fija el origen; focus centra el mapa (coordenadas escritas o municipio elegido). */
  function pickOrigin(next: LatLng, focusMap: boolean) {
    setOrigin(next)
    if (focusMap)
      setFocus((current) => ({
        ...next,
        zoom: 9,
        key: (current?.key ?? 0) + 1,
      }))
  }

  const stations = useStations()
  const loadHistory = useCallback(
    (signal: AbortSignal) =>
      api.runs({ ...historyQuery, page_size: historySize }, signal),
    [historyQuery, historySize],
  )
  const history = useReloadable(loadHistory)
  const quota = useReloadable(api.quota)
  const handleHistoryQuery = useCallback((query: RunHistoryQuery) => {
    setHistoryQuery(query)
    setHistorySize(HISTORY_PAGE_SIZE)
  }, [])

  const radii: Radii | null =
    radiiChoice ??
    (config
      ? {
          hotspotsKm: config.run_buffers.hotspots_km,
          stationsKm: config.run_buffers.stations_km,
        }
      : null)
  // Se consulta con el radio cuando deja de moverse; se debouncean números, no el objeto.
  const hotspotsKm = useDebounced(radii?.hotspotsKm ?? null, RADIUS_DEBOUNCE_MS)
  const stationsKm = useDebounced(radii?.stationsKm ?? null, RADIUS_DEBOUNCE_MS)
  const exportRadii = radiusQuery(hotspotsKm, stationsKm)

  // El estado de la corrida activa llega por el seguimiento; la lista se mantiene al día.
  const activeId = openRuns.activeId
  const activeEntry = openRuns.active
  const tracking = useRunTracking(activeId)
  useEffect(() => {
    if (tracking.run) updateRun(tracking.run)
  }, [tracking.run, updateRun])
  const currentRun = tracking.run ?? activeEntry?.run ?? null
  // Las trayectorias que llegan del seguimiento se conservan en el caché por corrida:
  // al cambiar de corrida activa no se pierden las ya cargadas.
  useEffect(() => {
    const trajectories = tracking.trajectories
    if (!trajectories) return
    setTrajectoryBase((current) => {
      if (current.get(trajectories.metadata.run_id) === trajectories) return current
      const next = new Map(current)
      next.set(trajectories.metadata.run_id, trajectories)
      return next
    })
  }, [tracking.trajectories])
  const runStations = useRunStations(
    currentRun?.status === "completed" && trajectoryBase.has(currentRun.id)
      ? currentRun.id
      : null,
    stationsKm,
  )
  // Con una corrida completada activa, la capa de puntos de calor muestra su periodo en
  // lugar de los actuales; sin corrida activa vuelven los actuales.
  const openRunId = currentRun?.status === "completed" ? currentRun.id : null
  const runHotspots = useRunHotspots(openRunId, hotspotsKm)
  const userRunFilters =
    openRunId !== null ? runFiltersByRun[openRunId] ?? null : null
  const hotspotFilters =
    openRunId !== null && currentRun
      ? (userRunFilters ??
        runPeriodFilters(
          currentRun,
          runHotspots.data?.metadata.sources ?? [],
          liveFilters.sources,
        ))
      : liveFilters
  const setHotspotFilters = (next: HotspotFilters) => {
    if (openRunId !== null)
      setRunFiltersByRun((current) => ({ ...current, [openRunId]: next }))
    else setLiveFilters(next)
  }
  // Mientras se averiguan las fuentes de la corrida no se consulta con las equivocadas.
  const waitingRunSources =
    openRunId !== null && !userRunFilters && runHotspots.loading
  const hotspotsEnabled = overlays[OVERLAYS.hotspots] ?? true
  const hotspots = useHotspots(
    bounds,
    hotspotFilters,
    hotspotsEnabled && !waitingRunSources,
    config,
  )
  const measurementsPending =
    runStations.data?.metadata.status === "loading" ||
    runStations.data?.metadata.status === "pending"

  // Cada cambio de estado de la corrida actualiza el histórico y la cuota.
  const runStatus = currentRun ? `${currentRun.id}-${currentRun.status}` : null
  const reloadHistory = history.reload
  const reloadQuota = quota.reload
  useEffect(() => {
    if (runStatus) {
      reloadHistory()
      reloadQuota()
    }
  }, [runStatus, reloadHistory, reloadQuota])

  // Trayectorias listas para el mapa: una por cada corrida abierta con datos.
  const trajectoryDisplays: TrajectoryDisplay[] = useMemo(
    () =>
      openRuns.runs.flatMap((open) => {
        const data = trajectoryBase.get(open.run.id)
        return data ? [{ runId: open.run.id, colorIndex: open.colorIndex, data }] : []
      }),
    [openRuns.runs, trajectoryBase],
  )
  const trajectoryIds = trajectoryDisplays.map((item) => item.runId)

  // Trayectoria y nodo de la corrida activa (la que muestra la tabla de atributos).
  const activeTrajectories =
    activeId !== null ? trajectoryBase.get(activeId) ?? null : null

  // El panel de atributos se abre solo cuando la corrida activa tiene trayectorias
  // nuevas; después respeta lo que elija el usuario, por corrida.
  const attributesOpen =
    activeId !== null
      ? attrOpenByRun[activeId] ?? (activeTrajectories !== null)
      : false

  const selectedNode =
    activeId !== null ? nodeSelection[activeId] ?? null : null
  const handleSelectNode = useCallback(
    (node: NodeRef) => {
      if (activeId === null) return
      setNodeSelection((current) => ({ ...current, [activeId]: node }))
    },
    [activeId],
  )
  // Un punto de trayectoria de otra corrida la vuelve activa, cambia a ella la tabla
  // de atributos y deja el punto seleccionado.
  const handleMapNode = useCallback(
    (runId: number, node: NodeRef) => {
      activateRun(runId)
      setNodeSelection((current) => ({ ...current, [runId]: node }))
      setAttrOpenByRun((current) => ({ ...current, [runId]: true }))
    },
    [activateRun],
  )

  const selectedStation =
    activeId !== null ? stationSelection[activeId] ?? null : null
  const handleSelectStation = useCallback(
    (code: string | null) => {
      if (activeId === null) return
      setStationSelection((current) => {
        const next = { ...current }
        if (code === null) delete next[activeId]
        else next[activeId] = code
        return next
      })
    },
    [activeId],
  )
  // Desde el mapa, además, se abre la tabla de atributos para mostrar los valores.
  const handleMapStation = useCallback(
    (code: string) => {
      if (activeId === null) return
      setStationSelection((current) => ({ ...current, [activeId]: code }))
      setAttrOpenByRun((current) => ({ ...current, [activeId]: true }))
    },
    [activeId],
  )

  const trajectoryFilter =
    activeId !== null ? filtersByRun[activeId] ?? NO_FILTER : NO_FILTER
  const handleFilterChange = useCallback(
    (filter: TrajectoryFilter) => {
      if (activeId !== null) setFiltersByRun((current) => ({ ...current, [activeId]: filter }))
    },
    [activeId],
  )

  const handleOverlayToggle = useCallback((name: string, active: boolean) => {
    setOverlays((current) => ({ ...current, [name]: active }))
  }, [])

  /** Color de la corrida abierta con ese id, para las filas del histórico. */
  const colorOfRun = useCallback(
    (id: number) => {
      const entry = openRuns.runs.find((open) => open.run.id === id)
      return entry ? runColor(entry.colorIndex) : undefined
    },
    [openRuns.runs],
  )

  function handleSubmitted(response: RunRequestResponse) {
    // Se agrega a las abiertas (o se actualiza, si ya estaba) y queda activa.
    openRun(response.run, {
      outcome: response.outcome,
      message: response.message,
    })
    // El envío salta a resultados, donde se vigila la corrida.
    setOpenSection("results")
  }

  function handleOpen(run: Run) {
    if (isRunOpen(run.id)) {
      activateRun(run.id)
      return
    }
    openRun(run)
    setOrigin({ lat: run.latitude, lng: run.longitude })
  }

  /** Activa la corrida y centra el mapa en su trayectoria ("acercar" de la lista). */
  function zoomRun(id: number) {
    activateRun(id)
    setFitRequest((n) => n + 1)
  }

  /**
   * Cierra una corrida: desaparece del mapa y del selector; las demás siguen abiertas.
   * Si era la activa, ninguna queda activa hasta elegir otra; si era la última, la
   * vista vuelve a como al entrar a la aplicación.
   */
  function closeRun(id: number) {
    const wasLast = openRuns.runs.length === 1
    closeRunEntry(id)
    setTrajectoryBase((current) => {
      const next = new Map(current)
      next.delete(id)
      return next
    })
    /** Función que olvida la corrida en un mapa de selecciones por corrida. */
    function forget<T>(selection: Record<number, T>): Record<number, T> {
      const next = { ...selection }
      delete next[id]
      return next
    }
    setNodeSelection(forget)
    setStationSelection(forget)
    setFiltersByRun(forget)
    setRunFiltersByRun(forget)
    setAttrOpenByRun(forget)
    if (wasLast) {
      setOrigin(null)
      setFocus(null)
      setFormKey((n) => n + 1)
      setResetView((n) => n + 1)
    }
  }

  function handleAttrResize(height: number | null) {
    setAttrHeight(height)
    try {
      if (height === null) window.localStorage.removeItem(ATTR_HEIGHT_KEY)
      else
        window.localStorage.setItem(ATTR_HEIGHT_KEY, String(Math.round(height)))
    } catch {
      // Sin almacenamiento del navegador la altura solo dura hasta recargar.
    }
  }

  const trajectoryHeights = currentRun
    ? [...currentRun.heights_m].sort((a, b) => a - b)
    : []

  // Error de cada capa, visible en el icono de su sección.
  const sectionErrors: Partial<Record<RailSectionId, string>> = {}
  // Con la corrida fallada el badge del rail ya marca el error; no duplicarlo.
  if (tracking.error && currentRun?.status !== "failed")
    sectionErrors.results = tracking.error
  else if (history.error) sectionErrors.results = history.error
  else if (quota.error) sectionErrors.results = quota.error
  if (hotspots.error) sectionErrors.hotspots = hotspots.error
  if (stations.error) sectionErrors.stations = stations.error

  return (
    <div className="app">
      <Header config={config} />
      <Disclaimer />
      <div className="app-body">
        <Sidebar
          open={openSection}
          onToggle={toggleSection}
          alert={configError}
          sectionErrors={sectionErrors}
          notice={
            configError && (
              <p className="alert alert-error" role="alert">
                {configError}
              </p>
            )
          }
          badges={{
            results: currentRun && (
              <span
                className={RUN_BADGE_CLASS[currentRun.status]}
                role="img"
                aria-label={`Estado de la corrida: ${currentRun.status_display}`}
                title={currentRun.status_display}
              />
            ),
          }}
          content={{
            origin: (
              <SectionCard
                title={
                  <>
                    Ubicación de origen{" "}
                    <InfoTip label="origen">{HELP.origin}</InfoTip>
                  </>
                }
                onClose={() => toggleSection("origin")}
              >
                <OriginPanel
                  key={formKey}
                  origin={origin}
                  place={originPlace}
                  boundariesLoaded={boundariesLoaded}
                  coordDecimals={config?.hysplit.coord_decimals ?? null}
                  onPick={pickOrigin}
                />
              </SectionCard>
            ),
            run: (
              <SectionCard
                title="Corrida HYSPLIT"
                onClose={() => toggleSection("run")}
              >
                {config ? (
                  <RunForm
                    key={formKey}
                    config={config}
                    origin={origin}
                    originLabel={origin ? placeLabel(originPlace) : null}
                    onSubmitted={handleSubmitted}
                  />
                ) : (
                  <p className="hint">Cargando configuración…</p>
                )}
              </SectionCard>
            ),
            results: (
              <SectionCard
                title="Resultados"
                onClose={() => toggleSection("results")}
              >
                {openRuns.runs.length > 0 && (
                  <section className="panel">
                    <h2>
                      Estado de la corrida{" "}
                      <InfoTip label="estados de la corrida">
                        {HELP.runStatus}
                      </InfoTip>
                    </h2>
                    <RunStatusPanel
                      runs={openRuns.runs}
                      activeId={openRuns.activeId}
                      trajectoryIds={trajectoryIds}
                      outcome={activeEntry?.outcome}
                      error={tracking.error}
                      hasTrajectories={activeTrajectories !== null}
                      runHotspots={runHotspots}
                      onZoom={zoomRun}
                      onClose={closeRun}
                      radiusControls={
                        config &&
                        radii && (
                          <RadiusControls
                            config={config}
                            radii={radii}
                            onChange={setRadiiChoice}
                            hotspotsUpdating={
                              runHotspots.refreshing ||
                              radii.hotspotsKm !== hotspotsKm
                            }
                            stationsUpdating={
                              runStations.refreshing ||
                              radii.stationsKm !== stationsKm
                            }
                          />
                        )
                      }
                    />
                  </section>
                )}
                <section className="panel">
                  <h2>
                    Histórico y cuota{" "}
                    <InfoTip label="cuota de NOAA">{HELP.quota}</InfoTip>
                  </h2>
                  <QuotaIndicator quota={quota.data} />
                  <RunHistory
                    page={history.data}
                    error={history.error}
                    selectedId={openRuns.activeId}
                    openIds={openRuns.runs.map((open) => open.run.id)}
                    colorOf={colorOfRun}
                    onSelect={handleOpen}
                    maxExportRuns={config?.exports.max_runs ?? 20}
                    query={historyQuery}
                    onQueryChange={handleHistoryQuery}
                    onLoadMore={() =>
                      setHistorySize((n) => n + HISTORY_PAGE_SIZE)
                    }
                    exportQuery={exportRadii}
                  />
                </section>
              </SectionCard>
            ),
            hotspots: (
              <SectionCard
                title="Puntos de calor (FIRMS)"
                onClose={() => toggleSection("hotspots")}
              >
                {config ? (
                  <HotspotPanel
                    config={config}
                    filters={hotspotFilters}
                    onChange={setHotspotFilters}
                    runId={openRunId}
                    state={hotspots}
                    enabled={hotspotsEnabled}
                  />
                ) : (
                  <p className="hint">Cargando configuración…</p>
                )}
              </SectionCard>
            ),
            stations: (
              <SectionCard
                title={
                  <>
                    Estaciones SISAIRE{" "}
                    <InfoTip label="estaciones SISAIRE">
                      {HELP.stations}
                    </InfoTip>
                  </>
                }
                onClose={() => toggleSection("stations")}
              >
                <StationPanel
                  data={stations.data}
                  error={stations.error}
                  onReload={stations.reload}
                />
              </SectionCard>
            ),
          }}
        />

        <main className="map-area">
          <div className="map-container">
            <MapView
              origin={origin}
              hotspots={
                hotspots.data && {
                  data: hotspots.data,
                  version: hotspots.version,
                }
              }
              runHotspots={runHotspots.data}
              stations={
                stations.data && {
                  data: stations.data,
                  version: stations.version,
                }
              }
              runStations={runStations.data}
              selectedStation={selectedStation}
              onSelectStation={handleMapStation}
              trajectories={trajectoryDisplays}
              activeRunId={openRuns.activeId}
              selectedNode={
                activeId !== null && selectedNode
                  ? { runId: activeId, node: selectedNode }
                  : null
              }
              onSelectNode={handleMapNode}
              trajectoryFilter={trajectoryFilter}
              fitRequest={fitRequest}
              resetView={resetView}
              focus={focus}
              layoutKey={`rail-${openSection ?? "closed"}-attr-${
                attributesOpen ? `open-${attrHeight ?? "auto"}` : "closed"
              }`}
              onPickOrigin={(next) => pickOrigin(next, false)}
              onBoundsChange={setBounds}
              onOverlayToggle={handleOverlayToggle}
            />
            <Legend
              heights={activeTrajectories ? trajectoryHeights : []}
              colorIndex={activeEntry?.colorIndex ?? 0}
              forecast={activeTrajectories?.metadata.meteorology === "forecast"}
              runHotspots={runHotspots.data !== null}
              runStations={runStations.data !== null}
            />
          </div>
          <AttributePanel
            run={currentRun}
            trajectories={activeTrajectories}
            open={attributesOpen}
            onToggle={() => {
              if (activeId !== null)
                setAttrOpenByRun((current) => ({
                  ...current,
                  [activeId]: !attributesOpen,
                }))
            }}
            openRuns={openRuns.runs.filter((open) => open.run.status === "completed")}
            activeRunId={openRuns.activeId}
            onSelectRun={openRuns.activate}
            stations={runStations}
            selectedStation={selectedStation}
            onSelectStation={handleSelectStation}
            selectedNode={selectedNode}
            onSelectNode={handleSelectNode}
            filter={trajectoryFilter}
            onFilterChange={handleFilterChange}
            height={attrHeight}
            onResize={handleAttrResize}
            actions={
              currentRun?.status === "completed" && (
                <ExportLinks
                  runId={currentRun.id}
                  simulated={currentRun.simulated}
                  measurementsPending={measurementsPending}
                  exportQuery={exportRadii}
                />
              )
            }
          />
        </main>
      </div>
    </div>
  )
}

export default App
