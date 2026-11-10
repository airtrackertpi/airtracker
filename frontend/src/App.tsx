import { useCallback, useEffect, useState } from 'react'
import { errorMessage, isAbortError } from './api/client'
import { api } from './api/endpoints'
import type { AppConfig, Run, RunOutcome, RunRequestResponse } from './api/types'
import { AttributePanel } from './components/AttributePanel'
import { ExportLinks } from './components/ExportLinks'
import { InfoTip } from './components/InfoTip'
import { HELP } from './help'
import { Disclaimer, Header } from './components/Header'
import { HotspotPanel } from './components/HotspotPanel'
import { Legend } from './components/Legend'
import { MapView, type FocusRequest } from './components/MapView'
import { OriginPanel } from './components/OriginPanel'
import { RunForm } from './components/RunForm'
import { QuotaIndicator, RunHistory } from './components/RunHistory'
import { RunStatusPanel } from './components/RunStatusPanel'
import { StationPanel } from './components/StationPanel'
import { OVERLAYS } from './config'
import { useHotspots, type HotspotFilters } from './hooks/useHotspots'
import { placeLabel, useOriginPlace } from './hooks/useOriginPlace'
import { useReloadable } from './hooks/useReloadable'
import { useRunStations } from './hooks/useRunStations'
import { useRunTracking } from './hooks/useRunTracking'
import { useStations } from './hooks/useStations'
import type { Bounds, LatLng } from './utils/geo'
import { shiftDate, todayUtc, utcDateOf } from './utils/time'
import { NO_FILTER, type NodeRef, type TrajectoryFilter } from './utils/trajectory'

