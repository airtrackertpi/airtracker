import type { ReactNode } from 'react'
import { SidebarRail } from './SidebarRail'
import { SECTIONS } from './sections'
import type { RailSectionId } from './sections'
import '@/modules/shared/Sidebar/Sidebar.css'

interface SidebarProps {
  /** Sección abierta; null = colapsado. */
  open: RailSectionId | null
  onToggle: (id: RailSectionId) => void
  content: Partial<Record<RailSectionId, ReactNode>>
  badges?: Partial<Record<RailSectionId, ReactNode>>
  sectionErrors?: Partial<Record<RailSectionId, string>>
  alert?: string | null
  /** Aviso global visible al expandir (el error en el icono lo cubre colapsado). */
  notice?: ReactNode
}

/** Barra lateral: rail de iconos más el contenido de la sección abierta. */
export function Sidebar({ open, onToggle, content, badges, sectionErrors, alert, notice }: SidebarProps) {
  return (
    <aside className="sidebar">
      <SidebarRail open={open} onToggle={onToggle} badges={badges} sectionErrors={sectionErrors} alert={alert} />
      <div className="rail-content" hidden={open === null}>
        {notice}
        {SECTIONS.map(({ id }) => (
          <div key={id} hidden={open !== id}>
            {content[id]}
          </div>
        ))}
      </div>
    </aside>
  )
}
