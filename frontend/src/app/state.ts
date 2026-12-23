import type { CoverageOut, LineSummary, Operator, SegmentOut } from '../data/types.ts'
import { annotationLayer, layerByRoute } from './annotationLayers.ts'
import { scenarioFromCode } from '../routing/scenario.ts'
import type { Franja } from './meta.ts'

/** Lo seleccionado: un tramo, un nodo o una anotación con ficha propia (un proyecto), con su tipo. */
export type Selection = { type: 'tramo'; id: string } | { type: 'nodo'; id: string } | { type: 'anotacion'; kind: string; id: string } | null

export interface Route {
  selection: Selection
  simulacion: boolean
  /** Línea a la vista en el panel cuando no hay nada seleccionado; sin ella, la vista de la red. */
  linea?: string | null
  /** La guía de inicio está abierta. */
  guia?: boolean
  /** La página «Cobertura y fuentes» está abierta. */
  cobertura?: boolean
  /** Escenario abierto desde la URL, como cadena corta (`frontend/src/routing/scenario.ts`). */
  escenario?: string
  /** El día y la franja del cierre simulado, cuando la dirección los lleva. */
  franja?: Franja
  /** El comparador de recorridos está abierto, con las estaciones que ya se han elegido. */
  recorridos?: Comparador
  /** La vista «Tramos sin otro camino» está abierta. */
  sinOtroCamino?: boolean
  /** El glosario está abierto; con `entrada`, en ese término o concepto. */
  glosario?: { entrada: string | null }
}

/** Lo que va en la URL del comparador: las dos estaciones y, si lo hay, el escenario con el que se compara. */
export interface Comparador {
  from: string | null
  to: string | null
  maxRatio?: number
  escenario?: string
}

/**
 * Ruta en la dirección. Toda vista del visor tiene la suya, para poder compartir un enlace exacto:
 * / (la vista de la red), /linea/<id>, /tramo/<id>, /nodo/<id>, /tramo/<id>/cierre, /escenario/<cadena>
 * (las dos últimas, con el día y la franja detrás si se han elegido: /tramo/<id>/cierre/2026-11-20/08:00-09:00),
 * /recorridos/<desde>/<hasta> (y, detrás, el escenario; «-» es una estación sin elegir), /glosario,
 * /glosario/<entrada>, /guia, /cobertura, /sin-otro-camino y, por cada tipo de anotación con ficha propia, la ruta que declara su capa
 * (/proyecto/<id>).
 *
 * `parseRoute` interpreta la ruta y `routePath` la construye: ninguna vista arma direcciones a mano.
 */
export function parseRoute(pathname: string, search = ''): Route {
  const parts = pathname.split('/').filter(Boolean).map(decode)
  const [kind, id, action] = parts
  if ((kind === 'tramo' || kind === 'nodo') && id) {
    const simulacion = kind === 'tramo' && action === 'cierre'
    const franja = simulacion ? parseFranja(parts[3], parts[4]) : null
    return { selection: { type: kind, id }, simulacion, ...(franja ? { franja } : {}) }
  }
  const capa = kind ? layerByRoute(kind) : undefined
  if (capa && id) return { selection: { type: 'anotacion', kind: capa.kind, id }, simulacion: false }
  if (kind === 'linea' && id) return { selection: null, simulacion: false, linea: id }
  if (kind === 'guia') return { selection: null, simulacion: false, guia: true }
  if (kind === 'cobertura') return { selection: null, simulacion: false, cobertura: true }
  if (kind === 'sin-otro-camino') return { selection: null, simulacion: false, sinOtroCamino: true }
  if (kind === 'glosario') return { selection: null, simulacion: false, glosario: { entrada: id ?? null } }
  if (kind === 'recorridos') {
    const end = (value: string | undefined) => (value && value !== '-' ? value : null)
    const escenario = parts[3]
    const maxRatio = Number(new URLSearchParams(search).get('max_ratio'))
    const limite = maxRatio >= 1 && maxRatio <= 100 ? { maxRatio } : {}
    return { selection: null, simulacion: false, recorridos: { from: end(id), to: end(action), ...limite, ...(escenario ? { escenario } : {}) } }
  }
  if (kind === 'escenario' && id) {
    // Un escenario que cierra un tramo abre la simulación de ese cierre; la URL lo conserva entero.
    try {
      const closed = scenarioFromCode(id).closures[0]
      const franja = parseFranja(action, parts[3])
      if (closed) return { selection: { type: 'tramo', id: closed }, simulacion: true, escenario: id, ...(franja ? { franja } : {}) }
    } catch {
      /* cadena ilegible: se ignora */
    }
  }
  return { selection: null, simulacion: false }
}

