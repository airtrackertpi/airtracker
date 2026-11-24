import { useEffect, useState } from 'react'
import { SECTIONS } from './sections'
import type { RailSectionId } from './sections'

const SECTION_KEY = 'airtracker.railSection'

/** Sección abierta del rail, recordada en localStorage; null = colapsado. */
export function useRailSection() {
  const [open, setOpen] = useState<RailSectionId | null>(() => {
    try {
      const value = window.localStorage.getItem(SECTION_KEY)
      return SECTIONS.find((section) => section.id === value)?.id ?? null
    } catch {
      return null
    }
  })
  // Al colapsar se borra la sección recordada.
  useEffect(() => {
    try {
      if (open === null) window.localStorage.removeItem(SECTION_KEY)
      else window.localStorage.setItem(SECTION_KEY, open)
    } catch {
      // Sin almacenamiento del navegador la sección abierta solo dura hasta recargar.
    }
  }, [open])
  const toggle = (id: RailSectionId) => setOpen((current) => (current === id ? null : id))
  return { open, setOpen, toggle }
}
