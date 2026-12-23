// Grafo de todas las líneas cargadas y recorridos entre dos nodos, calculados en el cliente sobre
// la red que compone el visor (`data/network.ts`) para que el modo estático no dependa de la API.
// Las líneas, los nodos y los tramos salen enteros del índice (`index.json` o /api/lines), así que
// el grafo está completo al arrancar, sin esperar al detalle de ninguna línea.
//
// Es el mismo cálculo que `backend/src/oniel/routing/graph.py`, con los mismos nombres: los dos
// tienen que dar lo mismo, y `e2e/rutas.spec.ts` lo comprueba con un caso compartido. El método
// está en `docs/simulacion.md`, «Grafo y escenarios».

import type { LineSummary, NodeOut, Route, RouteLeg, SegmentOut, Turns } from '../data/types.ts'
import { ScenarioError, emptyScenario, linkId, withClosures, type Scenario } from './scenario.ts'

/**
 * Veces que un recorrido puede pasar de una línea a otra si no se pide otra cosa: sin tope. Lo que
 * descarta recorridos es `maxRatio`. Hasta noviembre de 2026 el tope eran cinco pasos, como freno
 * técnico; con treinta y ocho líneas dejaba sin recorrido a parejas de estaciones que lo tienen (de
 * Madrid-Puerta de Atocha a Bilbao se encadenan siete líneas).
 */
export const DEFAULT_MAX_CHANGES: number | null = null
/**
 * Un recorrido se descarta si, donde se aparta de otro más corto, su rodeo mide más de estas veces
 * lo que el otro recorre entre los mismos dos puntos (`strays`).
 */
export const DEFAULT_MAX_RATIO = 2
/** Tope de recorridos devueltos. */
export const MAX_ROUTES = 12
const SKETCH_NAME = 'Enlace esbozado'

interface GraphNode {
  id: string
  name: string
  kind: string
  rank: string
  trackGroups?: Record<string, string>
  reversalPairs?: [string, string][]
}

/** Un tramo (o un enlace esbozado, con `line_id` nulo) entre dos nodos. */
interface Edge {
  id: string
  line_id: string | null
  a: string
  b: string
  length_km: number
  /** Velocidad habitual; la máxima si no hay habitual; nula si no se conoce ninguna. */
  speed_kmh: number | null
  tracks: number | null
  /** Grupo de vías por el que el recorrido ha entrado en el tramo mixto. */
  arrivalGroup?: string
}

export interface Graph {
  nodes: Map<string, GraphNode>
  edges: Edge[]
  lineNames: Map<string, string>
  /** Kilómetro de cada nodo en cada línea a la que pertenece. */
  lineKm: Map<string, Map<string, number>>
  /**
   * Los baipases: el id de cada línea que lo es y el de la línea de la que lo es. Un baipás cuenta
   * como parte de su línea: pasar a él o volver de él no es cambiar de línea, y dos caminos que solo
   * se distinguen por ir por él o por lo que rodea son el mismo recorrido.
   */
  bypassOf: Map<string, string>
  /**
   * Los enlaces: el id de cada línea que lo es y el de la línea de la que cuelga. Un enlace también
   * cuenta como parte de su línea, pero no une dos nodos de ella: va de uno de sus nodos a un nodo
   * de otra línea, y con las dos forma un triángulo.
   */
  linkOf: Map<string, string>
  linkTowards: Map<string, string>
  linkReversalAt: Map<string, string>
  /**
   * Por cada nodo que no es estación, el lado por el que sale cada uno de sus tramos. Dos tramos del
   * mismo lado no se pueden encadenar allí: para pasar de uno a otro hay que seguir hasta una
   * estación e invertir la marcha (`excursion`).
   */
  turns: Turns
  /**
   * Un tramo puede pertenecer a varios triángulos. Para cada enlace se distingue el enlace (0) y
   * el trecho de cada una de las dos líneas desde un extremo del enlace hasta el nodo en el que se
   * juntan. Las vías de un triángulo así no dejan doblar sus esquinas: de un lado a otro solo se
   * pasa invirtiendo la marcha en la estación declarada para esos dos brazos.
   */
  linkSides: Map<string, Map<string, number>>
  adjacent: Map<string, Edge[]>
}

/** Rodeo que salva un tramo cerrado: sale de su línea en un nodo y vuelve a ella en otro. */
export interface Detour {
  route: Route
  /** Kilómetros entre esos dos nodos por la línea del tramo cerrado. */
  closed_line_length_km: number
}

/** Los rodeos que salvan un tramo cerrado y cuántos más largos se han dejado fuera. */
export interface ClosureDetours {
  detours: Detour[]
  /** Rodeos que existen y no se listan, por desproporcionados o por pasar del tope. */
  omitted: number
}

/** Un paso del camino: la arista y el nodo al que llega. */
type Step = [Edge, string]

function makeGraph(
  nodes: Graph['nodes'],
  edges: Edge[],
  lineNames: Graph['lineNames'],
  lineKm: Graph['lineKm'],
  bypassOf: Graph['bypassOf'],
  linkOf: Graph['linkOf'],
  turns: Turns,
  linkTowards: Graph['linkTowards'],
  linkReversalAt: Graph['linkReversalAt'],
): Graph {
  const adjacent = new Map<string, Edge[]>()
  for (const edge of edges) {
    for (const end of [edge.a, edge.b]) {
      const list = adjacent.get(end)
      if (list) list.push(edge)
      else adjacent.set(end, [edge])
    }
  }
  return { nodes, edges, lineNames, lineKm, bypassOf, linkOf, linkTowards, linkReversalAt, turns, linkSides: linkSides(edges, lineKm, bypassOf, linkOf, linkTowards), adjacent }
}

/** Los lados del triángulo de cada enlace, con la misma regla que el servidor (`Graph.link_sides`). */
function linkSides(edges: Edge[], lineKm: Graph['lineKm'], bypassOf: Graph['bypassOf'], linkOf: Graph['linkOf'], linkTowards: Graph['linkTowards']): Graph['linkSides'] {
  const sides: Graph['linkSides'] = new Map()
  function add(id: string, link: string, side: number) {
    let byLink = sides.get(id)
    if (!byLink) sides.set(id, (byLink = new Map()))
    byLink.set(link, side)
  }
  for (const [lineId, parent] of linkOf) {
    const own = lineKm.get(lineId)
    const onParent = lineKm.get(parent)
    if (!own || own.size < 2 || !onParent) continue
    const ids = [...own.keys()]
    const ends = [ids.reduce((x, y) => (own.get(y)! < own.get(x)! ? y : x)), ids.reduce((x, y) => (own.get(y)! > own.get(x)! ? y : x))]
    const joins = ends.filter((n) => onParent.has(n))
    const away = ends.filter((n) => !onParent.has(n))
    if (joins.length !== 1 || away.length !== 1) continue
    const [join, far] = [joins[0]!, away[0]!]
    const towards = linkTowards.get(lineId)
    if (towards) {
      for (const edge of edges) {
        if (edge.a !== join && edge.b !== join) continue
        if (edge.line_id === lineId) add(edge.id, lineId, 0)
        if (edge.line_id === parent && edge.a !== towards && edge.b !== towards) add(edge.id, lineId, 1)
      }
      continue
    }
    let best: { around: number; other: string; apex: string } | null = null
    for (const other of [...lineKm.keys()].sort()) {
      const km = lineKm.get(other)!
      if (other === lineId || other === parent || !km.has(far) || bypassOf.has(other) || linkOf.has(other)) continue
      for (const apex of [...km.keys()].sort()) {
        if (!onParent.has(apex) || apex === far || apex === join) continue
        const around = Math.abs(km.get(apex)! - km.get(far)!) + Math.abs(onParent.get(apex)! - onParent.get(join)!)
        if (best === null || around < best.around) best = { around, other, apex }
      }
    }
    if (best === null) continue
    for (const edge of edges) if (edge.line_id === lineId) add(edge.id, lineId, 0)
    const others: [string, string, string][] = [
      [best.other, far, best.apex],
      [parent, best.apex, join],
    ]
    others.forEach(([side, a, b], i) => {
      const km = lineKm.get(side)!
      const [lo, hi] = [Math.min(km.get(a)!, km.get(b)!), Math.max(km.get(a)!, km.get(b)!)]
      for (const edge of edges) {
        if (edge.line_id !== side || !km.has(edge.a) || !km.has(edge.b)) continue
        const [near, beyond] = [Math.min(km.get(edge.a)!, km.get(edge.b)!), Math.max(km.get(edge.a)!, km.get(edge.b)!)]
        // Los extremos vienen del mismo kilometraje, también si hay un tramo corto junto a la aguja.
        if (lo <= near && beyond <= hi) add(edge.id, lineId, i + 1)
      }
    })
  }
  return sides
}