/** El día y la franja de un cierre, como van en la dirección: `2026-11-20` y `08:00-09:00`. Nulo si no se entienden. */
function parseFranja(dia: string | undefined, horas: string | undefined): Franja | null {
  const h = /^(\d{2}:\d{2})-(\d{2}:\d{2})$/.exec(horas ?? '')
  if (!dia || !/^\d{4}-\d{2}-\d{2}$/.test(dia) || !h) return null
  return { date: dia, start: h[1]!, end: h[2]! }
}

/** Un trozo de la ruta tal y como se escribió; si no se puede descodificar (un «%» suelto), se deja como está. */
function decode(part: string): string {
  try {
    return decodeURIComponent(part)
  } catch {
    return part
  }
}

/**
 * Hasta noviembre de 2026 las rutas iban detrás de una almohadilla (`/#/tramo/<id>`). Esos enlaces siguen
 * valiendo: devuelve la ruta limpia que corresponde a ese hash, o nulo si el hash no es una ruta antigua
 * (por ejemplo `#panel`, el salto al contenido).
 */
export function legacyHashPath(hash: string): string | null {
  return hash.startsWith('#/') ? hash.slice(1) : null
}

/** Un identificador o un escenario en la URL, con los dos puntos y el punto y coma a la vista. */
function code(value: string): string {
  return encodeURIComponent(value).replace(/%3A/gi, ':').replace(/%3B/gi, ';')
}

export function routePath(route: Route, search = ''): string {
  const params = new URLSearchParams(search)
  if (route.recorridos?.maxRatio !== undefined) params.set('max_ratio', String(route.recorridos.maxRatio))
  else params.delete('max_ratio')
  return viewPath(route) + (params.size ? '?' + params.toString() : '')
}

function viewPath(route: Route): string {
  if (route.guia) return '/guia'
  if (route.cobertura) return '/cobertura'
  if (route.glosario) return route.glosario.entrada ? `/glosario/${encodeURIComponent(route.glosario.entrada)}` : '/glosario'
  if (route.sinOtroCamino) return '/sin-otro-camino'
  if (route.recorridos) {
    const { from, to, escenario } = route.recorridos
    const parts = escenario ? [from ?? '-', to ?? '-', escenario] : to ? [from ?? '-', to] : from ? [from] : []
    return ['/recorridos', ...parts.map(code)].join('/')
  }
  if (!route.selection) return route.linea ? `/linea/${encodeURIComponent(route.linea)}` : '/'
  const franja = route.simulacion && route.franja ? `/${route.franja.date}/${route.franja.start}-${route.franja.end}` : ''
  if (route.escenario && route.simulacion) return `/escenario/${code(route.escenario)}${franja}`
  if (route.selection.type === 'anotacion') {
    const ruta = annotationLayer(route.selection.kind)?.ruta
    return ruta ? `/${ruta}/${encodeURIComponent(route.selection.id)}` : '/'
  }
  const base = `/${route.selection.type}/${encodeURIComponent(route.selection.id).replace(/%3A/gi, ':')}`
  return route.simulacion && route.selection.type === 'tramo' ? `${base}/cierre${franja}` : base
}

/** El enlace a la ficha propia de una anotación; nulo si su tipo no la tiene. */
export function annotationHref(a: { kind: string; id: string }): string | null {
  if (!annotationLayer(a.kind)?.ruta) return null
  return routePath({ selection: { type: 'anotacion', kind: a.kind, id: a.id }, simulacion: false })
}

/** Un decimal salvo en las posiciones que requieren precisión de metros. */
export function formatKm(km: number, preciso = false): string {
  return km.toLocaleString('es-ES', { useGrouping: 'always', minimumFractionDigits: 1, maximumFractionDigits: preciso || km < 0.5 ? 3 : 1 })
}

