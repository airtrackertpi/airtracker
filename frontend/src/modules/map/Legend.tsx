import { trajectoryColor, trajectoryDash } from '@/config'
import { HELP } from '@/help'
import { useActiveRun, useRunsStore } from '@/modules/status/store'

/** Muestra de línea con el mismo color y patrón que la trayectoria en el mapa. */
function LineSwatch({ color, dash }: { color: string; dash?: string }) {
  return (
    <svg className="legend-symbol" width="22" height="8" aria-hidden="true">
      <line x1="1" x2="21" y1="4" y2="4" stroke={color} strokeWidth="3" strokeDasharray={dash} />
    </svg>
  )
}

interface LegendProps {
  /** Hay una corrida abierta con su capa de puntos de calor cercanos. */
  runHotspots?: boolean
  /** Hay una corrida abierta con su capa de estaciones cercanas. */
  runStations?: boolean
}

export function Legend({
  runHotspots = false,
  runStations = false,
}: LegendProps) {
  // Alturas y color de la corrida activa, de la tienda global.
  const activeEntry = useActiveRun()
  const activeRunId = activeEntry?.run.id ?? null
  const activeTrajectories = useRunsStore((state) =>
    activeRunId !== null ? state.trajectoryCache.get(activeRunId) ?? null : null,
  )
  const heights =
    activeEntry && activeTrajectories
      ? [...activeEntry.run.heights_m].sort((a, b) => a - b)
      : []
  const colorIndex = activeEntry?.colorIndex ?? 0
  const forecast = activeTrajectories?.metadata.meteorology === 'forecast'
  return (
    <div className="map-legend" aria-label="Leyenda del mapa">
      <div className="legend-item">
        <span className="legend-symbol legend-hotspot" /> Punto de calor (FIRMS, filtro del mapa)
      </div>
      {runHotspots && (
        <div className="legend-item" title={HELP.runHotspots}>
          <span className="legend-symbol legend-hotspot legend-hotspot-run" /> Punto de calor
          cercano a la corrida (en sus horas)
        </div>
      )}
      <div className="legend-item">
        <span className="legend-symbol station-icon station-fixed">
          <span className="station-diamond" />
        </span>
        Estación fija (SISAIRE)
      </div>
      <div className="legend-item">
        <span className="legend-symbol station-icon station-indicative">
          <span className="station-diamond" />
        </span>
        Estación indicativa (SISAIRE)
      </div>
      {runStations && (
        <div className="legend-item" title={HELP.nearbyStations}>
          <span className="legend-symbol station-icon station-run station-fixed">
            <span className="station-diamond" />
          </span>
          Estación cercana a la corrida (dentro del radio)
        </div>
      )}
      <div className="legend-item">
        <span className="legend-symbol origin-icon" /> Origen seleccionado
      </div>
      {heights.map((height) => (
        <div className="legend-item" key={height}>
          <LineSwatch
            color={trajectoryColor(colorIndex, heights, height)}
            dash={trajectoryDash(heights, height)?.replace(/\d+/g, (n) => String(Number(n) / 2))}
          />
          Trayectoria a {height.toLocaleString('es-CO')} m
        </div>
      ))}
      {heights.length > 0 && (
        <div className="legend-item" title={HELP.arrows}>
          <svg className="legend-symbol" width="22" height="12" viewBox="0 0 16 16" aria-hidden="true">
            <path
              d="M8 1.5 L13.5 13.5 L8 10.5 L2.5 13.5 Z"
              transform="rotate(90 8 8)"
              fill="var(--color-muted)"
              stroke="#fff"
              strokeWidth="1.4"
              strokeLinejoin="round"
            />
          </svg>
          Sentido de avance del aire
        </div>
      )}
      {forecast && (
        <div className="legend-item legend-forecast">
          <span className="badge badge-warning">Pronóstico</span> no es una observación
        </div>
      )}
    </div>
  )
}
