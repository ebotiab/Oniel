// Índice de búsqueda del visor: estaciones, otros puntos de la red y líneas, por nombre o por código de Adif,
// y las entradas del glosario.
// Se construye en el cliente a partir del índice de la red (index.json), así que funciona igual sin API.

import type { LineSummary, NetworkOut, NodeKind } from '../data/types'
import { conceptos, terminos } from '../panel/glosario'
import { formatLength, lineKind, lineLabel, parentOf } from './state'

export type SearchTarget = { type: 'nodo'; id: string } | { type: 'linea'; id: string } | { type: 'glosario'; id: string | null }

export interface SearchEntry {
  key: string
  target: SearchTarget
  name: string
  /** Segunda línea del resultado: qué es y dónde está, en palabras del visitante. */
  detail: string
  adifCode: string | null
  /** Las estaciones principales van antes que los apeaderos a igualdad de coincidencia. */
  weight: number
  words: string[]
  text: string
}

export interface SearchHit {
  entry: SearchEntry
  /** La consulta ha coincidido con el código de Adif y no con el nombre: el resultado lo enseña. */
  byCode: boolean
}

export type SearchScope = 'todo' | 'nodos'

const NODE_KIND: Record<NodeKind, string> = {
  estacion: 'Estación',
  paet: 'Puesto de adelantamiento (PAET)',
  pb: 'Puesto de banalización',
  bifurcacion: 'Bifurcación',
  cambiador: 'Cambiador de ancho',
  referencia: 'Punto de referencia',
}

/** Minúsculas, sin acentos ni signos: «Alcázar de San Juan» → «alcazar de san juan». */
export function normalize(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

function joinNames(names: string[]): string {
  if (names.length <= 1) return names.join('')
  return `${names.slice(0, -1).join(', ')} y ${names[names.length - 1]}`
}

function lineEntry(line: LineSummary): SearchEntry {
  const text = normalize(line.name)
  return {
    key: `linea:${line.id}`,
    target: { type: 'linea', id: line.id },
    name: lineLabel(line),
    detail: `${line.bypass_of ? 'Baipás' : line.link_of ? 'Enlace' : 'Línea'} ${lineKind(line) === 'alta velocidad' ? 'de alta velocidad' : 'convencional'} · ${formatLength(line.length_km)}`,
    adifCode: null,
    // Un baipás o un enlace cuelga de su línea: se encuentra por su nombre, detrás de las líneas, y no se ofrece sin escribir.
    weight: parentOf(line) ? 1 : 0,
    words: text.split(' '),
    text,
  }
}

function glossaryEntry(id: string | null, name: string, detail: string): SearchEntry {
  const text = normalize(name)
  return { key: `glosario:${id ?? ''}`, target: { type: 'glosario', id }, name, detail, adifCode: null, weight: 0, words: text.split(' '), text }
}

/** El glosario entero: lo que el buscador ofrece sin escribir, tras las líneas. */
export const GLOSSARY_ENTRY = glossaryEntry(null, 'Glosario', 'Qué significa cada término y cómo circulan los trenes')

/** Estaciones y otros puntos primero, después las líneas y después el glosario. */
const TYPE_ORDER: Record<SearchTarget['type'], number> = { nodo: 0, linea: 1, glosario: 2 }

export function buildIndex(network: NetworkOut, scope: SearchScope = 'todo'): SearchEntry[] {
  const lineById = new Map(network.lines.map((l) => [l.id, l]))
  // Un nodo común a varias líneas aparece una vez por línea en la red: aquí es un solo resultado.
  const nodes = new Map<string, SearchEntry & { lines: string[] }>()
  for (const n of network.nodes) {
    const line = lineById.get(n.line_id)
    const found = nodes.get(n.id)
    if (found) {
      if (line) found.lines.push(lineLabel(line))
      if (n.rank === 'principal') found.weight = 0
      continue
    }
    const text = normalize(n.name)
    nodes.set(n.id, {
      key: `nodo:${n.id}`,
      target: { type: 'nodo', id: n.id },
      name: n.name,
      detail: NODE_KIND[n.kind],
      adifCode: n.adif_code,
      weight: n.rank === 'principal' ? 0 : 1,
      words: text.split(' '),
      text,
      lines: line ? [lineLabel(line)] : [],
    })
  }
  const entries: SearchEntry[] = []
  for (const { lines, ...entry } of nodes.values()) {
    entries.push({ ...entry, detail: lines.length ? `${entry.detail} · ${joinNames(lines)}` : entry.detail })
  }
  if (scope === 'todo') {
    for (const l of network.lines) entries.push(lineEntry(l))
    entries.push(GLOSSARY_ENTRY)
    for (const c of conceptos) entries.push(glossaryEntry(c.id, c.titulo, 'Glosario · cómo funciona'))
    for (const t of terminos) entries.push(glossaryEntry(t.id, t.nombre, 'Glosario'))
  }
  return entries
}

/** 0: el nombre empieza por la consulta; 1: alguna palabra empieza por ella; 2: la contiene; null: no coincide. */
function nameScore(entry: SearchEntry, tokens: string[], query: string): number | null {
  if (entry.text.startsWith(query)) return 0
  let score = 1
  for (const t of tokens) {
    if (entry.words.some((w) => w.startsWith(t))) continue
    if (!entry.text.includes(t)) return null
    score = 2
  }
  return score
}

/** Resultados ordenados: mejor coincidencia primero y, a igualdad, estaciones principales y orden alfabético. */
export function search(index: SearchEntry[], raw: string, limit = 8): SearchHit[] {
  const query = normalize(raw)
  if (!query) return []
  const tokens = query.split(' ')
  const isCode = /^\d+$/.test(query)
  const hits: { hit: SearchHit; score: number }[] = []
  for (const entry of index) {
    const byName = nameScore(entry, tokens, query)
    if (byName !== null) hits.push({ hit: { entry, byCode: false }, score: byName })
    else if (isCode && entry.adifCode?.startsWith(query)) hits.push({ hit: { entry, byCode: true }, score: entry.adifCode === query ? 0 : 1 })
  }
  hits.sort(
    (a, b) =>
      a.score - b.score ||
      a.hit.entry.weight - b.hit.entry.weight ||
      TYPE_ORDER[a.hit.entry.target.type] - TYPE_ORDER[b.hit.entry.target.type] ||
      // El guion de «Valladolid-Campo Grande» y el espacio de «Valladolid Universidad»
      // separan palabras por igual al ordenar por el nombre de la estación.
      a.hit.entry.name.localeCompare(b.hit.entry.name, 'es', { ignorePunctuation: true }),
  )
  return hits.slice(0, limit).map((h) => h.hit)
}
