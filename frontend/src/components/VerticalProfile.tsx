import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { formatNumber } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'
import type { NodeRef, TrajectoryNode } from '../utils/trajectory'

export interface ProfileSeries {
  height_m: number
  color: string
  dash?: string
  /** Nodos en orden cronológico. */
  nodes: TrajectoryNode[]
}

interface VerticalProfileProps {
  series: ProfileSeries[]
  selected: NodeRef | null
  onSelect: (node: NodeRef) => void
  /** Si se indica, los nodos que cumplen el filtro se marcan con un punto. */
  highlight?: (node: TrajectoryNode) => boolean
}

const HEIGHT = 230
const MARGIN = { top: 14, right: 72, bottom: 34, left: 60 }
const LABEL_GAP = 13

/** Ancho disponible del contenedor (el SVG se dibuja a escala 1:1 para que el texto no se deforme). */
function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const element = ref.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

/** Paso "redondo" (1, 2, 2,5 o 5 × 10^k) para unas `count` divisiones. */
function niceStep(range: number, count: number): number {
  const raw = range / count
  const power = 10 ** Math.floor(Math.log10(raw))
  const factor = [1, 2, 2.5, 5, 10].find((f) => f * power >= raw) ?? 10
  return factor * power
}

const HOUR_STEPS = [1, 2, 3, 6, 12, 24]

function signedHours(value: number): string {
  if (value === 0) return '0 h'
  return `${value > 0 ? '+' : '−'}${Math.abs(value)} h`
}

/** Separa verticalmente las etiquetas directas para que no se monten. */
function spreadLabels(ys: number[], top: number, bottom: number): number[] {
  const order = ys.map((y, index) => ({ y, index })).sort((a, b) => a.y - b.y)
  for (let i = 1; i < order.length; i++) {
    order[i].y = Math.max(order[i].y, order[i - 1].y + LABEL_GAP)
  }
  const overflow = order.length ? order[order.length - 1].y - bottom : 0
  if (overflow > 0) for (const item of order) item.y = Math.max(top, item.y - overflow)
  const result = [...ys]
  for (const item of order) result[item.index] = item.y
  return result
}