/**
 * Grafo de la red disponible. `nodes` trae cada nodo una vez por línea, con su km en ella. Sin
 * `turns` el grafo no sabe qué giros permiten las vías y los deja todos.
 */
export function buildGraph(network: { lines: LineSummary[]; nodes: NodeOut[]; segments: SegmentOut[]; turns?: Turns }): Graph {
  const nodes = new Map<string, GraphNode>()
  const lineKm = new Map<string, Map<string, number>>()
  for (const n of network.nodes) {
    if (!nodes.has(n.id)) nodes.set(n.id, { id: n.id, name: n.name, kind: n.kind, rank: n.rank, trackGroups: n.track_groups, reversalPairs: n.reversal_pairs })
    let km = lineKm.get(n.line_id)
    if (!km) lineKm.set(n.line_id, (km = new Map()))
    km.set(n.id, n.km)
  }
  const edges = network.segments
    .filter((s) => s.status === 'disponible')
    .map<Edge>((s) => ({
      id: s.id,
      line_id: s.line_id,
      a: s.from_node_id,
      b: s.to_node_id,
      length_km: s.length_km,
      speed_kmh: s.typical_speed_kmh || s.max_speed_kmh || null,
      tracks: s.tracks,
    }))
  const bypassOf = new Map(network.lines.flatMap((l) => (l.bypass_of ? [[l.id, l.bypass_of] as const] : [])))
  const linkOf = new Map(network.lines.flatMap((l) => (l.link_of ? [[l.id, l.link_of] as const] : [])))
  const linkTowards = new Map(network.lines.flatMap((l) => l.link_towards ? [[l.id, l.link_towards] as const] : []))
  const linkReversalAt = new Map(network.lines.flatMap((l) => l.link_reversal_at ? [[l.id, l.link_reversal_at] as const] : []))
  return makeGraph(nodes, edges, new Map(network.lines.map((l) => [l.id, l.name])), lineKm, bypassOf, linkOf, network.turns ?? {}, linkTowards, linkReversalAt)
}

/** El grafo con las modificaciones del escenario: cierres, velocidades y enlaces. */
export function applyScenario(graph: Graph, scenario: Scenario): Graph {
  const known = new Set(graph.edges.map((e) => e.id))
  for (const id of [...scenario.closures, ...scenario.speeds.map((v) => v.segment_id)]) {
    if (!known.has(id)) throw new ScenarioError(`No hay ningún tramo con id ${id}`)
  }
  const closed = new Set(scenario.closures)
  const speed = new Map(scenario.speeds.map((v) => [v.segment_id, v.speed_kmh]))
  const edges = graph.edges.filter((e) => !closed.has(e.id)).map((e) => (speed.has(e.id) ? { ...e, speed_kmh: speed.get(e.id)! } : e))
  for (const link of scenario.links) {
    for (const id of [link.from_node_id, link.to_node_id]) {
      if (!graph.nodes.has(id)) throw new ScenarioError(`No hay ningún nodo con id ${id}`)
    }
    if (link.from_node_id === link.to_node_id) throw new ScenarioError('Un enlace tiene que unir dos nodos distintos')
    edges.push({ id: linkId(link), line_id: null, a: link.from_node_id, b: link.to_node_id, length_km: link.length_km, speed_kmh: link.speed_kmh, tracks: null })
  }
  return makeGraph(graph.nodes, edges, graph.lineNames, graph.lineKm, graph.bypassOf, graph.linkOf, graph.turns, graph.linkTowards, graph.linkReversalAt)
}

/**
 * La línea por la que cuenta un tramo: la suya o, si es de un baipás o de un enlace, la línea de la
 * que cuelga. Un enlace esbozado cuenta como una línea propia.
 */
const lineKey = (graph: Graph, edge: Edge) =>
  edge.line_id === null ? edge.id : (graph.bypassOf.get(edge.line_id) ?? graph.linkOf.get(edge.line_id) ?? edge.line_id)

/** Por cada baipás, la línea de la que lo es y los dos nodos de esta que une. */
function bypassSpans(graph: Graph): { parent: string; a: string; b: string }[] {
  const spans: { parent: string; a: string; b: string }[] = []
  for (const [lineId, parent] of graph.bypassOf) {
    const km = graph.lineKm.get(lineId)
    const parentKm = graph.lineKm.get(parent)
    if (!km || km.size < 2 || !parentKm) continue
    const ids = [...km.keys()]
    const first = ids.reduce((x, y) => (km.get(y)! < km.get(x)! ? y : x))
    const last = ids.reduce((x, y) => (km.get(y)! > km.get(x)! ? y : x))
    if (!parentKm.has(first) || !parentKm.has(last)) continue
    const [a, b] = first < last ? [first, last] : [last, first]
    spans.push({ parent, a, b })
  }
  return spans
}

/**
 * Si para pasar de un tramo a otro en ese nodo hay que invertir la marcha. En una estación nunca:
 * allí el tren puede salir por donde quiera. En los demás nodos, cuando los dos tramos salen del
 * nodo por el mismo lado (`Graph.turns`). De un tramo o de un nodo sin lado conocido (una vía
 * supuesta) no se sabe, y se deja pasar.
 */
function mustReverse(graph: Graph, node: string, previous: Edge, edge: Edge): boolean {
  if (graph.nodes.get(node)?.kind === 'estacion') return false
  const side = graph.turns[node]?.[previous.id]
  return side !== undefined && side === graph.turns[node]?.[edge.id]
}

function reversalPair(graph: Graph, node: string, previous: Edge, edge: Edge): boolean {
  return graph.nodes.get(node)?.reversalPairs?.some(
    ([a, b]) => (a === previous.id && b === edge.id) || (a === edge.id && b === previous.id),
  ) ?? false
}

/** Conserva el ancho de llegada cuando ambos extremos declaran el mismo tramo de tres carriles. */
function arrival(graph: Graph, at: string, previous: Edge | undefined, edge: Edge): Edge {
  if (!previous?.line_id) return edge
  const groups = graph.nodes.get(at)?.trackGroups
  const shared = groups?.[edge.id]
  if (!groups || !shared?.includes(' ')) return edge
  const other = graph.nodes.get(edge.a === at ? edge.b : edge.a)?.trackGroups?.[edge.id]
  if (!other || shared.split(' ').sort().join(' ') !== other.split(' ').sort().join(' ')) return edge
  const before = previous.arrivalGroup ?? groups[previous.id] ?? groups[previous.line_id] ?? ''
  const selected = shared.split(' ').filter((k) => before.split(' ').includes(k)).join(' ')
  return selected === shared ? edge : { ...edge, arrivalGroup: selected }
}

