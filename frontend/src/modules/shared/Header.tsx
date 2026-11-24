import { useState } from 'react'
import type { AppConfig } from '@/api/types'
import { CloseIcon } from '@/modules/shared/Sidebar/icons'

const DISCLAIMER_KEY = 'airtracker.disclaimerClosed'

function ModeBadges({ config }: { config: AppConfig }) {
  return (
    <ul className="mode-badges" aria-label="Estado de las fuentes de datos">
      {config.hysplit.mode === 'mock' && (
        <li className="badge badge-warning" title="Las trayectorias no provienen de NOAA">
          HYSPLIT simulado
        </li>
      )}
      {config.sisaire.mode === 'fixture' && (
        <li className="badge badge-warning" title="Estaciones de ejemplo, no reales">
          Estaciones de ejemplo
        </li>
      )}
      {!config.firms.configured && (
        <li className="badge badge-error" title="Falta FIRMS_MAP_KEY en el servidor">
          FIRMS sin configurar
        </li>
      )}
    </ul>
  )
}

export function Header({ config }: { config: AppConfig | null }) {
  return (
    <header className="app-header">
      <div className="brand">
        <img src="/favicon.svg" alt="" width={32} height={32} />
        <div>
          <h1>Air Tracker</h1>
          <p>Trayectorias HYSPLIT, puntos de calor FIRMS y estaciones SISAIRE</p>
        </div>
      </div>
      {config && <ModeBadges config={config} />}
    </header>
  )
}

export function Disclaimer() {
  const [closed, setClosed] = useState(() => {
    try {
      return window.localStorage.getItem(DISCLAIMER_KEY) === '1'
    } catch {
      return false
    }
  })
  if (closed) return null
  return (
    <div className="disclaimer" role="note">
      <p>
        <strong>Herramienta informativa.</strong> Air Tracker superpone datos de NOAA (HYSPLIT),
        NASA (FIRMS) e IDEAM (SISAIRE). No constituye un pronunciamiento oficial del IDEAM ni
        establece relaciones de causa entre las capas; la interpretación corresponde al usuario.
      </p>
      <button
        type="button"
        className="disclaimer-close"
        title="Cerrar aviso"
        aria-label="Cerrar el aviso de responsabilidad"
        onClick={() => {
          setClosed(true)
          try {
            window.localStorage.setItem(DISCLAIMER_KEY, '1')
          } catch {
            // Sin almacenamiento del navegador el aviso vuelve al recargar.
          }
        }}
      >
        <CloseIcon />
      </button>
    </div>
  )
}
