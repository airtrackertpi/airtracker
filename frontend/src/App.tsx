import { useCallback, useEffect, useMemo, useState } from "react"
import { api } from "@/api/endpoints"
import type {
  Run,
  RunHistoryQuery,
  RunRequestResponse,
  RunStatus,
} from "@/api/types"
import { AttributePanel } from "@/modules/attributes/AttributePanel"
import { ExportLinks } from "@/modules/shared/ExportLinks"
import { InfoTip } from "@/modules/shared/InfoTip"
import { HELP } from "./help"
import { Disclaimer, Header } from "@/modules/shared/Header"
import { HotspotPanel } from "@/modules/hotspots/HotspotPanel"
import { Legend } from "@/modules/map/Legend"
import { MapView } from "@/modules/map/MapView"
import { useMapStore } from "@/modules/map/store"
import { useConfig, useConfigStore, useRadii } from "@/modules/config/store"
import { OriginPanel } from "@/modules/origin/OriginPanel"
import { RadiusControls } from "@/modules/status/RadiusControls"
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
import { EMPTY_HISTORY_QUERY, OVERLAYS, radiusQuery } from "@/config"
import { useDebounced } from "@/modules/shared/hooks/useDebounced"
import { useHotspots, type HotspotFilters } from "@/modules/hotspots/hooks/useHotspots"
import { placeLabel, useOriginPlace } from "@/modules/origin/hooks/useOriginPlace"
import { useReloadable } from "@/modules/shared/hooks/useReloadable"
import { useRunHotspots } from "@/modules/hotspots/hooks/useRunHotspots"
import { useRunStations } from "@/modules/stations/hooks/useRunStations"
import { useRunsTracking } from "@/modules/status/hooks/useRunsTracking"
import { useStations } from "@/modules/stations/hooks/useStations"
import { useActiveRun, useAttrOpen, useRunsStore } from "@/modules/status/store"
import { shiftDate, todayUtc, utcDateOf } from "@/utils/time"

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
  // Estado global de la configuración y los radios (tienda Zustand).
  const config = useConfig()
  const configError = useConfigStore((state) => state.error)
  const [liveFilters, setLiveFilters] = useState<HotspotFilters>(() => ({
    start: shiftDate(todayUtc(), -1),
    end: todayUtc(),
    sources: [],
  }))
  // Estado global de las corridas abiertas (tienda Zustand).
  const runs = useRunsStore((state) => state.runs)
  const activeId = useRunsStore((state) => state.activeId)
  const activeEntry = useActiveRun()
  const updateRun = useRunsStore((state) => state.update)
  const rememberTrajectories = useRunsStore((state) => state.rememberTrajectories)
  const activateRun = useRunsStore((state) => state.activate)
  const openRun = useRunsStore((state) => state.open)
  const closeRunEntry = useRunsStore((state) => state.close)
  const setStoreRunFilters = useRunsStore((state) => state.setRunFilters)
  // Estado global del mapa (tienda Zustand).
  const origin = useMapStore((state) => state.origin)
  const bounds = useMapStore((state) => state.bounds)
  const overlays = useMapStore((state) => state.overlays)
  const resetMap = useMapStore((state) => state.resetAll)
  const formKey = useMapStore((state) => state.formKey)
  const [historyQuery, setHistoryQuery] =
    useState<RunHistoryQuery>(EMPTY_HISTORY_QUERY)
  const [historySize, setHistorySize] = useState(HISTORY_PAGE_SIZE)
  const [attrHeight, setAttrHeight] = useState<number | null>(storedAttrHeight)
  const {
    open: openSection,
    setOpen: setOpenSection,
    toggle: toggleSection,
  } = useRailSection()

  // La configuración se carga una sola vez al entrar; sus fuentes por defecto
  // alimentan el filtro de puntos de calor del área visible.
  const loadConfig = useConfigStore((state) => state.load)
  useEffect(() => loadConfig(), [loadConfig])
  useEffect(() => {
    if (config) {
      setLiveFilters((current) => ({
        ...current,
        sources: config.firms.default_sources,
      }))
    }
  }, [config])

  const boundariesLoaded = config?.boundaries.loaded ?? false
  const originPlace = useOriginPlace(origin, boundariesLoaded)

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

  const radii = useRadii()
  // Se consulta con el radio cuando deja de moverse; se debouncean números, no el objeto.
  const hotspotsKm = useDebounced(radii?.hotspotsKm ?? null, RADIUS_DEBOUNCE_MS)
  const stationsKm = useDebounced(radii?.stationsKm ?? null, RADIUS_DEBOUNCE_MS)
  const exportRadii = radiusQuery(hotspotsKm, stationsKm)

  // El seguimiento sondea todas las corridas pendientes abiertas, más la activa,
  // para que avancen solas; la tienda se mantiene al día con lo que llega.
  // Las corridas completadas sin trayectoria en caché siguen en seguimiento hasta
  // tenerla: si el pedido se aborta o falla, el rearranque o reintento lo repite.
  const cachedSignature = useRunsStore((state) =>
    [...state.trajectoryCache.keys()].sort((a, b) => a - b).join(","),
  )
  const trackIds = useMemo(() => {
    const cached = new Set(cachedSignature ? cachedSignature.split(",").map(Number) : [])
    const ids: number[] = []
    for (const open of runs) {
      if (open.run.is_pending) ids.push(open.run.id)
      else if (open.run.status === "completed" && !cached.has(open.run.id))
        ids.push(open.run.id)
    }
    if (activeId !== null && !ids.includes(activeId)) ids.push(activeId)
    return ids
  }, [runs, cachedSignature, activeId])
  const tracking = useRunsTracking(trackIds)
  useEffect(() => {
    // Al borde de la tienda: ignora entradas nulas (respuestas inválidas) en vez de crashear.
    for (const run of Object.values(tracking.runs)) if (run) updateRun(run)
  }, [tracking.runs, updateRun])
  const currentRun =
    (activeId !== null ? tracking.runs[activeId] : undefined) ?? activeEntry?.run ?? null
  // Las trayectorias que llegan del seguimiento se conservan en el caché por corrida:
  // al cambiar de corrida activa no se pierden las ya cargadas.
  useEffect(() => {
    for (const trajectories of Object.values(tracking.trajectories))
      rememberTrajectories(trajectories)
  }, [tracking.trajectories, rememberTrajectories])
  const trackingError =
    activeId !== null ? tracking.errors[activeId] ?? null : null
  const hasActiveTrajectories = useRunsStore((state) =>
    activeId !== null ? state.trajectoryCache.has(activeId) : false,
  )
  const runStations = useRunStations(
    currentRun?.status === "completed" && hasActiveTrajectories ? currentRun.id : null,
    stationsKm,
  )
  // Con una corrida completada activa, la capa de puntos de calor muestra su periodo en
  // lugar de los actuales; sin corrida activa vuelven los actuales.
  const openRunId = currentRun?.status === "completed" ? currentRun.id : null
  const runHotspots = useRunHotspots(openRunId, hotspotsKm)
  const userRunFilters = useRunsStore((state) =>
    openRunId !== null ? state.runFiltersByRun[openRunId] ?? null : null,
  )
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
    if (openRunId !== null) setStoreRunFilters(openRunId, next)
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

  // El panel de atributos se abre solo cuando la corrida activa tiene trayectorias
  // nuevas; después respeta lo que elija el usuario, por corrida.
  const attributesOpen = useAttrOpen()

  function handleSubmitted(response: RunRequestResponse) {
    // Se agrega a las abiertas (o se actualiza, si ya estaba) y queda activa.
    openRun(response.run, {
      outcome: response.outcome,
      message: response.message,
    })
    // El envío salta a resultados, donde se vigila la corrida.
    setOpenSection("status")
  }

  function handleUploaded(runs: Run[]) {
    // Carga masiva: todas las corridas del archivo quedan abiertas en la lista
    // (la última queda activa) y se siguen desde el panel de estado.
    for (const run of runs) openRun(run)
    setOpenSection("status")
  }

  function handleOpen(run: Run) {
    if (useRunsStore.getState().runs.some((open) => open.run.id === run.id)) {
      activateRun(run.id)
      return
    }
    openRun(run)
    useMapStore.getState().pickOrigin({ lat: run.latitude, lng: run.longitude })
  }

  /**
   * Activa la corrida ("Seleccionar" de la lista de estado); su estado pasa al detalle.
   * Solo centra el mapa en su trayectoria cuando ya tiene una cargada: las corridas
   * en cola o falladas no tienen nada que mostrar en el mapa.
   */
  function selectRun(id: number) {
    activateRun(id)
    if (useRunsStore.getState().trajectoryCache.has(id))
      useMapStore.getState().requestFit()
  }

  /**
   * Cierra una corrida: desaparece del mapa y del selector; las demás siguen abiertas.
   * Si era la activa, ninguna queda activa hasta elegir otra; si era la última, la
   * vista vuelve a como al entrar a la aplicación.
   */
  function closeRun(id: number) {
    const wasLast = useRunsStore.getState().runs.length === 1
    // La tienda quita la corrida con todo lo suyo (caché y selecciones).
    closeRunEntry(id)
    if (wasLast) {
      // La vista del mapa, el origen y el formulario vuelven a como al entrar.
      resetMap()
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

  // Error de cada capa, visible en el icono de su sección.
  const sectionErrors: Partial<Record<RailSectionId, string>> = {}
  // Con la corrida fallada el badge del rail ya marca el error; no duplicarlo.
  if (trackingError && currentRun?.status !== "failed")
    sectionErrors.status = trackingError
  else if (history.error) sectionErrors.history = history.error
  else if (quota.error) sectionErrors.history = quota.error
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
            status: currentRun && (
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
                  onPick={(next, focusMap) =>
                    useMapStore.getState().pickOrigin(next, focusMap)
                  }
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
                    origin={origin}
                    originLabel={origin ? placeLabel(originPlace) : null}
                    onSubmitted={handleSubmitted}
                    onUploaded={handleUploaded}
                  />
                ) : (
                  <p className="hint">Cargando configuración…</p>
                )}
              </SectionCard>
            ),
            status: (
              <SectionCard
                title={
                  <>
                    Estado de la corrida{" "}
                    <InfoTip label="estados de la corrida">
                      {HELP.runStatus}
                    </InfoTip>
                  </>
                }
                onClose={() => toggleSection("status")}
              >
                {runs.length > 0 ? (
                  <RunStatusPanel
                    error={trackingError}
                    runHotspots={runHotspots}
                    onSelect={selectRun}
                    onClose={closeRun}
                    radiusControls={
                      radii && (
                        <RadiusControls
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
                ) : (
                  <p className="hint">
                    Ninguna corrida abierta. Calcule una nueva en "Corrida HYSPLIT" o abra una
                    completada del histórico.
                  </p>
                )}
              </SectionCard>
            ),
            history: (
              <SectionCard
                title={
                  <>
                    Histórico y cuota{" "}
                    <InfoTip label="cuota de NOAA">{HELP.quota}</InfoTip>
                  </>
                }
                onClose={() => toggleSection("history")}
              >
                <QuotaIndicator quota={quota.data} />
                <RunHistory
                  page={history.data}
                  error={history.error}
                  onSelect={handleOpen}
                  maxExportRuns={config?.exports.max_runs ?? 20}
                  query={historyQuery}
                  onQueryChange={handleHistoryQuery}
                  onLoadMore={() => setHistorySize((n) => n + HISTORY_PAGE_SIZE)}
                  exportQuery={exportRadii}
                />
              </SectionCard>
            ),
            hotspots: (
              <SectionCard
                title="Puntos de calor (FIRMS)"
                onClose={() => toggleSection("hotspots")}
              >
                {config ? (
                  <HotspotPanel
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
              layoutKey={`rail-${openSection ?? "closed"}-attr-${
                attributesOpen ? `open-${attrHeight ?? "auto"}` : "closed"
              }`}
            />
            <Legend
              runHotspots={runHotspots.data !== null}
              runStations={runStations.data !== null}
            />
          </div>
          <AttributePanel
            stations={runStations}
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