/** Al cambiar de lado del triángulo solo cabe la inversión declarada entre los dos brazos. */
function linkTurn(graph: Graph, node: string, previous: Edge, edge: Edge): 'blocked' | 'reversal' | null {
  const groups = graph.nodes.get(node)?.trackGroups
  if (groups && previous.line_id && edge.line_id) {
    // Solo se puede pasar de un brazo al otro si comparten al menos un grupo de vías.
    // En Tardienta la vía de tres carriles empieza en el lado de Huesca.
    const before = previous.arrivalGroup ?? groups[previous.id] ?? groups[previous.line_id] ?? ''
    const after = groups[edge.id] ?? groups[edge.line_id] ?? ''
    if (before !== after && !before.split(/\s+/).some((k) => after.split(/\s+/).includes(k))) return 'blocked'
  }
  const first = graph.linkSides.get(previous.id)
  const second = graph.linkSides.get(edge.id)
  if (!first || !second) return null
  let reversal = false
  for (const [link, before] of first) {
    const after = second.get(link)
    if (after === undefined || before === after) continue
    // En Villalobón la inversión declarada exige ir a la estación de Palencia y volver.
    if (mustReverse(graph, node, previous, edge) && reversalPair(graph, node, previous, edge)) continue
    if (before === 0 || after === 0 || graph.linkReversalAt.get(link) !== node || graph.nodes.get(node)?.kind !== 'estacion') return 'blocked'
    reversal = true
  }
  return reversal ? 'reversal' : null
}

/** El orden del servidor: la longitud y, a igualdad, la lista de tramos. */
function before(x: { length: number; ids: string[] }, y: { length: number; ids: string[] }): boolean {
  if (x.length !== y.length) return x.length < y.length
  for (let i = 0; i < Math.min(x.ids.length, y.ids.length); i++) {
    if (x.ids[i] !== y.ids[i]) return x.ids[i]! < y.ids[i]!
  }
  return x.ids.length < y.ids.length
}

/**
 * Ida y vuelta desde un nodo hasta la estación más cercana en la que invertir la marcha. Quien llega
 * a `node` por `previous` y quiere seguir por un tramo del mismo lado no puede girar: sigue de
 * frente, por un tramo del lado opuesto, hasta la primera estación, invierte la marcha allí y
 * vuelve. Devuelve esos pasos (la ida y la vuelta), o `null` si por ese lado no hay ninguna estación
 * a la que se llegue sin girar donde no se puede. Es el mismo cálculo que `_excursion` en el servidor.
 */
function excursion(graph: Graph, node: string, previous: Edge, edgeOk: (edge: Edge) => boolean, nodeOk: (node: string) => boolean): Step[] | null {
  const sides = graph.turns[node]!
  const side = sides[previous.id]
  // Como en el servidor, a igual distancia evitamos cambiar dos veces de ancho al invertir.
  const queue: { length: number; changes: number; ids: string[]; steps: Step[]; at: string }[] = [{ length: 0, changes: 0, ids: [], steps: [], at: node }]
  const settled = new Set<string>()
  while (queue.length > 0) {
    let first = 0
    for (let i = 1; i < queue.length; i++) {
      const a = queue[i]!
      const b = queue[first]!
      if (a.length === b.length && a.changes !== b.changes ? a.changes < b.changes : before(a, b)) first = i
    }
    const [{ length, changes, ids, steps, at }] = queue.splice(first, 1) as [(typeof queue)[number]]
    const last = steps.at(-1)?.[0]
    const state = `${at}|${last?.id ?? ''}|${last?.arrivalGroup ?? ''}`
    if (settled.has(state)) continue
    settled.add(state)
    if (last && graph.nodes.get(at)?.kind === 'estacion') {
      const back: Step[] = []
      for (let i = steps.length - 1; i >= 0; i--) back.push([steps[i]![0], i > 0 ? steps[i - 1]![1] : node])
      return [...steps, ...back]
    }
    for (const edge of graph.adjacent.get(at) ?? []) {
      if (!edgeOk(edge)) continue
      if (!last) {
        // La salida: solo por un tramo del lado opuesto al de llegada.
        if (sides[edge.id] === undefined || sides[edge.id] === side || linkTurn(graph, at, previous, edge) === 'blocked') continue
      } else if (edge.id === last.id || linkTurn(graph, at, last, edge) === 'blocked' || mustReverse(graph, at, last, edge)) continue
      const next = edge.a === at ? edge.b : edge.a
      // Solo por los nodos que admite quien la pide: el rodeo de un cierre no toca su línea tampoco para invertir la marcha.
      if (!nodeOk(next)) continue
      const nextChanges = changes + Number(graph.nodes.get(next)?.kind === 'cambiador')
      queue.push({ length: length + edge.length_km, changes: nextChanges, ids: [...ids, edge.id], steps: [...steps, [arrival(graph, at, last ?? previous, edge), next]], at: next })
    }
  }
  return null
}

/** Mínimo hasta el destino sin prohibiciones de giro ni cambios de línea. Cada mejora
 * de distancia se propaga a sus vecinos. Así se obtiene una cota inferior aunque
 * el recorrido real deba invertir la marcha o pasar por otra estación.
 */
function distancesTo(graph: Graph, destination: string): Map<string, number> {
  const lower = new Map([[destination, 0]])
  const queue = [destination]
  const queued = new Set(queue)
  for (let i = 0; i < queue.length; i++) {
    const node = queue[i]!
    queued.delete(node)
    for (const edge of graph.adjacent.get(node) ?? []) {
      const next = edge.a === node ? edge.b : edge.a
      if (!Number.isFinite(edge.length_km) || edge.length_km < 0) {
        throw new ScenarioError('La longitud de un tramo debe ser finita y no negativa')
      }
      const km = lower.get(node)! + edge.length_km
      if (km >= (lower.get(next) ?? Infinity)) continue
      lower.set(next, km)
      if (!queued.has(next)) {
        queue.push(next)
        queued.add(next)
      }
    }
  }
  return lower
}

/** Hasta dónde puede alargarse un recorrido que ya se ha separado del más corto.
 * Si comparten p km al principio, strays compara el resto con (corto − p) × razón.
 * Quitar también un final común solo reduce el límite. En los triángulos de enlace
 * puede regir la longitud total y un baipás puede cambiar el representante elegido.
 * En esos casos se deja la decisión para el recorrido completo.
 */
function limitePorInicio(graph: Graph, start: string, corto: Step[], razon: number) {
  const extremos = new Set(bypassSpans(graph).flatMap(({ a, b }) => [a, b]))
  const longitud = rawLength(corto)
  const limites: number[] = []
  let comun = 0
  let nodo = start
  for (const [tramo, siguiente] of corto) {
    if (extremos.has(nodo)) break
    const enlace = graph.linkSides.has(tramo.id) || (tramo.line_id !== null && graph.linkReversalAt.has(tramo.line_id))
    limites.push(enlace ? Infinity : comun + (longitud - comun) * razon + 1e-9)
    comun += tramo.length_km
    nodo = siguiente
  }
  return (camino: Step[]) => {
    const n = Math.min(camino.length, limites.length)
    for (let i = 0; i < n; i++) {
      if (camino[i]![0] !== corto[i]![0]) return limites[i]!
    }
    return Infinity
  }
}

