export type PopupRow = [label: string, value: string]

/**
 * Contenido de una ventana emergente como nodos DOM (no HTML en texto), para
 * que ningún dato externo, como un nombre de estación, se interprete como HTML.
 */
export interface PopupLink {
  href: string
  label: string
}

export function popupContent(
  title: string,
  rows: PopupRow[],
  note?: string,
  link?: PopupLink,
): HTMLElement {
  const container = document.createElement('div')
  container.className = 'popup'

  const heading = document.createElement('div')
  heading.className = 'popup-title'
  heading.textContent = title
  container.append(heading)

  const table = document.createElement('table')
  for (const [label, value] of rows) {
    const row = table.insertRow()
    const header = document.createElement('th')
    header.textContent = label
    const cell = row.insertCell()
    cell.textContent = value
    row.prepend(header)
  }
  container.append(table)

  // Solo enlaces HTTPS: el destino viene de una fuente externa.
  if (link && link.href.startsWith('https://')) {
    const anchor = document.createElement('a')
    anchor.className = 'popup-link'
    anchor.href = link.href
    anchor.target = '_blank'
    anchor.rel = 'noopener noreferrer'
    anchor.textContent = link.label
    container.append(anchor)
  }

  if (note) {
    const footer = document.createElement('div')
    footer.className = 'popup-note'
    footer.textContent = note
    container.append(footer)
  }
  return container
}

export function formatCoordinates(latitude: number, longitude: number): string {
  return `${latitude.toFixed(4)}, ${longitude.toFixed(4)}`
}

export function formatNumber(value: number | null, decimals: number, unit = ''): string {
  if (value === null || Number.isNaN(value)) return 'Sin dato'
  const text = value.toLocaleString('es-CO', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
  return unit ? `${text} ${unit}` : text
}
