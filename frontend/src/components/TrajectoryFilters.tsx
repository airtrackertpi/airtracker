import { useId } from 'react'
import { trajectoryColor, trajectoryDash } from '../config'
import {
  isFilterActive,
  nodeMatches,
  NO_FILTER,
  type TrajectoryFilter,
  type TrajectoryNode,
} from '../utils/trajectory'

interface TrajectoryFiltersProps {
  heights: number[]
  nodes: Map<number, TrajectoryNode[]>
  /** Posición del color de la corrida en RUN_COLORS (para las muestras de línea). */
  colorIndex: number
  boundariesLoaded: boolean
  filter: TrajectoryFilter
  onChange: (filter: TrajectoryFilter) => void
}

function parseHour(text: string): number | null {
  if (text.trim() === '') return null
  const value = Number(text.replace(',', '.'))
  return Number.isFinite(value) ? value : null
}

/** Filtros por trayectoria, departamento y horas; se aplican al mapa, al perfil y a la tabla. */
export function TrajectoryFilters({
  heights,
  nodes,
  colorIndex,
  boundariesLoaded,
  filter,
  onChange,
}: TrajectoryFiltersProps) {
  const id = useId()
  const all = [...nodes.values()].flat()
  const ages = all.map((n) => n.age_hours)
  const minAge = Math.min(...ages)
  const maxAge = Math.max(...ages)

  // Departamentos por los que pasan los nodos, con cuántos nodos tiene cada uno.
  const departments = new Map<string, { name: string; count: number }>()
  for (const node of all) {
    if (!node.department_code || !node.department) continue
    const entry = departments.get(node.department_code)
    if (entry) entry.count += 1
    else departments.set(node.department_code, { name: node.department, count: 1 })
  }
  const departmentOptions = [...departments.entries()].sort((a, b) =>
    a[1].name.localeCompare(b[1].name, 'es'),
  )

  const visibleCount = all.filter((n) => nodeMatches(filter, n)).length

  function toggleHeight(height: number) {
    const hidden = filter.hiddenHeights.includes(height)
      ? filter.hiddenHeights.filter((h) => h !== height)
      : [...filter.hiddenHeights, height]
    // Siempre queda al menos una trayectoria visible.
    if (hidden.length < heights.length) onChange({ ...filter, hiddenHeights: hidden })
  }

  return (
    <div className="filters" role="group" aria-label="Filtros de la corrida">
      <div className="filters-row">
        <span className="filters-label">Trayectorias</span>
        <div className="height-chips">
          {heights.map((h) => {
            const visible = !filter.hiddenHeights.includes(h)
            return (
              <button
                key={h}
                type="button"
                className={visible ? 'chip active' : 'chip'}
                aria-pressed={visible}
                title={visible ? 'Ocultar esta trayectoria' : 'Mostrar esta trayectoria'}
                onClick={() => toggleHeight(h)}
              >
                <svg className="legend-symbol" width="18" height="6" aria-hidden="true">
                  <line
                    x1="1"
                    x2="17"
                    y1="3"
                    y2="3"
                    stroke={trajectoryColor(colorIndex, heights, h)}
                    strokeWidth="3"
                    strokeDasharray={trajectoryDash(heights, h)?.replace(/\d+/g, (n) =>
                      String(Number(n) / 2),
                    )}
                  />
                </svg>
                {h.toLocaleString('es-CO')} m
              </button>
            )
          })}
        </div>
      </div>

      <div className="filters-row">
        <label className="filters-field" htmlFor={`${id}-dep`}>
          <span className="filters-label">Departamento</span>
          <select
            id={`${id}-dep`}
            value={filter.department ?? ''}
            disabled={!boundariesLoaded || departmentOptions.length === 0}
            onChange={(e) => onChange({ ...filter, department: e.target.value || null })}
          >
            <option value="">
              {boundariesLoaded
                ? departmentOptions.length
                  ? 'Todos'
                  : 'Ningún nodo en Colombia'
                : 'Límites del DANE no cargados'}
            </option>
            {departmentOptions.map(([code, { name, count }]) => (
              <option key={code} value={code}>
                {name} ({count} nodos)
              </option>
            ))}
          </select>
        </label>
        <label className="filters-field filters-hour" htmlFor={`${id}-from`}>
          <span className="filters-label">Desde (h)</span>
          <input
            id={`${id}-from`}
            type="number"
            step={1}
            min={minAge}
            max={maxAge}
            placeholder={String(minAge)}
            value={filter.fromHour ?? ''}
            onChange={(e) => onChange({ ...filter, fromHour: parseHour(e.target.value) })}
          />
        </label>
        <label className="filters-field filters-hour" htmlFor={`${id}-to`}>
          <span className="filters-label">Hasta (h)</span>
          <input
            id={`${id}-to`}
            type="number"
            step={1}
            min={minAge}
            max={maxAge}
            placeholder={String(maxAge)}
            value={filter.toHour ?? ''}
            onChange={(e) => onChange({ ...filter, toHour: parseHour(e.target.value) })}
          />
        </label>
        <button
          type="button"
          className="button-secondary"
          disabled={!isFilterActive(filter)}
          onClick={() => onChange(NO_FILTER)}
        >
          Quitar filtros
        </button>
      </div>
      <p className="hint" aria-live="polite">
        {isFilterActive(filter)
          ? `Se muestran ${visibleCount} de ${all.length} nodos en el mapa, el perfil y la tabla.`
          : `${all.length} nodos. Horas desde el inicio: de ${minAge} a ${maxAge}.`}
      </p>
    </div>
  )
}