// Un cierre puede tener cientos de miles de rodeos. Solo necesitan compararse
// los que podrían aparecer entre los doce visibles, pero se cuentan todos.
// Las dos rutas de un baipás completo comparten clave, incluso si el rodeo
// más corto se descubre después. Cada salida guarda sus propias claves.
// Una rama por primer paso, con una hoja para el recorrido vacío.
// Unir continuaciones idénticas cuenta el baipás y su rodeo una sola vez.
function lenguajesDeDesvios() {
  type Ramas = [string, number][]
  const ramas: Ramas[] = [[], [['', 1]]]
  const cantidades = [0, 1]
  const existentes = new Map<string, number>()
  const uniones = new Map<string, number>()
  const guardar = (opciones: Ramas) => {
    const clave = JSON.stringify(opciones)
    const id = existentes.get(clave)
    if (id !== undefined) return id
    const nuevo = ramas.length
    existentes.set(clave, nuevo)
    ramas.push(opciones)
    cantidades.push(opciones.reduce((n, [, hijo]) => n + cantidades[hijo]!, 0))
    return nuevo
  }
  const unir = (a: number, b: number): number => {
    if (!a || a === b) return b
    if (!b) return a
    const clave = a < b ? a + ':' + b : b + ':' + a
    const anterior = uniones.get(clave)
    if (anterior !== undefined) return anterior
    const opciones = new Map(ramas[a])
    for (const [paso, hijo] of ramas[b]!) opciones.set(paso, unir(opciones.get(paso) ?? 0, hijo))
    const resultado = guardar([...opciones].sort(([x], [y]) => x < y ? -1 : x > y ? 1 : 0))
    uniones.set(clave, resultado)
    return resultado
  }
  const anteponer = (pasos: string[], resto: number) => {
    for (let i = pasos.length - 1; i >= 0; i--) resto = guardar([[pasos[i]!, resto]])
    return resto
  }
  return { unir, anteponer, cantidades }
}

function detourCounter(graph: Graph, lineLength: number, ratio: number | null) {
  const spans = bypassSpans(graph)
  // La clave de cada trecho se calcula una vez. Todos los códigos tienen
  // la misma longitud, así que el orden y las repeticiones se conservan.
  const width = graph.edges.length.toString(36).length
  const codes = new Map(graph.edges.map(({ id }, i) => [id, i.toString(36).padStart(width, '0')]))
  const entrances = new Map<Step, { far: string; token: string }[]>()
  function encode(steps: Step[]) {
    const marks: number[] = []
    let text = ''
    for (const [i, step] of steps.entries()) {
      const [edge, next] = step
      text += codes.get(edge.id)!
      // Las inversiones pueden reutilizar el mismo paso en más de una salida.
      if (entrances.has(step)) {
        marks.push(i)
        continue
      }
      const from = edge.a === next ? edge.b : edge.a
      for (const { a, b, parent } of spans) {
        if ((a !== from && b !== from) || lineKey(graph, edge) !== parent) continue
        const options = entrances.get(step) ?? []
        if (!options.length) marks.push(i)
        options.push({ far: from === a ? b : a, token: `~${parent}:${a}:${b}~` })
        entrances.set(step, options)
      }
    }
    return { marks, text }
  }

  // Igual que bypassKey, pero solo examina las entradas de baipás. Guarda
  // una clave únicamente si se ha recorrido uno de los dos brazos entero.
  function twin(steps: Step[], raw: string, entries: number[]) {
    let key = ''
    let after = 0
    for (const i of entries) {
      if (i < after) continue
      const line = steps[i]![0].line_id
      for (const { far, token } of entrances.get(steps[i]!)!) {
        for (let j = i; j < steps.length && steps[j]![0].line_id === line; j++) {
          if (steps[j]![1] === far) {
            key += raw.slice(after * width, i * width) + token
            after = j + 1
            break
          }
        }
        if (after > i) break
      }
    }
    return after ? key + raw.slice(after * width) : ''
  }
  // Una entrada al baipás puede quedar a la espera de la salida en
  // el siguiente trecho. Se conserva el orden de las marcas de bypassKey.
  function emit(steps: Step[], final: boolean) {
    const prefix: string[] = []
    let i = 0
    while (i < steps.length) {
      const first = steps[i]!
      const line = first[0].line_id
      let matched = false
      for (const { far, token } of entrances.get(first) ?? []) {
        let j = i
        while (j < steps.length && steps[j]![0].line_id === line && steps[j]![1] !== far) j++
        if (!final && j === steps.length) return { prefix, pending: steps.slice(i) }
        if (j < steps.length && steps[j]![0].line_id === line) {
          prefix.push(token)
          i = j + 1
          matched = true
          break
        }
      }
      if (!matched) {
        prefix.push(codes.get(first[0].id)!)
        i++
      }
    }
    return { prefix, pending: [] as Step[] }
  }

  function pendingKey(steps: Step[]) {
    return steps.map(([edge, next]) => codes.get(edge.id)! + (edge.a === next ? '-' : '+')).join('')
  }
  const shortest: number[] = []
  let minimum = Infinity
  let bound = Infinity
  let total = 0
  const choices: { min: number; collect: () => { start: string; steps: Step[] }[] }[] = []
  return {
    choices,
    get total() { return total },
    encode, emit, pendingKey,
    get bound() { return bound },
    add(n: number) { total += n },
    from() {
      const seen = new Set<string>()
      return (steps: Step[], length: number, raw: string, entries: number[]) => {
        let fresh = true
        if (entries.length) {
          const key = twin(steps, raw, entries)
          if (key) {
            fresh = !seen.has(key)
            seen.add(key)
          }
        }
        if (length > bound) return false
        minimum = Math.min(minimum, length)
        if (fresh && (shortest.length < MAX_ROUTES || length < shortest.at(-1)!)) {
          shortest.push(length)
          shortest.sort((a, b) => a - b)
          if (shortest.length > MAX_ROUTES) shortest.pop()
        }
        if (shortest.length === MAX_ROUTES) {
          // Al completar los dos extremos del rodeo más corto se añade, como
          // máximo, toda la línea. Quitar tramos comunes solo aumenta la razón.
          // El margen cubre el redondeo al sumar trechos en distinto orden.
          const limit = ratio === null ? 0 : Math.max(1, ratio) * (minimum + lineLength)
          const upper = Math.max(shortest.at(-1)!, limit)
          bound = upper + Math.max(1, upper) * 1e-9
        }
        return true
      }
    },
  }
}

/**
 * Caminos desde `start` hasta un nodo meta, en profundidad. Un camino termina al llegar a una meta,
 * no pasa dos veces por el mismo nodo, solo atraviesa los nodos que `mayPass` admite y no cambia de
 * línea más de `maxChanges` veces. Cada enlace esbozado cuenta como una línea, y un baipás o un
 * enlace cargado, como parte de la suya.
 *
 * Donde las vías no dejan girar (`mustReverse`), el camino sigue hasta la estación más cercana,
 * invierte la marcha y vuelve (`excursion`): esos pasos van dentro del camino, y son los únicos
 * nodos y tramos que recorre dos veces.
 */
