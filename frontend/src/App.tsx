import { useCallback, useEffect, useState } from 'react'
import { errorMessage, isAbortError } from './api/client'
import { api } from './api/endpoints'
import type { AppConfig } from './api/types'
import { Disclaimer, Header } from './components/Header'
import { HotspotPanel } from './components/HotspotPanel'
import { Legend } from './components/Legend'
import { LocationPanel } from './components/LocationPanel'
import { MapView } from './components/MapView'
import { StationPanel } from './components/StationPanel'
import { OVERLAYS } from './config'
import { useHotspots, type HotspotFilters } from './hooks/useHotspots'
import { useStations } from './hooks/useStations'
import type { Bounds, LatLng } from './utils/geo'
import { shiftDate, todayUtc } from './utils/time'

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

  const hotspotsEnabled = overlays[OVERLAYS.hotspots] ?? true
  const hotspots = useHotspots(bounds, filters, hotspotsEnabled, config)
  const stations = useStations()

  const handleOverlayToggle = useCallback((name: string, active: boolean) => {
    setOverlays((current) => ({ ...current, [name]: active }))
  }, [])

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
            <h2>Ubicación de origen</h2>
            <LocationPanel
              origin={origin}
              onChange={setOrigin}
              coordDecimals={config?.hysplit.coord_decimals ?? null}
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
            <h2>Estaciones SISAIRE</h2>
            <StationPanel data={stations.data} error={stations.error} onReload={stations.reload} />
          </section>
        </aside>
        <main className="map-area">
          <MapView
            origin={origin}
            hotspots={hotspots.data && { data: hotspots.data, version: hotspots.version }}
            stations={stations.data && { data: stations.data, version: stations.version }}
            onPickOrigin={setOrigin}
            onBoundsChange={setBounds}
            onOverlayToggle={handleOverlayToggle}
          />
          <Legend heights={[]} />
        </main>
      </div>
    </div>
  )
}

export default App
