import { useCallback, useEffect, useState } from "react"
import { errorMessage, isAbortError } from "./api/client"
import { api } from "./api/endpoints"
import type {
  AppConfig,
  Run,
  RunHistoryQuery,
  RunOutcome,
  RunRequestResponse,
  RunStatus,
} from "./api/types"
import { AttributePanel } from "./components/AttributePanel"
import { ExportLinks } from "./components/ExportLinks"
import { InfoTip } from "./components/InfoTip"
import { HELP } from "./help"
import { Disclaimer, Header } from "./components/Header"
import { HotspotPanel } from "./components/HotspotPanel"
import { Legend } from "./components/Legend"
import { MapView, type FocusRequest } from "./components/MapView"
import { OriginPanel } from "./components/OriginPanel"
import { RadiusControls, type Radii } from "./components/RadiusControls"
import { RunForm } from "./components/RunForm"
import { QuotaIndicator, RunHistory } from "./components/RunHistory"
import { RunStatusPanel } from "./components/RunStatusPanel"
import {
  Sidebar,
  SectionCard,
  useRailSection,
  type RailSectionId,
} from "./components/Sidebar"
import { StationPanel } from "./components/StationPanel"
import { EMPTY_HISTORY_QUERY, OVERLAYS, radiusQuery } from "./config"
import { useDebounced } from "./hooks/useDebounced"
import { useHotspots, type HotspotFilters } from "./hooks/useHotspots"
import { placeLabel, useOriginPlace } from "./hooks/useOriginPlace"
import { useReloadable } from "./hooks/useReloadable"
import { useRunHotspots } from "./hooks/useRunHotspots"
import { useRunStations } from "./hooks/useRunStations"
import { useRunTracking } from "./hooks/useRunTracking"
import { useStations } from "./hooks/useStations"
import type { Bounds, LatLng } from "./utils/geo"
import { shiftDate, todayUtc, utcDateOf } from "./utils/time"
import {
  NO_FILTER,
  type NodeRef,
  type TrajectoryFilter,
} from "./utils/trajectory"