function walk(
  graph: Graph,
  start: string,
  isGoal: (node: string) => boolean,
  mayPass: (node: string) => boolean,
  edgeOk: (edge: Edge) => boolean,
  maxChanges: number | null,
  comparison?: { destination: string; ratio: number | null; km: number; exceeded: boolean },
  counter?: ReturnType<typeof detourCounter>,
): Step[][] {
  type Continuation = { next: string; steps: Step[]; changes: number; length: number; minimum: number }
  const lower = comparison && distancesTo(graph, comparison.destination)
  if (lower && !lower.has(start)) return []
  // Entre bifurcaciones solo hay una continuación. El origen y las metas también cortan
  // el trecho. Se guardan todos los pasos, con sus giros, para cualquier camino que llegue igual.
  const excursions = new Map<string, Step[] | null>()
  const followChain = (at: string, incoming: Edge | undefined, first: Edge): Continuation | null => {
    let edge = first
    const steps: Step[] = []
    let changes = 0
    while (edge.id !== incoming?.id && edgeOk(edge)) {
      if (incoming && linkTurn(graph, at, incoming, edge) === 'blocked') return null
      const next = edge.a === at ? edge.b : edge.a
      if (next === start || !(isGoal(next) || mayPass(next))) return null
      edge = arrival(graph, at, incoming, edge)
      let added: Step[] = [[edge, next]]
      if (incoming && mustReverse(graph, at, incoming, edge)) {
        const key = `${at}|${incoming.id}|${incoming.arrivalGroup ?? ''}`
        if (!excursions.has(key)) excursions.set(key, excursion(graph, at, incoming, edgeOk, mayPass))
        const out = excursions.get(key)
        if (!out || out.some(([, n]) => n === start || isGoal(n))) return null
        if (linkTurn(graph, at, out[out.length - 1]![0], edge) === 'blocked') return null
        added = [...out, [edge, next]]
      }
      if (maxChanges !== null) {
        let last = incoming
        for (const [taken] of added) {
          if (last && lineKey(graph, last) !== lineKey(graph, taken)) changes++
          last = taken
        }
      }
      steps.push(...added)
      const neighbors = graph.adjacent.get(next) ?? []
      if (isGoal(next) || neighbors.length > 2) {
        const length = rawLength(steps)
        return { next, steps, changes, length, minimum: length + (lower?.get(next) ?? 0) }
      }
      if (neighbors.length !== 2) return null
      at = next
      incoming = edge
      edge = neighbors[0]!.id === incoming.id ? neighbors[1]! : neighbors[0]!
    }
    return null
  }

  const available = new Map<string, Map<string, Continuation[]>>()
  const continuations = (node: string, previous: Edge | undefined): Continuation[] => {
    let byArrival = available.get(node)
    if (!byArrival) {
      byArrival = new Map()
      available.set(node, byArrival)
    }
    const key = previous ? `${previous.id}|${previous.arrivalGroup ?? ''}` : ''
    let options = byArrival.get(key)
    if (!options) {
      options = []
      for (const edge of graph.adjacent.get(node) ?? []) {
        const option = followChain(node, previous, edge)
        if (option) options.push(option)
      }
      if (comparison) options.sort((a, b) => a.minimum - b.minimum)
      byArrival.set(key, options)
    }
    return options
  }

  const found: Step[][] = []
  const path: Step[] = []
  const visited = new Set([start])
  const first = new Map<string, number>()
  const spans = comparison?.ratio === null ? bypassSpans(graph) : []
  let bound = Infinity
  const record = () => {
    found.push([...path])
    // En los cierres hay que contar también los rodeos que no se muestran.
    if (!comparison) return
    const length = rawLength(path)
    if (comparison.ratio !== null) {
      // Al quitar la parte común, la razón del largo al corto no disminuye.
      // La holgura evita perder empates por el orden de las sumas.
      if (comparison.ratio >= 1) bound = Math.min(bound, length * comparison.ratio + 1e-9)
      return
    }
    // Sin filtro de proporción, solo acotan doce recorridos distintos tras unir baipases.
    const key = bypassKey(graph, start, path, spans)
    first.set(key, Math.min(length, first.get(key) ?? Infinity))
    if (first.size > MAX_ROUTES) {
      const longest = Math.max(...first.values())
      for (const [id, km] of first) {
        if (km === longest) {
          first.delete(id)
          break
        }
      }
    }
    if (first.size === MAX_ROUTES) bound = Math.max(...first.values()) + 1e-9
  }
  // Si se encadenan muchos enlaces, una rama puede llevar a la meta solo a
  // costa de volver al mismo nudo. Cada entrada tiene sus propios giros.
  // Igual que en _passages del servidor, nos quedamos con los nudos que
  // comparten todas las salidas hasta la meta.
  const pasosForzosos = () => {
    type Entrada = { nodo: string; salidas: Continuation[]; marca: bigint; pasos: bigint; destinos: Entrada[] }
    const entradas = new Map<Continuation[], Entrada>()
    const marcas = new Map<string, bigint>()
    const entrada = (nodo: string, tramo?: Edge): Entrada => {
      const salidas = continuations(nodo, tramo)
      const previa = entradas.get(salidas)
      if (previa) return previa
      const marca = marcas.get(nodo) ?? 1n << BigInt(marcas.size)
      marcas.set(nodo, marca)
      const nueva: Entrada = { nodo, salidas, marca, pasos: -1n, destinos: [] }
      entradas.set(salidas, nueva)
      return nueva
    }

    entrada(start)
    // El iterador incluye las entradas que se van descubriendo.
    for (const actual of entradas.values()) {
      if (actual.salidas.some(({ next }) => isGoal(next))) actual.pasos = actual.marca
      for (const { next, steps } of actual.salidas) {
        if (!isGoal(next)) actual.destinos.push(entrada(next, steps.at(-1)![0]))
      }
    }

    const estados = [...entradas.values()].reverse()
    const sinMetaDirecta = estados.filter((e) => e.pasos === -1n)
    let quitar = true
    while (quitar) {
      for (const e of sinMetaDirecta) e.pasos = -1n
      let cambio = true
      while (cambio) {
        cambio = false
        for (const e of sinMetaDirecta) {
          let comunes = -1n
          for (const d of e.destinos) comunes &= d.pasos
          const nuevos = comunes | e.marca
          if (e.pasos !== nuevos) {
            e.pasos = nuevos
            cambio = true
          }
        }
      }
      // Solo después de estabilizar las marcas se descartan las vueltas
      // obligadas. Una salida menos puede hacer que otro nudo sea forzoso.
      quitar = false
      for (const e of sinMetaDirecta) {
        const viables = e.destinos.filter((d) => !(d.pasos & e.marca))
        if (viables.length !== e.destinos.length) {
          e.destinos = viables
          quitar = true
        }
      }
    }
    return { entradas, marcas }
  }

  // Para contar los desvíos se reúnen las continuaciones comunes. Dos
  // prefijos que entran por la misma vía pueden compartir las salidas si
  // coinciden en los nudos que las impiden. La distancia se aplica después.
  if (counter) {
    const { entradas } = pasosForzosos()
    const count = counter.from()
    const entries: number[] = []
    type Paso = { steps: Step[]; length: number; marks: number[]; text: string }
    type Llegada = {
      marca: bigint; pasos: bigint; bloqueada: bigint
      memorias: { mascara: bigint; valor: bigint; indice: number }[]
      combinaciones: Map<string, number>
      opciones: (Paso & { destino: Llegada | undefined })[]
    }
    type Salida = Paso & { hijo: number; minimo: number }
    const estados = new Map<Continuation[], Llegada>()
    for (const e of entradas.values()) {
      estados.set(e.salidas, {
        marca: e.marca, pasos: e.pasos, bloqueada: -1n,
        memorias: [], combinaciones: new Map(), opciones: [],
      })
    }
    for (const { salidas } of entradas.values()) {
      const e = estados.get(salidas)!
      for (const { steps, next, length } of salidas) {
        const destino = isGoal(next) ? undefined : estados.get(continuations(next, steps.at(-1)![0]))!
        e.opciones.push({ steps, length, destino, ...counter.encode(steps) })
      }
    }
    // El índice -1 es la meta y el 0 indica que no hay salida.
    const grupos: Salida[][] = [[]]
    function construir(e: Llegada, previos: bigint): [bigint, number] {
      const usados = previos | e.marca
      for (const { mascara, valor, indice } of e.memorias) {
        if ((usados & mascara) === valor) return [mascara, indice]
      }
      let necesarios = 0n
      const hijos: number[] = []
      let viable = false
      for (const { destino } of e.opciones) {
        let hijo = -1
        if (destino) {
          const bloqueados = usados & destino.pasos
          if (bloqueados) {
            necesarios |= bloqueados & -bloqueados
            hijo = 0
          } else if ((usados & destino.bloqueada) === destino.bloqueada) {
            necesarios |= destino.bloqueada
            hijo = 0
          } else {
            const [consultados, indice] = construir(destino, usados)
            hijo = indice
            necesarios |= consultados
            if (hijo) necesarios |= destino.pasos
          }
        }
        hijos.push(hijo)
        if (hijo) viable = true
      }
      necesarios &= ~e.marca
      if (!viable) {
        e.bloqueada = necesarios
        return [necesarios, 0]
      }
      const clave = hijos.join(',')
      let indice = e.combinaciones.get(clave)
      if (indice === undefined) {
        indice = grupos.length
        e.combinaciones.set(clave, indice)
        const opciones: Salida[] = []
        for (const [i, hijo] of hijos.entries()) {
          if (!hijo) continue
          const { steps, length, text, marks } = e.opciones[i]!
          const minimo = length + (hijo === -1 ? 0 : grupos[hijo]![0]!.minimo)
          opciones.push({ hijo, steps, length, text, marks, minimo })
        }
        grupos.push(opciones.sort((a, b) => a.minimo - b.minimo))
      }
      e.memorias.unshift({ mascara: necesarios, valor: usados & necesarios, indice })
      if (e.memorias.length > 12) e.memorias.pop()
      return [necesarios, indice]
    }
    const [, raiz] = construir(estados.get(continuations(start, undefined))!, 0n)
    if (!raiz) return []
    const { anteponer, unir, cantidades } = lenguajesDeDesvios()
    const contados = new Map<string, number>()
    const contar = (grupo: number, pendientes: Step[]): number => {
      const clave = grupo + ':' + counter.pendingKey(pendientes)
      const previo = contados.get(clave)
      if (previo !== undefined) return previo
      let resultado = 0
      for (const { hijo, steps } of grupos[grupo]!) {
        const { prefix, pending } = counter.emit(pendientes.length ? [...pendientes, ...steps] : steps, hijo === -1)
        const resto = hijo === -1 ? 1 : contar(hijo, pending)
        resultado = unir(resultado, anteponer(prefix, resto))
      }
      contados.set(clave, resultado)
      return resultado
    }
    counter.add(cantidades[contar(raiz, [])]!)
    const recorrer = (grupo: number, km: number, raw: string) => {
      for (const { hijo, steps, length, text, marks, minimo } of grupos[grupo]!) {
        if (km + minimo > counter.bound) break
        const coste = km + length
        for (const i of marks) entries.push(path.length + i)
        path.push(...steps)
        if (hijo === -1) {
          if (count(path, coste, raw + text, entries)) found.push([...path])
        } else {
          recorrer(hijo, coste, raw + text)
        }
        path.length -= steps.length
        entries.length -= marks.length
      }
    }
    counter.choices.push({
      min: grupos[raiz]![0]!.minimo,
      collect() {
        recorrer(raiz, 0, '')
        return found.map((steps) => ({ start, steps }))
      },
    })
    return []
  }

  let visitas = 0
  let limite: ReturnType<typeof limitePorInicio> | undefined
  let repite: ReturnType<typeof pasosForzosos> | undefined
  const visit = (node: string, previous: Edge | undefined, changes: number, km: number) => {
    const opciones = continuations(node, previous)
    if (++visitas === graph.nodes.size + 1) {
      repite = pasosForzosos()
      // Solo merece otra búsqueda si se acumulan ramas. Con razón uno se
      // conservan los empates del mínimo y nunca se vuelve a entrar aquí.
      if (comparison?.ratio != null && comparison.ratio > 1) {
        const caminos = walk(graph, start, isGoal, mayPass, edgeOk, maxChanges, { ...comparison, ratio: 1 })
        const corto = sorted(caminos.map((steps) => ({ start, steps })))[0]
        if (corto) limite = limitePorInicio(graph, start, corto.steps, comparison.ratio)
      }
    }
    if (repite) {
      const e = repite.entradas.get(opciones)!
      for (const v of visited) {
        if (v !== e.nodo && (e.pasos & repite.marcas.get(v)!)) return
      }
    }
    const tope = limite?.(path) ?? Infinity
    for (const { next, steps, changes: extra, length, minimum } of opciones) {
      if (km + minimum > Math.min(bound, tope)) break
      if (comparison && km + minimum > comparison.km + 1e-9) {
        comparison.exceeded = true
        break
      }
      const total = changes + extra
      if (visited.has(next) || (maxChanges !== null && total > maxChanges)) continue
      path.push(...steps)
      if (isGoal(next)) record()
      else {
        visited.add(next)
        visit(next, steps.at(-1)![0], total, km + length)
        visited.delete(next)
      }
      path.length -= steps.length
    }
  }
  visit(start, undefined, 0, 0)
  return found
}