export function VerticalProfile({ series, selected, onSelect, highlight }: VerticalProfileProps) {
  const [containerRef, width] = useWidth<HTMLDivElement>()
  const [hoverAge, setHoverAge] = useState<number | null>(null)

  const all = series.flatMap((s) => s.nodes)
  if (all.length === 0) return null

  const ages = [...new Set(all.map((n) => n.age_hours))].sort((a, b) => a - b)
  const minAge = ages[0]
  const maxAge = ages[ages.length - 1]
  const yStep = niceStep(Math.max(...all.map((n) => n.altitude_m), 100), 4)
  const yMax = Math.ceil(Math.max(...all.map((n) => n.altitude_m), 100) / yStep) * yStep

  const plotWidth = Math.max(width - MARGIN.left - MARGIN.right, 50)
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom
  const x = (age: number) =>
    MARGIN.left + (maxAge === minAge ? plotWidth / 2 : ((age - minAge) / (maxAge - minAge)) * plotWidth)
  const y = (altitude: number) => MARGIN.top + plotHeight - (altitude / yMax) * plotHeight

  const span = maxAge - minAge
  const maxTicks = Math.max(2, Math.floor(plotWidth / 70))
  const hourStep = HOUR_STEPS.find((s) => span / s <= maxTicks) ?? Math.ceil(span / maxTicks / 24) * 24
  const xTicks: number[] = []
  for (let t = Math.ceil(minAge / hourStep) * hourStep; t <= maxAge; t += hourStep) xTicks.push(t)
  const yTicks: number[] = []
  for (let v = 0; v <= yMax; v += yStep) yTicks.push(v)

  const nodeAt = (s: ProfileSeries, age: number) => s.nodes.find((n) => n.age_hours === age)
  const selectedNode = selected
    ? series
        .find((s) => s.height_m === selected.height_m)
        ?.nodes.find((n) => n.sequence === selected.sequence)
    : undefined
  const selectedSeries = series.find((s) => s.height_m === selected?.height_m)

  const lastPoints = series.map((s) => s.nodes[s.nodes.length - 1])
  const labelYs = spreadLabels(
    lastPoints.map((n) => y(n.altitude_m)),
    MARGIN.top,
    MARGIN.top + plotHeight,
  )

  function ageFromPointer(event: PointerEvent<SVGRectElement>): number {
    const rect = event.currentTarget.getBoundingClientRect()
    const target = minAge + ((event.clientX - rect.left) / rect.width) * span
    return ages.reduce((best, a) => (Math.abs(a - target) < Math.abs(best - target) ? a : best))
  }

  function handleClick(event: PointerEvent<SVGRectElement>) {
    const age = ageFromPointer(event)
    const rect = event.currentTarget.getBoundingClientRect()
    const pointerY = MARGIN.top + ((event.clientY - rect.top) / rect.height) * plotHeight
    // Se elige la trayectoria cuya altitud a esa hora queda más cerca del puntero.
    let best: TrajectoryNode | undefined
    for (const s of series) {
      const node = nodeAt(s, age)
      if (node && (!best || Math.abs(y(node.altitude_m) - pointerY) < Math.abs(y(best.altitude_m) - pointerY))) {
        best = node
      }
    }
    if (best) onSelect({ height_m: best.height_m, sequence: best.sequence })
  }

  function handleKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    const current = selectedSeries ?? series[0]
    const index = selectedNode ? current.nodes.indexOf(selectedNode) : -1
    let next: TrajectoryNode | undefined
    if (event.key === 'ArrowRight') next = current.nodes[Math.min(index + 1, current.nodes.length - 1)]
    else if (event.key === 'ArrowLeft') next = current.nodes[Math.max(index - 1, 0)]
    else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      const position = series.indexOf(current) + (event.key === 'ArrowUp' ? 1 : -1)
      const other = series[(position + series.length) % series.length]
      next = nodeAt(other, selectedNode?.age_hours ?? other.nodes[0].age_hours) ?? other.nodes[0]
    } else return
    event.preventDefault()
    if (next) onSelect({ height_m: next.height_m, sequence: next.sequence })
  }

  const hoverNodes =
    hoverAge === null
      ? []
      : series.flatMap((s) => {
          const node = nodeAt(s, hoverAge)
          return node ? [{ series: s, node }] : []
        })
  const tooltipLeft = hoverAge === null ? 0 : x(hoverAge)
  const tooltipOnLeft = tooltipLeft > MARGIN.left + plotWidth * 0.6

  return (
    <div className="profile" ref={containerRef}>
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          className="profile-chart"
          role="application"
          tabIndex={0}
          aria-label="Perfil vertical: altitud de cada trayectoria según la hora. Flechas izquierda y derecha para recorrer los nodos; arriba y abajo para cambiar de trayectoria."
          onKeyDown={handleKeyDown}
        >
          {yTicks.map((v) => (
            <g key={`y${v}`}>
              <line
                className="profile-grid"
                x1={MARGIN.left}
                x2={MARGIN.left + plotWidth}
                y1={y(v)}
                y2={y(v)}
              />
              <text className="profile-tick" x={MARGIN.left - 8} y={y(v)} dy="0.32em" textAnchor="end">
                {v.toLocaleString('es-CO')}
              </text>
            </g>
          ))}
          {xTicks.map((t) => (
            <text
              key={`x${t}`}
              className="profile-tick"
              x={x(t)}
              y={MARGIN.top + plotHeight + 16}
              textAnchor="middle"
            >
              {signedHours(t)}
            </text>
          ))}
          <text
            className="profile-axis-title"
            transform={`translate(14 ${MARGIN.top + plotHeight / 2}) rotate(-90)`}
            textAnchor="middle"
          >
            m sobre el terreno
          </text>
          <text
            className="profile-axis-title"
            x={MARGIN.left + plotWidth / 2}
            y={HEIGHT - 2}
            textAnchor="middle"
          >
            Horas desde el inicio de la corrida
          </text>

          {series.map((s) => (
            <path
              key={s.height_m}
              className="profile-line"
              d={s.nodes
                .map((n, i) => `${i ? 'L' : 'M'}${x(n.age_hours).toFixed(1)},${y(n.altitude_m).toFixed(1)}`)
                .join('')}
              stroke={s.color}
              strokeDasharray={s.dash}
            />
          ))}

          {series.map((s, i) => (
            <g key={`label${s.height_m}`}>
              <line
                x1={MARGIN.left + plotWidth + 6}
                x2={MARGIN.left + plotWidth + 18}
                y1={labelYs[i]}
                y2={labelYs[i]}
                stroke={s.color}
                strokeWidth={2}
                strokeDasharray={s.dash ? '4 3' : undefined}
              />
              <text className="profile-label" x={MARGIN.left + plotWidth + 22} y={labelYs[i]} dy="0.32em">
                {s.height_m.toLocaleString('es-CO')} m
              </text>
            </g>
          ))}

          {highlight &&
            series.flatMap((s) =>
              s.nodes.filter(highlight).map((n) => (
                <circle
                  key={`f${s.height_m}-${n.sequence}`}
                  className="profile-match"
                  cx={x(n.age_hours)}
                  cy={y(n.altitude_m)}
                  r={3}
                  fill={s.color}
                />
              )),
            )}

          {hoverAge !== null && (
            <line
              className="profile-crosshair"
              x1={x(hoverAge)}
              x2={x(hoverAge)}
              y1={MARGIN.top}
              y2={MARGIN.top + plotHeight}
            />
          )}
          {hoverNodes.map(({ series: s, node }) => (
            <circle
              key={`h${s.height_m}`}
              className="profile-dot"
              cx={x(node.age_hours)}
              cy={y(node.altitude_m)}
              r={4}
              fill={s.color}
            />
          ))}
          {selectedNode && selectedSeries && (
            <circle
              className="profile-selected"
              cx={x(selectedNode.age_hours)}
              cy={y(selectedNode.altitude_m)}
              r={6}
              fill={selectedSeries.color}
            />
          )}

          <rect
            className="profile-hit"
            x={MARGIN.left}
            y={MARGIN.top}
            width={plotWidth}
            height={plotHeight}
            onPointerMove={(event) => setHoverAge(ageFromPointer(event))}
            onPointerLeave={() => setHoverAge(null)}
            onClick={handleClick}
          />
        </svg>
      )}

      {hoverNodes.length > 0 && hoverAge !== null && (
        <div
          className="profile-tooltip"
          style={
            tooltipOnLeft
              ? { right: width - tooltipLeft + 12, top: MARGIN.top }
              : { left: tooltipLeft + 12, top: MARGIN.top }
          }
        >
          <div className="profile-tooltip-title">
            {signedHours(hoverAge)} · {formatUtc(hoverNodes[0].node.timestamp)}
          </div>
          <div className="profile-tooltip-sub">{formatColombia(hoverNodes[0].node.timestamp)}</div>
          {hoverNodes.map(({ series: s, node }) => (
            <div key={s.height_m} className="profile-tooltip-row">
              <span className="legend-symbol legend-line" style={{ background: s.color }} />
              <span>Inicio {s.height_m.toLocaleString('es-CO')} m</span>
              <strong>{formatNumber(node.altitude_m, 0, 'm')}</strong>
            </div>
          ))}
          <div className="profile-tooltip-sub">Clic para ubicar el nodo en el mapa</div>
        </div>
      )}

      <p className="hint" aria-live="polite">
        {selectedNode && selectedSeries ? (
          <>
            <strong>Nodo seleccionado:</strong> trayectoria de {selectedSeries.height_m.toLocaleString('es-CO')}{' '}
            m · {signedHours(selectedNode.age_hours)} · {formatUtc(selectedNode.timestamp)} · altitud{' '}
            {formatNumber(selectedNode.altitude_m, 0, 'm sobre el terreno')}
          </>
        ) : (
          'Haga clic en un nodo del mapa o en el gráfico para ver dónde está la masa de aire y a qué altura.'
        )}
      </p>
    </div>
  )
}