/** Por debajo de medio kilómetro, la lista redondearía a cero. Se usa la misma unidad en las fichas. */
export function formatLength(km: number, estilo: 'ficha' | 'lista' = 'ficha'): string {
  if (km > 0 && km < 0.5) {
    const metros = Math.round(km * 1000)
    return metros ? `${formatCount(metros)} m` : 'menos de 1 m'
  }
  return `${estilo === 'lista' ? formatCount(Math.round(km)) : formatKm(km)} km`
}

/** Un recuento con el punto de los millares: 1170 → «1.170». */
export function formatCount(n: number): string {
  return n.toLocaleString('es-ES', { useGrouping: 'always', maximumFractionDigits: 0 })
}

/**
 * La línea de la que cuelga otra: la de un baipás (el de Zaragoza, el de Lleida) es la que rodea, y la
 * de un enlace entre dos líneas (el de Monforte del Cid), la que su especificación declara.
 */
export function parentOf(line: Pick<LineSummary, 'bypass_of' | 'link_of'>): string | null {
  return line.bypass_of ?? line.link_of ?? null
}

/**
 * Las líneas que se cuentan y se listan como tales. Un baipás o un enlace es parte de la línea de la
 * que cuelga: va bajo ella y no suma en el recuento de líneas.
 */
export function mainLines<L extends Pick<LineSummary, 'id' | 'bypass_of' | 'link_of'>>(lines: L[]): L[] {
  const ids = new Set(lines.map((l) => l.id))
  return lines.filter((l) => !ids.has(parentOf(l) ?? ''))
}

/** Los baipases y los enlaces que cuelgan de una línea, en el orden en que se recorren desde su origen. */
export function bypassesOf<L extends Pick<LineSummary, 'id' | 'bypass_of' | 'link_of' | 'sort_order'>>(lines: L[], lineId: string): L[] {
  return lines.filter((l) => parentOf(l) === lineId).sort((a, b) => a.sort_order - b.sort_order)
}

/** «3 líneas · 976 km»: el recuento de la red, igual de largo con tres líneas que con cien. */
export function networkCount(lines: LineSummary[], segments: SegmentOut[]): string {
  const lengths = new Map(segments.map((segment) => [segment.id, segment.length_km]))
  const km = lines.reduce((sum, line) => {
    const sharedKm = (line.shared_segment_ids ?? []).reduce((total, id) => total + (lengths.get(id) ?? 0), 0)
    return sum + line.length_km - sharedKm
  }, 0)
  // Cobertura publica la suma con una décima. Usa esa misma precisión antes de mostrar
  // kilómetros enteros para que, por ejemplo, 7.433,487 km se lean igual en ambas vistas.
  const kmDeCobertura = Math.round(km * 10) / 10
  const n = mainLines(lines).length
  return `${formatCount(n)} ${n === 1 ? 'línea' : 'líneas'} · ${formatCount(kmDeCobertura)} km`
}

// El formato sueco conserva el orden ISO (AAAA-MM-DD) para comparar días del calendario.
const madridDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Madrid', year: 'numeric', month: '2-digit', day: '2-digit' })

/** Día de la red en la España peninsular, con el horario de verano o de invierno que corresponda. */
export function todayIso(now: Date = new Date()): string {
  return madridDate.format(now)
}

export function formatDate(iso: string): string {
  const d = new Date(`${iso}T12:00:00`)
  return d.toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
}

/** Día y mes abreviados («13 nov»), para rótulos donde no cabe la fecha completa. */
export function formatDayShort(iso: string): string {
  const d = new Date(`${iso}T12:00:00`)
  return d.toLocaleDateString('es-ES', { day: 'numeric', month: 'short' }).replace('.', '')
}

/** Día, mes abreviado y año («8 nov 2026»), para fechar un dato en un renglón. */
export function formatDayShortYear(iso: string): string {
  const d = new Date(`${iso}T12:00:00`)
  return d.toLocaleDateString('es-ES', { day: 'numeric', month: 'short', year: 'numeric' }).replace('.', '')
}

export const KIND_LABEL: Record<string, string> = {
  estacion: 'Estación',
  paet: 'Puesto de adelantamiento y estacionamiento',
  pb: 'Puesto de banalización',
  bifurcacion: 'Bifurcación',
  cambiador: 'Cambiador de ancho',
  referencia: 'Punto de referencia',
}