/** Redondeo a una décima, con la misma fórmula que el servidor. */
const round1 = (value: number) => Math.floor(value * 10 + 0.5) / 10

function rawLength(steps: Step[]): number {
  let total = 0
  for (const [edge] of steps) total += edge.length_km
  return total
}

function timeMin(edges: Edge[]): number | null {
  let hours = 0
  for (const edge of edges) {
    if (!edge.speed_kmh) return null
    hours += edge.length_km / edge.speed_kmh
  }
  return Math.floor(hours * 60 + 0.5)
}

function singleTrack(edges: Edge[]): number {
  let total = 0
  for (const edge of edges) if (edge.tracks === 1) total += edge.length_km
  return total
}

function toRoute(graph: Graph, start: string, steps: Step[]): Route {
  const name = (id: string) => graph.nodes.get(id)!.name
  // Trechos: aristas seguidas de la misma línea, con sus baipases dentro.
  const groups: { start: string; steps: Step[] }[] = []
  let at = start
  for (const step of steps) {
    // Donde se invierte la marcha (el mismo tramo dos veces seguidas) empieza otro trecho, aunque
    // siga por la misma línea: sus kilómetros se suman, no se restan.
    const group = groups.at(-1)
    const last = group?.steps.at(-1)![0]
    if (group && last && last.id !== step[0].id && lineKey(graph, last) === lineKey(graph, step[0])) group.steps.push(step)
    else groups.push({ start: at, steps: [step] })
    at = step[1]
  }
  let length = 0
  const legs = groups.map<RouteLeg>((group) => {
    const edges = group.steps.map(([e]) => e)
    const end = group.steps.at(-1)![1]
    const own = edges[0]!.line_id
    // El trecho es de la línea; si todo él va por un baipás, del baipás.
    const lineId = own === null || edges.every((e) => e.line_id === own) ? own : lineKey(graph, edges[0]!)
    // Por una línea, la distancia es la diferencia de sus kilómetros (lo que vaya por un baipás suyo,
    // la de los kilómetros del baipás); un enlace trae la suya.
    let legLength = edges[0]!.length_km
    if (own !== null) {
      legLength = 0
      let runLine = own
      let runStart = group.start
      let here = group.start
      for (const [edge, next] of group.steps) {
        if (edge.line_id !== null && edge.line_id !== runLine) {
          const km = graph.lineKm.get(runLine)!
          legLength += Math.abs(km.get(here)! - km.get(runStart)!)
          runLine = edge.line_id
          runStart = here
        }
        here = next
      }
      const km = graph.lineKm.get(runLine)!
      legLength += Math.abs(km.get(here)! - km.get(runStart)!)
    }
    length += legLength
    return {
      line_id: lineId,
      line_name: lineId !== null ? graph.lineNames.get(lineId)! : SKETCH_NAME,
      from_node_id: group.start,
      from_name: name(group.start),
      to_node_id: end,
      to_name: name(end),
      length_km: round1(legLength),
      time_min: timeMin(edges),
      single_track_km: round1(singleTrack(edges)),
    }
  })
  const edges = steps.map(([e]) => e)
  const end = steps.at(-1)![1]
  const inner = steps.slice(0, -1).map(([, n]) => graph.nodes.get(n)!)
  return {
    from_node_id: start,
    from_name: name(start),
    to_node_id: end,
    to_name: name(end),
    length_km: round1(length),
    time_min: timeMin(edges),
    single_track_km: round1(singleTrack(edges)),
    line_ids: [...new Set(legs.flatMap((leg) => (leg.line_id !== null ? [leg.line_id] : [])))],
    legs,
    via: [...new Set(inner.filter((n) => n.kind === 'estacion' && n.rank === 'principal').map((n) => n.name))],
    node_ids: [start, ...steps.map(([, n]) => n)],
    segment_ids: edges.map((e) => e.id),
    reverse_node_ids: steps.flatMap(([edge, node], i) => {
      const after = steps[i + 1]?.[0]
      if (!after) return []
      const sameSide = graph.nodes.get(node)?.kind === 'estacion' && reversalPair(graph, node, edge, after)
      return sameSide || after.id === edge.id || linkTurn(graph, node, edge, after) === 'reversal' ? [node] : []
    }),
  }
}

