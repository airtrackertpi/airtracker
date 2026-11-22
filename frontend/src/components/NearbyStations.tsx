import { useEffect, useRef } from 'react'
import type { RunStationCollection, RunStationProperties } from '../api/types'
import { formatNumber } from '../utils/popup'
import { formatColombia, formatUtc } from '../utils/time'

const SOURCE_LABELS: Record<string, string> = {
  open_data: 'datos.gov.co',
  portal: 'portal SISAIRE',
}

function sourcesOf(station: RunStationProperties): string {
  const sources = new Set(Object.values(station.series).flatMap((s) => s.sources))
  return [...sources].map((s) => SOURCE_LABELS[s] ?? s).join(', ') || '—'
}

function countOf(station: RunStationProperties, pollutant: string): number {
  return station.series[pollutant]?.values.length ?? 0
}

function MeasurementTable({ station }: { station: RunStationProperties }) {
  const pollutants = station.pollutants.filter((p) => countOf(station, p) > 0)
  if (pollutants.length === 0) {
    return <p className="hint">SISAIRE no tiene mediciones de esta estación en el periodo.</p>
  }
  const byHour = new Map<string, Record<string, number>>()
  for (const pollutant of pollutants) {
    for (const [time, value] of station.series[pollutant].values) {
      byHour.set(time, { ...byHour.get(time), [pollutant]: value })
    }
  }
  const hours = [...byHour.keys()].sort()
  return (
    <div className="points-scroll">
      <table className="attr-grid">
        <thead>
          <tr>
            <th scope="col">Fecha y hora (UTC)</th>
            <th scope="col">Hora Colombia</th>
            {pollutants.map((p) => (
              <th scope="col" key={p}>
                {p} ({station.series[p].unit})
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hours.map((time) => (
            <tr key={time}>
              <td>{formatUtc(time).replace(' UTC', '')}</td>
              <td>{formatColombia(time).replace(' hora Colombia', '')}</td>
              {pollutants.map((p) => (
                <td key={p}>{formatNumber(byHour.get(time)?.[p] ?? null, 1)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Status({ data }: { data: RunStationCollection }) {
  const { metadata } = data
  if (metadata.status === 'loading' || metadata.status === 'pending') {
    return (
      <p className="notice" role="status">
        Descargando mediciones de SISAIRE (faltan {metadata.missing_days} días-estación). Las del
        año en curso se consultan en el portal SISAIRE y pueden tardar uno o dos minutos.
      </p>
    )
  }
  if (metadata.status === 'error') {
    return (
      <p className="alert alert-error" role="alert">
        No se pudieron descargar todas las mediciones: {metadata.error} Se muestran las disponibles;
        vuelva a abrir la corrida más tarde para reintentar.
      </p>
    )
  }
  return null
}

interface NearbyStationsProps {
  data: RunStationCollection | null
  error: string | null
  /** Se consulta otro radio; se muestran las del anterior mientras llega. */
  refreshing: boolean
  /** Estación cuyos valores se muestran (elegida aquí o en el mapa). */
  selectedCode: string | null
  onSelect: (code: string | null) => void
}

export function NearbyStations({
  data,
  error,
  refreshing,
  selectedCode,
  onSelect,
}: NearbyStationsProps) {
  const detailRef = useRef<HTMLHeadingElement>(null)
  const stations = data?.features.map((f) => f.properties) ?? []
  // Si la estación quedó fuera del radio, no hay nada que mostrar.
  const selected = stations.find((s) => s.code === selectedCode) ?? null
  const selectedVisible = selected?.code ?? null

  // Al elegir una estación (en la tabla o en el mapa) se desplaza la vista a sus valores.
  useEffect(() => {
    if (selectedVisible) detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [selectedVisible])

  if (error) return <p className="alert alert-error">{error}</p>
  if (!data) return <p className="hint">Buscando estaciones cercanas…</p>
  const { metadata } = data

  return (
    <>
      <Status data={data} />
      {refreshing && (
        <p className="hint" role="status">
          Actualizando las estaciones con el nuevo radio…
        </p>
      )}
      <p className="hint">
        {stations.length} estaciones a menos de {metadata.buffer_km.toLocaleString('es-CO')} km de
        la trayectoria (el radio se ajusta en «Estado de la corrida»; en el mapa se resaltan con
        borde oscuro) · mediciones de {formatUtc(metadata.window_start)} a{' '}
        {formatUtc(metadata.window_end)}. La cercanía es un criterio espacial; no implica relación
        causal. Valores tal como los publica SISAIRE (los del año en curso pueden ser preliminares).
      </p>
      {stations.length > 0 && (
        <div className="points-scroll">
          <table className="attr-grid">
            <thead>
              <tr>
                <th scope="col">Estación</th>
                <th scope="col">Distancia</th>
                <th scope="col">Tipo</th>
                <th scope="col">Mediciones horarias</th>
                <th scope="col">Fuente</th>
                <th scope="col">
                  <span className="visually-hidden">Acciones</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {stations.map((s) => (
                <tr key={s.code} className={s.code === selectedCode ? 'selected' : undefined}>
                  <td>
                    {s.name}
                    <br />
                    <small>
                      {s.code} · {s.municipality}
                    </small>
                  </td>
                  <td>{formatNumber(s.distance_km, 1, 'km')}</td>
                  <td>{s.station_type || '—'}</td>
                  <td>{s.pollutants.map((p) => `${p}: ${countOf(s, p)}`).join(' · ') || '—'}</td>
                  <td>{sourcesOf(s)}</td>
                  <td>
                    <button
                      type="button"
                      className="link-button"
                      aria-pressed={s.code === selectedCode}
                      onClick={() => onSelect(s.code === selectedCode ? null : s.code)}
                    >
                      {s.code === selectedCode ? 'Ocultar' : 'Ver valores'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected && (
        <>
          <h4 ref={detailRef} className="station-detail-title">
            {selected.name} ({selected.code}){' '}
            {selected.detail_url.startsWith('https://') && (
              <a href={selected.detail_url} target="_blank" rel="noopener noreferrer">
                Ficha técnica
              </a>
            )}
          </h4>
          <MeasurementTable station={selected} />
        </>
      )}
    </>
  )
}
