export type RailSectionId = 'origin' | 'run' | 'results' | 'hotspots' | 'stations'

/** Secciones del rail, en el orden del flujo de trabajo del técnico. */
export const SECTIONS: { id: RailSectionId; label: string }[] = [
  { id: 'origin', label: 'Ubicación de origen' },
  { id: 'run', label: 'Corrida HYSPLIT' },
  { id: 'results', label: 'Resultados' },
  { id: 'hotspots', label: 'Puntos de calor (FIRMS)' },
  { id: 'stations', label: 'Estaciones SISAIRE' },
]
