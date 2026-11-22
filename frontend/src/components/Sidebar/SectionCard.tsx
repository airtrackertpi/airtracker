import type { ReactNode } from 'react'
import { CloseIcon } from './icons'

interface SectionCardProps {
  title: ReactNode
  onClose: () => void
  children: ReactNode
}

/** Panel de la sección abierta: encabezado de tarjeta con botón de cerrar. */
export function SectionCard({ title, onClose, children }: SectionCardProps) {
  return (
    <section className="section-card">
      <header className="section-card-header">
        <h2>{title}</h2>
        <button
          type="button"
          className="section-card-close"
          title="Cerrar sección"
          aria-label="Cerrar sección"
          onClick={onClose}
        >
          <CloseIcon />
        </button>
      </header>
      <div className="section-card-body">{children}</div>
    </section>
  )
}
