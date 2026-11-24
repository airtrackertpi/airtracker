import { useId, useRef, useState, type CSSProperties, type ReactNode } from 'react'

const BOX_WIDTH = 280
const MARGIN = 8

interface InfoTipProps {
  /** Tema de la ayuda, para lectores de pantalla ("Ayuda: <label>"). */
  label: string
  children: ReactNode
}

/**
 * Ícono "?" con una explicación breve. Se abre al pasar el mouse, al recibir
 * el foco o al tocarlo, y se cierra con Escape. Usa posición fija para que el
 * panel lateral (con desplazamiento) no lo recorte.
 */
export function InfoTip({ label, children }: InfoTipProps) {
  const id = useId()
  const button = useRef<HTMLButtonElement>(null)
  const [style, setStyle] = useState<CSSProperties | null>(null)

  function show() {
    const rect = button.current?.getBoundingClientRect()
    if (!rect) return
    const left = Math.min(
      Math.max(MARGIN, rect.left - 12),
      window.innerWidth - BOX_WIDTH - MARGIN,
    )
    const below = rect.bottom + 6
    // Si no cabe debajo, se muestra encima del ícono.
    const placeAbove = below + 160 > window.innerHeight
    setStyle(
      placeAbove
        ? { left, bottom: window.innerHeight - rect.top + 6, width: BOX_WIDTH }
        : { left, top: below, width: BOX_WIDTH },
    )
  }

  const hide = () => setStyle(null)

  return (
    <span className="infotip" onMouseEnter={show} onMouseLeave={hide}>
      <button
        ref={button}
        type="button"
        className="infotip-icon"
        aria-label={`Ayuda: ${label}`}
        aria-describedby={style ? id : undefined}
        onFocus={show}
        onBlur={hide}
        onClick={() => (style ? hide() : show())}
        onKeyDown={(event) => event.key === 'Escape' && hide()}
      >
        ?
      </button>
      {style && (
        <span role="tooltip" id={id} className="infotip-box" style={style}>
          {children}
        </span>
      )}
    </span>
  )
}
