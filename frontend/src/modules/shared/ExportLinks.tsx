import { useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { HELP } from '@/help'
import { InfoTip } from '@/modules/shared/InfoTip'

const FORMATS = [
  {
    format: 'shp',
    label: 'Shapefile',
    title:
      'Shapefile (.zip): trayectorias, nodos, estaciones SISAIRE, tabla de mediciones y puntos de calor FIRMS',
  },
  {
    format: 'kmz',
    label: 'KMZ',
    title: 'KMZ para Google Earth (estaciones con mediciones y puntos de calor FIRMS)',
  },
  {
    format: 'geojson',
    label: 'GeoJSON',
    title: 'GeoJSON con trayectorias, nodos, estaciones SISAIRE, mediciones y puntos de calor FIRMS',
  },
] as const

export type ExportFormat = (typeof FORMATS)[number]['format']

/** Botones de descarga en Shapefile, KMZ y GeoJSON; href da la URL de cada formato. */
export function ExportFormatLinks({ href }: { href: (format: ExportFormat) => string }) {
  return (
    <>
      {FORMATS.map(({ format, label, title }) => (
        <a key={format} className="button-secondary export-link" href={href(format)} title={title} download>
          ⬇ {label}
        </a>
      ))}
    </>
  )
}

/** Contenido de una exportación ya descargada, con el nombre sugerido por el servidor. */
interface DownloadedExport {
  content: Blob
  suggestedName: string
}

/** Nombre del archivo que anuncia el encabezado Content-Disposition (RFC 6266). */
function nameFromDisposition(disposition: string | null): string {
  const encoded = /filename\*=(?:UTF-8|utf-8)''"?([^";]+)"?/.exec(disposition ?? '')
  if (encoded) return decodeURIComponent(encoded[1].trim())
  const plain = /filename="?([^";]+)"?/i.exec(disposition ?? '')
  return plain ? plain[1].trim() : ''
}

/** Pide la exportación al servidor y devuelve su contenido con el nombre sugerido. */
async function fetchExport(url: string): Promise<DownloadedExport> {
  let response: Response
  try {
    response = await fetch(url)
  } catch {
    throw new Error('No fue posible conectar con el servidor de Air Tracker.')
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null
    throw new Error(body?.detail ?? `El servidor respondió con un error (${response.status}).`)
  }
  return {
    content: await response.blob(),
    suggestedName: nameFromDisposition(response.headers.get('Content-Disposition')),
  }
}

/** Guarda el archivo ya descargado con el nombre escrito por el usuario. */
function saveExport(content: Blob, name: string): void {
  const url = URL.createObjectURL(content)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

/** Estado del panel del menú mientras se prepara el archivo, se nombra o falla. */
type Naming =
  | { phase: 'preparing' }
  | { phase: 'naming'; file: DownloadedExport; name: string }
  | { phase: 'error'; message: string }

/** Descarga de una corrida completada: elige formato, nombra el archivo y guarda. */
interface ExportLinksProps {
  runId: number
  simulated: boolean
  /** Mientras se descargan las mediciones, los archivos llevan solo las disponibles. */
  measurementsPending: boolean
  /** Radios elegidos (hotspots_km y stations_km), sin el "?"; vacío: por defecto. */
  exportQuery: string
}

export function ExportLinks({
  runId,
  simulated,
  measurementsPending,
  exportQuery,
}: ExportLinksProps) {
  const menu = useRef<HTMLDetailsElement>(null)
  const [naming, setNaming] = useState<Naming | null>(null)

  function close(): void {
    setNaming(null)
    menu.current?.removeAttribute('open')
  }

  async function choose(format: ExportFormat): Promise<void> {
    const query = exportQuery ? `?${exportQuery}` : ''
    setNaming({ phase: 'preparing' })
    try {
      const file = await fetchExport(`/api/runs/${runId}/export/${format}/${query}`)
      setNaming({ phase: 'naming', file, name: file.suggestedName })
    } catch (error) {
      setNaming({
        phase: 'error',
        message: error instanceof Error ? error.message : 'Ocurrió un error inesperado.',
      })
    }
  }

  function confirm(event: FormEvent): void {
    event.preventDefault()
    if (naming?.phase !== 'naming') return
    const name = naming.name.trim()
    if (!name) return
    saveExport(naming.file.content, name)
    close()
  }

  const notes: ReactNode[] = [
    ...(simulated ? [<span key="simulada" className="hint export-note">Archivos de una corrida simulada</span>] : []),
    ...(measurementsPending
      ? [<span key="mediciones" className="hint export-note">Mediciones SISAIRE en descarga: incompletas</span>]
      : []),
  ]

  return (
    <details
      className="export-menu"
      ref={menu}
      onToggle={(event) => {
        if (!event.currentTarget.open) setNaming(null)
      }}
    >
      <summary
        className="button-secondary export-menu-button"
        title="Descargar los resultados de esta corrida"
      >
        ⬇ Descargar
      </summary>
      <div className="export-menu-list" aria-label="Formatos de descarga">
        {notes.length > 0 && (
          <div className="export-menu-notes">
            {notes}
          </div>
        )}
        {FORMATS.map(({ format, label, title }) => (
          <button
            key={format}
            type="button"
            className="export-menu-item"
            title={title}
            onClick={() => choose(format)}
          >
            ⬇ {label}
          </button>
        ))}
        {naming && (
          <div className="export-naming">
            {naming.phase === 'preparing' && <p className="hint">Preparando el archivo…</p>}
            {naming.phase === 'error' && <p className="notice">{naming.message}</p>}
            {naming.phase === 'naming' && (
              <form onSubmit={confirm}>
                <label>
                  <span className="label-text">
                    Nombre del archivo
                    <InfoTip label="nombre del archivo sugerido">{HELP.download}</InfoTip>
                  </span>
                  <input
                    type="text"
                    value={naming.name}
                    autoFocus
                    onChange={(event) => setNaming({ ...naming, name: event.target.value })}
                  />
                </label>
                <div className="export-naming-actions">
                  <button type="submit" className="button-secondary" disabled={!naming.name.trim()}>
                    ⬇ Guardar
                  </button>
                  <button type="button" className="link-button" onClick={close}>
                    Cancelar
                  </button>
                </div>
              </form>
            )}
          </div>
        )}
      </div>
    </details>
  )
}