interface Selection {
  run: Run
  outcome?: RunOutcome
  message?: string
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
  const [filters, setFilters] = useState<HotspotFilters>(() => ({
    start: shiftDate(todayUtc(), -1),
    end: todayUtc(),
    sources: [],
  }))
  const [selection, setSelection] = useState<Selection | null>(null)
  const [fitRequest, setFitRequest] = useState(0)
  const [focus, setFocus] = useState<FocusRequest | null>(null)
  // Última decisión del usuario sobre el panel de atributos, y para qué corrida.
  const [attributesToggle, setAttributesToggle] = useState<{
    runId: number | null
    open: boolean
  }>({ runId: null, open: false })
  // Nodo elegido en el mapa, el perfil vertical o la tabla de puntos (de una corrida).
  const [nodeSelection, setNodeSelection] = useState<{ runId: number; node: NodeRef } | null>(
    null,
  )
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
        setFilters((current) => ({ ...current, sources: loaded.firms.default_sources }))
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
    if (focusMap) setFocus((current) => ({ ...next, zoom: 9, key: (current?.key ?? 0) + 1 }))
  }

  const hotspotsEnabled = overlays[OVERLAYS.hotspots] ?? true
  const hotspots = useHotspots(bounds, filters, hotspotsEnabled, config)
  const stations = useStations()
  const history = useReloadable(api.runs)
  const quota = useReloadable(api.quota)

  const tracking = useRunTracking(selection?.run.id ?? null)
  const currentRun = tracking.run ?? selection?.run ?? null
  const runStations = useRunStations(
    currentRun?.status === 'completed' && tracking.trajectories ? currentRun.id : null,
  )
  const measurementsPending =
    runStations.data?.metadata.status === 'loading' ||
    runStations.data?.metadata.status === 'pending'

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
    loadedRunId !== null && loadedRunId !== attributesToggle.runId ? true : attributesToggle.open

  const selectedNode = nodeSelection?.runId === loadedRunId ? nodeSelection.node : null
  const handleSelectNode = useCallback(
    (node: NodeRef) => {
      if (loadedRunId !== null) setNodeSelection({ runId: loadedRunId, node })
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
    setSelection({ run: response.run, outcome: response.outcome, message: response.message })
  }

  function handleOpen(run: Run) {
    setSelection({ run })
    setOrigin({ lat: run.latitude, lng: run.longitude })
  }

  function showHotspotsForRun(run: Run) {
    const today = todayUtc()
    const start = utcDateOf(run.period_start)
    const end = utcDateOf(run.period_end)
    setFilters((current) => ({
      ...current,
      start: start > today ? today : start,
      end: end > today ? today : end,
    }))
    setFitRequest((n) => n + 1)
  }

  const trajectoryHeights = currentRun ? [...currentRun.heights_m].sort((a, b) => a - b) : []

  return (
    <div className="app">
      <Header config={config} />
      <Disclaimer />
      <div className="app-body">
        <aside className="sidebar">
          {configError && (
            <p className="alert alert-error" role="alert">
              {configError}
            </p>
          )}
          <section className="panel">
            <h2>
              Ubicación de origen <InfoTip label="origen">{HELP.origin}</InfoTip>
            </h2>
            <OriginPanel
              origin={origin}
              place={originPlace}
              boundariesLoaded={boundariesLoaded}
              coordDecimals={config?.hysplit.coord_decimals ?? null}
              onPick={pickOrigin}
            />
          </section>

          <section className="panel">
            <h2>Corrida HYSPLIT</h2>
            {config ? (
              <RunForm
                config={config}
                origin={origin}
                originLabel={origin ? placeLabel(originPlace) : null}
                onSubmitted={handleSubmitted}
              />
            ) : (
              <p className="hint">Cargando configuración…</p>
            )}
          </section>

          {currentRun && (
            <section className="panel">
              <h2>
              Estado de la corrida <InfoTip label="estados de la corrida">{HELP.runStatus}</InfoTip>
            </h2>
              <RunStatusPanel
                run={currentRun}
                outcome={selection?.outcome}
                message={selection?.message}
                error={tracking.error}
                hasTrajectories={tracking.trajectories !== null}
                onUsePeriod={() => showHotspotsForRun(currentRun)}
                onZoom={() => setFitRequest((n) => n + 1)}
              />
            </section>
          )}

          <section className="panel">
            <h2>
              Histórico y cuota <InfoTip label="cuota de NOAA">{HELP.quota}</InfoTip>
            </h2>
            <QuotaIndicator quota={quota.data} />
            <RunHistory
              page={history.data}
              error={history.error}
              selectedId={currentRun?.id ?? null}
              onSelect={handleOpen}
              maxExportRuns={config?.exports.max_runs ?? 20}
            />
          </section>

          <section className="panel">
            <h2>Focos de calor (FIRMS)</h2>
            {config ? (
              <HotspotPanel
                config={config}
                filters={filters}
                onChange={setFilters}
                state={hotspots}
                enabled={hotspotsEnabled}
              />
            ) : (
              <p className="hint">Cargando configuración…</p>
            )}
          </section>

          <section className="panel">
            <h2>
              Estaciones SISAIRE <InfoTip label="estaciones SISAIRE">{HELP.stations}</InfoTip>
            </h2>
            <StationPanel data={stations.data} error={stations.error} onReload={stations.reload} />
          </section>
        </aside>

        <main className="map-area">
          <div className="map-container">
            <MapView
              origin={origin}
              hotspots={hotspots.data && { data: hotspots.data, version: hotspots.version }}
              stations={stations.data && { data: stations.data, version: stations.version }}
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
              focus={focus}
              layoutKey={attributesOpen ? 'attr-open' : 'attr-closed'}
              onPickOrigin={(next) => pickOrigin(next, false)}
              onBoundsChange={setBounds}
              onOverlayToggle={handleOverlayToggle}
            />
            <Legend
              heights={tracking.trajectories ? trajectoryHeights : []}
              forecast={tracking.trajectories?.metadata.meteorology === 'forecast'}
            />
          </div>
          <AttributePanel
            run={currentRun}
            trajectories={tracking.trajectories}
            open={attributesOpen}
            onToggle={() => setAttributesToggle({ runId: loadedRunId, open: !attributesOpen })}
            stations={runStations}
            selectedNode={selectedNode}
            onSelectNode={handleSelectNode}
            filter={trajectoryFilter}
            onFilterChange={handleFilterChange}
            actions={
              currentRun?.status === 'completed' && (
                <ExportLinks
                  runId={currentRun.id}
                  simulated={currentRun.simulated}
                  measurementsPending={measurementsPending}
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
