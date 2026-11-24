import type { ReactNode } from 'react'
import { AlertIcon, HistoryIcon, HotspotIcon, OriginIcon, RunIcon, StationIcon, StatusIcon } from './icons'
import { SECTIONS } from './sections'
import type { RailSectionId } from './sections'

interface SidebarRailProps {
  /** Sección abierta; null = colapsado. */
  open: RailSectionId | null
  onToggle: (id: RailSectionId) => void
  badges?: Partial<Record<RailSectionId, ReactNode>>
  sectionErrors?: Partial<Record<RailSectionId, string>>
  alert?: string | null
}

const ICONS: Record<RailSectionId, ReactNode> = {
  origin: <OriginIcon />,
  run: <RunIcon />,
  status: <StatusIcon />,
  history: <HistoryIcon />,
  hotspots: <HotspotIcon />,
  stations: <StationIcon />,
}

/** Nav delgado de iconos. */
export function SidebarRail({ open, onToggle, badges, sectionErrors, alert }: SidebarRailProps) {
  return (
    <nav className="rail" aria-label="Secciones">
      {SECTIONS.map(({ id, label }) => (
        <button
          key={id}
          type="button"
          className={`rail-button${open === id ? ' active' : ''}`}
          title={label}
          aria-label={label}
          aria-expanded={open === id}
          onClick={() => onToggle(id)}
        >
          <span className="rail-icon">
            {ICONS[id]}
            {badges?.[id]}
            {sectionErrors?.[id] && (
              <span
                className="rail-dot rail-dot-error"
                role="img"
                aria-label={`Error en ${label}: ${sectionErrors[id]}`}
                title={sectionErrors[id]}
              />
            )}
          </span>
        </button>
      ))}
      {alert && (
        <span
          className="rail-alert"
          role="img"
          aria-label={`Error de configuración: ${alert}`}
          title={alert}
        >
          <AlertIcon />
        </span>
      )}
    </nav>
  )
}
