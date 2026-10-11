import type { AppConfig } from '../api/types'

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
          <p>Trayectorias HYSPLIT, focos de calor FIRMS y estaciones SISAIRE</p>
        </div>
      </div>
      {config && <ModeBadges config={config} />}
    </header>
  )
}

export function Disclaimer() {
  return (
    <div className="disclaimer" role="note">
      <strong>Herramienta informativa.</strong> Air Tracker superpone datos de NOAA (HYSPLIT),
      NASA (FIRMS) e IDEAM (SISAIRE). No constituye un pronunciamiento oficial del IDEAM ni
      establece relaciones de causa entre las capas; la interpretación corresponde al usuario.
    </div>
  )
}
