import { trajectoryColor } from '../config'

export function Legend({ heights }: { heights: number[] }) {
  return (
    <div className="map-legend" aria-label="Leyenda del mapa">
      <div className="legend-item">
        <span className="legend-symbol legend-hotspot" /> Foco de calor (FIRMS)
      </div>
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
      <div className="legend-item">
        <span className="legend-symbol origin-icon" /> Origen seleccionado
      </div>
      {heights.map((height) => (
        <div className="legend-item" key={height}>
          <span
            className="legend-symbol legend-line"
            style={{ background: trajectoryColor(heights, height) }}
          />
          Trayectoria a {height.toLocaleString('es-CO')} m
        </div>
      ))}
    </div>
  )
}
