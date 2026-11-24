import { useEffect, useId, useState, type KeyboardEvent } from 'react'
import { errorMessage, isAbortError } from '@/api/client'
import { api } from '@/api/endpoints'
import type { Municipality } from '@/api/types'
import { HELP } from '@/help'
import { InfoTip } from '@/modules/shared/InfoTip'

const MIN_LENGTH = 2
const DEBOUNCE_MS = 250

function typeLabel(type: string): string | null {
  if (!type || type === 'MUNICIPIO') return null
  return type.charAt(0) + type.slice(1).toLowerCase()
}

interface MunicipalitySearchProps {
  onSelect: (municipality: Municipality) => void
}

/** Campo con autocompletado de municipios del DANE (sin distinguir tildes). */
export function MunicipalitySearch({ onSelect }: MunicipalitySearchProps) {
  const [text, setText] = useState('')
  // Término que dispara la búsqueda; no cambia al elegir una opción.
  const [term, setTerm] = useState('')
  const [results, setResults] = useState<Municipality[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const listId = useId()

  useEffect(() => {
    const query = term.trim()
    if (query.length < MIN_LENGTH) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      setLoading(true)
      api
        .searchMunicipalities(query, controller.signal)
        .then((data) => {
          setResults(data.results)
          setActive(data.results.length > 0 ? 0 : -1)
          setOpen(true)
          setError(null)
          setLoading(false)
        })
        .catch((caught: unknown) => {
          if (isAbortError(caught)) return
          setError(errorMessage(caught))
          setLoading(false)
        })
    }, DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [term])

  function change(value: string) {
    setText(value)
    setTerm(value)
    if (value.trim().length < MIN_LENGTH) {
      setResults([])
      setOpen(false)
    }
  }

  function choose(municipality: Municipality) {
    setText(municipality.name)
    setOpen(false)
    onSelect(municipality)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown' && results.length > 0) {
      event.preventDefault()
      setOpen(true)
      setActive((index) => (index + 1) % results.length)
    } else if (event.key === 'ArrowUp' && results.length > 0) {
      event.preventDefault()
      setActive((index) => (index <= 0 ? results.length - 1 : index - 1))
    } else if (event.key === 'Enter' && open && results[active]) {
      event.preventDefault()
      choose(results[active])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  const optionId = (index: number) => `${listId}-opcion-${index}`

  return (
    <div className="combobox">
      <label>
        <span className="label-text">
          Municipio <InfoTip label="búsqueda de municipios">{HELP.municipality}</InfoTip>
        </span>
        <input
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listId}
          aria-activedescendant={open && active >= 0 ? optionId(active) : undefined}
          autoComplete="off"
          value={text}
          placeholder="Ej.: Villavicencio, Bogotá, Rionegro Antioquia"
          onChange={(e) => change(e.target.value)}
          onKeyDown={handleKeyDown}
          onFocus={() => results.length > 0 && setOpen(true)}
          onBlur={() => setOpen(false)}
        />
      </label>
      {open && (
        <ul className="combobox-list" role="listbox" id={listId}>
          {results.length === 0 && <li className="combobox-empty">Sin resultados.</li>}
          {results.map((municipality, index) => (
            <li
              key={municipality.dane_code}
              id={optionId(index)}
              role="option"
              aria-selected={index === active}
              className={index === active ? 'active' : undefined}
              // mousedown en lugar de click: se elige antes de que el campo pierda el foco.
              onMouseDown={(e) => {
                e.preventDefault()
                choose(municipality)
              }}
              onMouseEnter={() => setActive(index)}
            >
              <span>{municipality.name}</span>
              <small>
                {municipality.department}
                {typeLabel(municipality.type) && ` · ${typeLabel(municipality.type)}`}
              </small>
            </li>
          ))}
        </ul>
      )}
      {loading && <p className="hint">Buscando…</p>}
      {error && <p className="field-error">{error}</p>}
      <p className="hint">
        Escriba al menos {MIN_LENGTH} letras. Puede agregar el departamento para distinguir
        municipios con el mismo nombre.
      </p>
    </div>
  )
}