/** Del más corto al más largo; a igual longitud, por los tramos que recorre. */
function sorted(found: { start: string; steps: Step[] }[]): { start: string; steps: Step[] }[] {
  const keyed = found.map((f) => ({ f, length: rawLength(f.steps), ids: f.steps.map(([e]) => e.id) }))
  keyed.sort((x, y) => {
    if (x.length !== y.length) return x.length < y.length ? -1 : 1
    for (let i = 0; i < Math.min(x.ids.length, y.ids.length); i++) {
      if (x.ids[i] !== y.ids[i]) return x.ids[i]! < y.ids[i]! ? -1 : 1
    }
    return x.ids.length - y.ids.length
  })
  return keyed.map((k) => k.f)
}

/**
 * Lo que tienen en común los caminos que solo se distinguen por ir por un baipás o por lo que rodea:
 * la lista de sus tramos, con una misma marca en lugar de los tramos del baipás o de los de su línea
 * entre los dos nodos que el baipás une, cuando el camino los recorre de punta a punta.
 */
function bypassKey(graph: Graph, start: string, steps: Step[], spans: ReturnType<typeof bypassSpans>): string {
  const edges = steps.map(([e]) => e)
  if (!spans.length) return edges.map((e) => e.id).join('|')
  const nodes = [start, ...steps.map(([, n]) => n)]
  const key: string[] = []
  let i = 0
  while (i < edges.length) {
    let whole: { mark: string; next: number } | null = null
    for (const { parent, a, b } of spans) {
      if ((nodes[i] !== a && nodes[i] !== b) || lineKey(graph, edges[i]!) !== parent) continue
      // hasta el otro nodo sin salir de la línea ni cambiar entre ella y el baipás
      const far = nodes[i] === a ? b : a
      let j = i
      while (j < edges.length && edges[j]!.line_id === edges[i]!.line_id && nodes[j + 1] !== far) j++
      if (j < edges.length && edges[j]!.line_id === edges[i]!.line_id) {
        whole = { mark: `~${parent}:${a}:${b}`, next: j + 1 }
        break
      }
    }
    if (whole === null) {
      key.push(edges[i]!.id)
      i++
    } else {
      key.push(whole.mark)
      i = whole.next
    }
  }
  return key.join('|')
}

/** De los caminos que solo cambian un baipás por lo que rodea, el primero (el más corto). */
function* withoutBypassTwins(graph: Graph, ordered: { start: string; steps: Step[] }[]) {
  const seen = new Set<string>()
  const spans = bypassSpans(graph)
  for (const f of ordered) {
    const key = `${f.start}|${bypassKey(graph, f.start, f.steps, spans)}`
    if (!seen.has(key)) {
      seen.add(key)
      yield f
    }
  }
}

/** Dos brazos con una ida y vuelta a la estación, frente al tercer lado del triángulo. */
function viaBranchStation(graph: Graph, own: Step[], direct: Step[]): boolean {
  if (!direct.length || own.length < 4) return false
  const sides = graph.linkSides
  for (const [link, side] of sides.get(direct[0]![0].id) ?? []) {
    if (side === 0 || !direct.every(([edge]) => sides.get(edge.id)?.get(link) === side)) continue
    const arms = own.flatMap(([edge, at], i) => sides.get(edge.id)?.has(link) ? [{ i, edge, at }] : [])
    const used = new Set(arms.map(({ edge }) => sides.get(edge.id)!.get(link)))
    if (used.size !== 2 || !used.has(0) || !used.has(3 - side)) continue
    for (let k = 1; k < arms.length; k++) {
      const { i, edge: before, at } = arms[k - 1]!
      const { i: j, edge: after } = arms[k]!
      if (j <= i + 2 || own[j - 1]![1] !== at || !reversalPair(graph, at, before, after)) continue
      const via = own.slice(i + 1, j).map(([edge]) => edge.id)
      if (arms.length + via.length === own.length && via.length % 2 === 0 && via.every((id, p) => id === via[via.length - 1 - p])) return true
    }
  }
  return false
}

/** El enlace frente a una ida y vuelta a la estación que declara, aunque no forme triángulo. */
function viaLinkStation(graph: Graph, own: Step[], direct: Step[]): boolean {
  const link = direct[0]?.[0].line_id
  const station = link ? graph.linkReversalAt.get(link) : undefined
  if (!station || !direct.every(([edge]) => edge.line_id === link)) return false
  const nodes = own.map(([, node]) => node)
  const at = nodes.indexOf(station)
  if (at < 0 || nodes.lastIndexOf(station) !== at) return false
  let reach = 0
  while (at - reach > 0 && at + reach + 1 < nodes.length && nodes[at - reach - 1] === nodes[at + reach + 1]) reach++
  return reach > 0 && new Set(nodes).size === nodes.length - reach
}

/** Las partes distintas son exactamente el enlace y el paso por sus dos brazos con inversión. */
function stationArms(graph: Graph, own: Step[], direct: Step[]): boolean {
  const link = direct[0]?.[0].line_id
  if (!link || !graph.linkReversalAt.has(link) || !direct.every(([edge]) => edge.line_id === link)) return false
  const onArm = ([edge]: Step) => {
    const side = graph.linkSides.get(edge.id)?.get(link)
    return side === 1 || side === 2
  }
  return own.every(onArm) && new Set(own.map(([edge]) => edge.id)).size === own.length && own.some(([edge, at], i) => {
    const after = own[i + 1]?.[0]
    return after && linkTurn(graph, at, edge, after) === 'reversal'
  })
}

/**
 * Si un camino se aparta de otro más corto y da un rodeo desproporcionado hasta reencontrarlo. Se
 * quitan los tramos que los dos comparten al principio y al final y se compara lo que queda: el
 * camino se descarta si su parte propia mide más de `maxRatio` veces la del corto. Sin tramos
 * comunes es la comparación de las dos longitudes enteras, y vale igual en los dos sentidos.
 */
function strays(steps: Step[], shorter: Step[], maxRatio: number, comparisonGraph?: Graph): boolean {
  const shared = Math.min(steps.length, shorter.length)
  let head = 0
  while (head < shared && steps[head]![0].id === shorter[head]![0].id) head++
  let tail = 0
  while (tail < shared - head && steps[steps.length - 1 - tail]![0].id === shorter[shorter.length - 1 - tail]![0].id) tail++
  const own = steps.slice(head, steps.length - tail)
  const other = shorter.slice(head, shorter.length - tail)
  if (rawLength(own) <= rawLength(other) * maxRatio) return false
  if (comparisonGraph && [stationArms, viaBranchStation, viaLinkStation].some((esEstacion) => esEstacion(comparisonGraph, own, other))) {
    // Al comparar el enlace con su estación, se conserva el tope sobre el viaje completo.
    return rawLength(steps) > rawLength(shorter) * maxRatio
  }
  return true
}