const SHORT_STOP_NAMES: Record<string, string> = {
  'Villanueva de Córdoba-Los Pedroches': 'Villanueva de Córdoba',
  'Cuenca-Fernando Zóbel': 'Cuenca',
  'Albacete-Los Llanos': 'Albacete',
  'San Fernando-Bahía Sur': 'San Fernando',
  'València-Estació del Nord': 'Valencia',
  'Campus Universitario de Rabanales': 'Rabanales',
  'Almuradiel-Viso del Marqués': 'Almuradiel',
}

/**
 * Nombre corto de una parada para listas densas. Las paradas que son un nodo llegan ya con el
 * nombre del nodo; aquí solo se acortan los nombres de nodo más largos.
 */
export function shortStop(name: string | null | undefined): string {
  if (!name) return ''
  return SHORT_STOP_NAMES[name] ?? name
}

/** Un recuento vacío no descarta que circulen trenes. */
export function horarioIncompleto(datos: { missing_operator_ids?: string[]; partial_operator_ids?: string[] }) {
  return Boolean(datos.missing_operator_ids?.length || datos.partial_operator_ids?.length)
}

/** Operadores sin horario disponible el día de referencia. */
export function sinVigencia(coverage: CoverageOut | null) {
  return [...new Set(coverage?.unavailable_datasets?.flatMap((d) => d.operator_id ? [d.operator_id] : []))]
}

/** «Iryo», «Iryo y Ouigo», «Renfe, Iryo y Ouigo». */
export function listaEs(items: string[]): string {
  return new Intl.ListFormat('es', { style: 'long', type: 'conjunction' }).format(items)
}

/** En el relevo de Euskotren se conserva la procedencia de la primera edición. */
export function horarioNoOficial(operador: Operator | undefined, dia?: string | null): boolean {
  return operador?.timetable === 'no_oficial'
    || (operador?.id === 'euskotren' && dia != null && dia >= '2026-12-19' && dia < '2026-12-22')
}

/** Frase que avisa de que los trenes de esos operadores no salen de una fuente oficial. */
export function notaNoOficial(nombres: string[]): string {
  if (nombres.length > 1) return `Los horarios de ${listaEs(nombres)} proceden de compilaciones no oficiales.`
  return `Los trenes de ${listaEs(nombres)} salen de una compilación no oficial de sus horarios, que no publica el operador.`
}

/** «Línea de alta velocidad Madrid – Sevilla» → «Madrid – Sevilla». */
export function lineLabel(line: LineSummary): string {
  return line.name.replace(/^Línea (de alta velocidad|convencional|de)\s+/i, '')
}

/** Etiqueta breve para listas: extremos y, si los hay, los puntos intermedios del nombre. */
export function lineShortLabel(line: LineSummary): string {
  const parts = lineLabel(line).split(' – ')
  if (parts.length <= 2) return parts.join(' – ')
  return `${parts[0]} – ${parts[parts.length - 1]} por ${parts.slice(1, -1).join(' y ')}`
}

// El catálogo nombra las líneas de alta velocidad como tales. Esta sección
// internacional y sus equivalentes en enlaces y baipases llevan nombre propio.
// El ancho no distingue el tipo de línea (Portbou, Galicia y Extremadura).
const altaVelocidadConNombrePropio = new Set([
  'llers-frontera-pertus',
  'baipas-zaragoza',
  'baipas-lleida',
  'enlace-monforte-del-cid',
  'enlace-blancales-yeles',
  'enlace-soto-de-cerrato',
  'enlace-gobantes-bobadilla',
])

export function lineKind(line: LineSummary): 'alta velocidad' | 'convencional' {
  return /^Línea de alta velocidad\s/i.test(line.name) || altaVelocidadConNombrePropio.has(line.id)
    ? 'alta velocidad'
    : 'convencional'
}

export function gaugeLabel(gauge: number | null): string {
  if (gauge === 1435) return 'ancho estándar'
  if (gauge === 1668) return 'ancho ibérico'
  if (gauge === 1000) return 'ancho métrico'
  return gauge ? `ancho ${gauge} mm` : 'ancho sin dato'
}

export function tracksLabel(tracks: number | null): string {
  if (tracks === 1) return 'Vía única'
  if (tracks === 2) return 'Vía doble'
  if (tracks && tracks > 2) return `${tracks} vías`
  return 'sin dato'
}
