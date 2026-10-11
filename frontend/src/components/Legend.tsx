import { TRAJECTORY_COLORS } from '../config'

export function Legend({ heights }: { heights: number[] }) {
  return (
    <div className="map-legend" aria-label="Leyenda del mapa">
      <div className="legend-item">
        <span className="legend-symbol legend-hotspot" /> Foco de calor (FIRMS)
      </div>
      <div className="legend-item">
        <span className="legend-symbol station-icon station-active" /> Estación activa
      </div>
      <div className="legend-item">
        <span className="legend-symbol station-icon station-inactive" /> Estación no activa
      </div>
      <div className="legend-item">
        <span className="legend-symbol origin-icon" /> Origen seleccionado
      </div>
      {heights.map((height, index) => (
        <div className="legend-item" key={height}>
          <span
            className="legend-symbol legend-line"
            style={{ background: TRAJECTORY_COLORS[index % TRAJECTORY_COLORS.length] }}
          />
          Trayectoria a {height.toLocaleString('es-CO')} m
        </div>
      ))}
    </div>
  )
}