/**
 * Recorridos distintos entre dos nodos con la red del escenario, del más corto al más largo: los
 * caminos que no pasan dos veces por el mismo nodo, cambian de línea como mucho `maxChanges`
 * veces (`null`, sin tope) y no dan un rodeo de más de `maxRatio` veces respecto a otro más corto,
 * medido donde se apartan de él (`strays`; `null`, sin descartar ninguno por largo). Un baipás es
 * parte de su línea: de los caminos que solo se distinguen por ir por él o por la estación que rodea
 * queda el más corto, y cuenta como un recorrido.
 */
export function findRoutes(
  graph: Graph,
  fromNodeId: string,
  toNodeId: string,
  scenario?: Scenario,
  maxChanges: number | null = DEFAULT_MAX_CHANGES,
  maxRatio: number | null = DEFAULT_MAX_RATIO,
): Route[] {
  for (const id of [fromNodeId, toNodeId]) {
    if (!graph.nodes.has(id)) throw new ScenarioError(`No hay ningún nodo con id ${id}`)
  }
  if (fromNodeId === toNodeId) return []
  const g = scenario ? applyScenario(graph, scenario) : graph
  // Por orden de longitud, una ruta más larga no puede desplazar a las ya
  // aceptadas. Si faltan rutas, se amplía la distancia y se incluyen los empates.
  const lower = distancesTo(g, toNodeId).get(fromNodeId) ?? 0
  // Tras el enlace de Plasencia de Jalón hay muchos rodeos por el Ebro.
  // El primer radio solo evita explorarlos cuando ya hay doce caminos más cortos.
  const regular = Math.max(1, lower * 2)
  const comparison = { destination: toNodeId, ratio: maxRatio, km: Math.max(1, lower * 1.25), exceeded: false }
  for (;;) {
    comparison.exceeded = false
    const found = walk(
      g,
      fromNodeId,
      (n) => n === toNodeId,
      () => true,
      () => true,
      maxChanges,
      comparison,
    ).map((steps) => ({ start: fromNodeId, steps }))
    const kept: typeof found = []
    for (const candidate of withoutBypassTwins(g, sorted(found))) {
      if (maxRatio !== null && kept.some((shorter) => strays(candidate.steps, shorter.steps, maxRatio, g))) continue
      kept.push(candidate)
      // Un candidato posterior ya no puede cambiar los primeros recorridos aceptados.
      if (kept.length === MAX_ROUTES) break
    }
    const shortest = kept[0]
    if (
      !comparison.exceeded || kept.length === MAX_ROUTES ||
      (shortest && maxRatio !== null && maxRatio >= 1 && rawLength(shortest.steps) * maxRatio <= comparison.km)
    ) {
      return kept.map((f) => toRoute(g, f.start, f.steps))
    }
    comparison.km = comparison.km < regular ? regular : comparison.km * 2
  }
}

/** Los tramos de la línea entre dos de sus nodos, en el sentido en que crecen sus kilómetros. */
function along(graph: Graph, lineId: string, a: string, b: string): Step[] {
  const km = graph.lineKm.get(lineId)!
  const lo = km.get(a)!
  const hi = km.get(b)!
  const steps: { at: number; step: Step }[] = []
  for (const edge of graph.edges) {
    if (edge.line_id !== lineId || !km.has(edge.a) || !km.has(edge.b)) continue
    const [near, far] = km.get(edge.a)! <= km.get(edge.b)! ? [edge.a, edge.b] : [edge.b, edge.a]
    if (km.get(near)! >= lo && km.get(far)! <= hi) steps.push({ at: km.get(near)!, step: [edge, far] })
  }
  return steps.sort((x, y) => x.at - y.at).map((s) => s.step)
}

/**
 * Rodeos que salvan el tramo `segmentId` cerrado, del más corto al más largo. Un rodeo sale de la
 * línea del tramo en un nodo situado antes del cierre, no vuelve a tocarla hasta un nodo situado
 * después y no usa ninguno de sus tramos. El resto del escenario se aplica también.
 *
 * Como en `findRoutes`, se descarta el rodeo desproporcionado respecto a otro más corto (`maxRatio`;
 * `null`, sin descartar ninguno). Para comparar dos rodeos que salen de la línea y vuelven a ella en
 * nodos distintos, se completa cada uno con los tramos de la propia línea hasta cubrir el mismo
 * trecho. El más corto se conserva siempre, y `omitted` cuenta los que se dejan fuera.
 */
export function closureDetours(
  graph: Graph,
  segmentId: string,
  scenario?: Scenario,
  maxRatio: number | null = DEFAULT_MAX_RATIO,
): ClosureDetours {
  const closed = graph.edges.find((e) => e.id === segmentId)
  if (!closed || closed.line_id === null) throw new ScenarioError(`No hay ningún tramo con id ${segmentId}`)
  const lineId = closed.line_id
  const km = graph.lineKm.get(lineId)!
  const [lo, hi] = [km.get(closed.a)!, km.get(closed.b)!].sort((x, y) => x - y) as [number, number]
  const g = applyScenario(graph, withClosures(scenario ?? emptyScenario(), [segmentId]))
  const onLine = [...km.keys()]
  // Los nodos anteriores, del más cercano al tramo al más lejano.
  const before = onLine.filter((n) => km.get(n)! <= lo).sort((x, y) => km.get(y)! - km.get(x)!)
  const after = new Set(onLine.filter((n) => km.get(n)! >= hi))
  const counter = detourCounter(g, Math.max(...km.values()) - Math.min(...km.values()), maxRatio)
  for (const start of before) {
    walk(
      g,
      start,
      (n) => after.has(n),
      (n) => !km.has(n),
      (e) => e.line_id !== lineId,
      null,
      undefined,
      counter,
    )
  }
  // Se comienza por la salida con el desvío más corto, aunque quede lejos del cierre.
  const found = counter.choices.sort((a, b) => a.min - b.min).flatMap(({ collect }) => collect())
  const unique = [...withoutBypassTwins(g, sorted(found))]
  let ordered = unique
  if (maxRatio !== null) {
    const whole = (f: { start: string; steps: Step[] }, first: string, last: string): Step[] => [
      ...along(graph, lineId, first, f.start),
      ...f.steps,
      ...along(graph, lineId, f.steps.at(-1)![1], last),
    ]
    const kept: typeof ordered = []
    for (const candidate of ordered) {
      const end = candidate.steps.at(-1)![1]
      const strayed = kept.some((shorter) => {
        const first = km.get(candidate.start)! <= km.get(shorter.start)! ? candidate.start : shorter.start
        const shorterEnd = shorter.steps.at(-1)![1]
        const last = km.get(end)! >= km.get(shorterEnd)! ? end : shorterEnd
        return strays(whole(candidate, first, last), whole(shorter, first, last), maxRatio)
      })
      if (!strayed) kept.push(candidate)
      if (kept.length === MAX_ROUTES) break
    }
    ordered = kept
  }
  const listed = ordered.slice(0, MAX_ROUTES)
  return {
    detours: listed.map((f) => ({ route: toRoute(g, f.start, f.steps), closed_line_length_km: round1(km.get(f.steps.at(-1)![1])! - km.get(f.start)!) })),
    omitted: counter.total - listed.length,
  }
}