interface Selection {
  run: Run
  outcome?: RunOutcome
  message?: string
}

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
  const [runFilters, setRunFilters] = useState<{
    runId: number
    filters: HotspotFilters
  } | null>(null)
  const [selection, setSelection] = useState<Selection | null>(null)
  const [fitRequest, setFitRequest] = useState(0)
  const [resetView, setResetView] = useState(0)
  // Cambia al cerrar una corrida, para que el origen y el formulario vuelvan a empezar.
  const [formKey, setFormKey] = useState(0)
  // Radios elegidos por el usuario; null: los de la configuración del backend.
  const [radiiChoice, setRadiiChoice] = useState<Radii | null>(null)
  const [historyQuery, setHistoryQuery] =
    useState<RunHistoryQuery>(EMPTY_HISTORY_QUERY)
  const [historySize, setHistorySize] = useState(HISTORY_PAGE_SIZE)
  const [attrHeight, setAttrHeight] = useState<number | null>(storedAttrHeight)
  const {
    open: openSection,
    setOpen: setOpenSection,
    toggle: toggleSection,
  } = useRailSection()
  const [focus, setFocus] = useState<FocusRequest | null>(null)
  // Última decisión del usuario sobre el panel de atributos, y para qué corrida.
  const [attributesToggle, setAttributesToggle] = useState<{
    runId: number | null
    open: boolean
  }>({ runId: null, open: false })
  // Nodo elegido en el mapa, el perfil vertical o la tabla de puntos (de una corrida).
  const [nodeSelection, setNodeSelection] = useState<{
    runId: number
    node: NodeRef
  } | null>(null)
  // Estación cuyos valores están abiertos en la tabla (elegida en el mapa o en la tabla).
  const [stationSelection, setStationSelection] = useState<{
    runId: number
    code: string
  } | null>(null)
  // Filtros de la corrida abierta; al abrir otra corrida vuelven a empezar.
  const [filterState, setFilterState] = useState<{
    runId: number
    filter: TrajectoryFilter
  } | null>(null)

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

  const tracking = useRunTracking(selection?.run.id ?? null)
  const currentRun = tracking.run ?? selection?.run ?? null
  const runStations = useRunStations(
    currentRun?.status === "completed" && tracking.trajectories
      ? currentRun.id
      : null,
    stationsKm,
  )
  // Con una corrida completada abierta, la capa de puntos de calor muestra su periodo en
  // lugar de los actuales; al cerrarla vuelven los actuales.
  const openRunId = currentRun?.status === "completed" ? currentRun.id : null
  const runHotspots = useRunHotspots(openRunId, hotspotsKm)
  const userRunFilters =
    runFilters?.runId === openRunId ? runFilters.filters : null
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
    if (openRunId !== null) setRunFilters({ runId: openRunId, filters: next })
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

  // El panel de atributos se abre solo cuando llegan las trayectorias de una
  // corrida nueva; después respeta lo que elija el usuario.
  const loadedRunId = tracking.trajectories?.metadata.run_id ?? null
  const attributesOpen =
    loadedRunId !== null && loadedRunId !== attributesToggle.runId
      ? true
      : attributesToggle.open

  const selectedNode =
    nodeSelection?.runId === loadedRunId ? nodeSelection.node : null
  const handleSelectNode = useCallback(
    (node: NodeRef) => {
      if (loadedRunId !== null) setNodeSelection({ runId: loadedRunId, node })
    },
    [loadedRunId],
  )

  const selectedStation =
    stationSelection?.runId === loadedRunId ? stationSelection.code : null
  const handleSelectStation = useCallback(
    (code: string | null) => {
      if (loadedRunId === null) return
      setStationSelection(code === null ? null : { runId: loadedRunId, code })
    },
    [loadedRunId],
  )
  // Desde el mapa, además, se abre la tabla de atributos para mostrar los valores.
  const handleMapStation = useCallback(
    (code: string) => {
      if (loadedRunId === null) return
      setStationSelection({ runId: loadedRunId, code })
      setAttributesToggle({ runId: loadedRunId, open: true })
    },
    [loadedRunId],
  )

  const trajectoryFilter =
    filterState?.runId === loadedRunId ? filterState.filter : NO_FILTER
  const handleFilterChange = useCallback(
    (filter: TrajectoryFilter) => {
      if (loadedRunId !== null) setFilterState({ runId: loadedRunId, filter })
    },
    [loadedRunId],
  )

  const handleOverlayToggle = useCallback((name: string, active: boolean) => {
    setOverlays((current) => ({ ...current, [name]: active }))
  }, [])

  function handleSubmitted(response: RunRequestResponse) {
    setSelection({
      run: response.run,
      outcome: response.outcome,
      message: response.message,
    })
    // El envío salta a resultados, donde se vigila la corrida.
    setOpenSection("results")
  }

  function handleOpen(run: Run) {
    setSelection({ run })
    setOrigin({ lat: run.latitude, lng: run.longitude })
  }

  /** Cierra la corrida: el mapa, el origen, el formulario y los puntos de calor vuelven a como al entrar. */
  function closeRun() {
    setSelection(null)
    setOrigin(null)
    setNodeSelection(null)
    setStationSelection(null)
    setFilterState(null)
    setRunFilters(null)
    setAttributesToggle({ runId: null, open: false })
    setFocus(null)
    setFormKey((n) => n + 1)
    setResetView((n) => n + 1)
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
                {currentRun && (
                  <section className="panel">
                    <h2>
                      Estado de la corrida{" "}
                      <InfoTip label="estados de la corrida">
                        {HELP.runStatus}
                      </InfoTip>
                    </h2>
                    <RunStatusPanel
                      run={currentRun}
                      outcome={selection?.outcome}
                      message={selection?.message}
                      error={tracking.error}
                      hasTrajectories={tracking.trajectories !== null}
                      runHotspots={runHotspots}
                      onZoom={() => setFitRequest((n) => n + 1)}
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
                    selectedId={currentRun?.id ?? null}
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
              trajectories={
                tracking.trajectories && {
                  data: tracking.trajectories,
                  version: tracking.trajectories.metadata.run_id,
                }
              }
              trajectoryHeights={trajectoryHeights}
              selectedNode={selectedNode}
              onSelectNode={handleSelectNode}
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
              heights={tracking.trajectories ? trajectoryHeights : []}
              forecast={
                tracking.trajectories?.metadata.meteorology === "forecast"
              }
              runHotspots={runHotspots.data !== null}
              runStations={runStations.data !== null}
            />
          </div>
          <AttributePanel
            run={currentRun}
            trajectories={tracking.trajectories}
            open={attributesOpen}
            onToggle={() =>
              setAttributesToggle({ runId: loadedRunId, open: !attributesOpen })
            }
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
