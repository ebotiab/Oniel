// Comparador de recorridos: qué recorridos entre dos estaciones se enseñan, cuáles están cortados
// hoy, cómo se nombran y qué trenes directos sigue cada uno. El cálculo de los recorridos es el del
// grafo (`src/routing`), el mismo que hace el servidor; aquí solo se decide cómo se presentan. No
// usa la API: funciona igual con la instantánea estática. El método está en `docs/simulacion.md`,
// «Comparar recorridos».

import type { InterruptionOut, LineSummary, NodeCall, Route, SegmentOut } from '../data/types.ts'
import { findRoutes, MAX_ROUTES, type Graph } from '../routing/graph.ts'
import { ScenarioError, scenarioFromCode, scenarioToCode, withClosures, type Scenario } from '../routing/scenario.ts'
import { formatLength, lineKind, parentOf, shortStop } from './state.ts'

/** Recorridos que se enseñan, del más corto al más largo. El grafo ya descarta los desproporcionados. */
export const RECORRIDOS_A_LA_VISTA = 3

/** Por qué un recorrido no se puede hacer entero: una interrupción real vigente o un cierre del escenario. */
export interface Corte {
  id: string
  from_name: string
  to_name: string
  /** La interrupción registrada; nula si el corte es un cierre hipotético del escenario. */
  interruption: InterruptionOut | null
}

export interface Recorrido {
  /** Clave estable del recorrido: los tramos que recorre. */
  key: string
  route: Route
  /** «Por la alta velocidad», «Por Ciudad Real», «Por Córdoba y la línea convencional». */
  titulo: string
  /** «Invierte la marcha en Córdoba.», cuando las vías no le dejan girar y tiene que llegar a una estación y volver. */
  inversion: string | null
  /** «Recorre tres líneas», cuando encadena más de una. */
  lineas: string | null
  /** Lo que el recorrido rodea por un baipás y cuánto más recorre el tren que entra en esas estaciones. */
  baipases: string | null
  cortes: Corte[]
  /** El más corto que no está cortado, cuando el más corto de todos sí lo está. */
  alternativa: boolean
  /** Primer y último tramo de cada trecho: un tren que pasa por todos sigue este recorrido. */
  tramosClave: string[]
}

export interface Comparacion {
  recorridos: Recorrido[]
  /** Los que el grafo encuentra y no se enseñan por pasar de `RECORRIDOS_A_LA_VISTA`. */
  ocultos: number
  /** Todos los omitidos miden más que cualquiera de los visibles. */
  ocultosMasLargos: boolean
  /** Todos los recorridos a la vista están cortados y no hay otro que no lo esté. */
  sinPaso: boolean
  /** El escenario de la URL no se entiende o no encaja con la red: se ha ignorado. */
  escenarioIlegible: boolean
  /** Cierres y velocidades del escenario, en palabras, para decir con qué red se compara. Las vías supuestas van aparte. */
  escenario: string[]
  /**
   * Los recorridos que usarían una vía supuesta del escenario, del más corto al más largo. Cuando el
   * escenario trae alguna, `recorridos` son los de la red tal como está: lo que existe y lo que no
   * van en listas distintas.
   */
  supuestos: Recorrido[]
}

/** Recorridos por una vía supuesta que se enseñan. */
export const SUPUESTOS_A_LA_VISTA = 2

/** Un tramo del recorrido que es una vía supuesta del escenario y no un tramo de la red. */
export function esViaSupuesta(segmentId: string): boolean {
  return segmentId.startsWith('enlace:')
}

/** Distancia en línea recta entre dos puntos, en kilómetros: lo mínimo que mediría una vía entre ellos. */
export function lineaRecta(a: { lon: number; lat: number }, b: { lon: number; lat: number }): number {
  const rad = (g: number) => (g * Math.PI) / 180
  const h = Math.sin(rad(b.lat - a.lat) / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2
  return 2 * 6371.0088 * Math.asin(Math.sqrt(h))
}

function mismosNodos(a: Route, b: Route): boolean {
  return a.node_ids.length === b.node_ids.length && a.node_ids.every((id, i) => id === b.node_ids[i])
}

const NUMERO = ['cero', 'una', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho']

/** «A», «A y B», «A, B y C». */
export function enumerar(nombres: string[]): string {
  if (nombres.length <= 1) return nombres.join('')
  return `${nombres.slice(0, -1).join(', ')} y ${nombres[nombres.length - 1]}`
}

/** Minutos como los dice un horario: «40 min», «1 h 21 min», «2 h». */
export function formatDuracion(minutos: number): string {
  const h = Math.floor(minutos / 60)
  const m = minutos % 60
  if (h === 0) return `${m} min`
  return m === 0 ? `${h} h` : `${h} h ${m} min`
}

/** El día de servicio continúa tras medianoche solo si lo indica el horario. */
function minutoDeServicio(hora: string): number {
  return Number(hora.slice(0, 2)) * 60 + Number(hora.slice(3, 5)) + (hora.endsWith(' (+1)') ? 24 * 60 : 0)
}

export function minutosEntre(desde: string, hasta: string): number {
  return minutoDeServicio(hasta) - minutoDeServicio(desde)
}

function leerEscenario(code: string | undefined): { scenario: Scenario; ilegible: boolean } {
  try {
    return { scenario: scenarioFromCode(code ?? ''), ilegible: false }
  } catch {
    return { scenario: scenarioFromCode(''), ilegible: true }
  }
}

/** «Recorre tres líneas», o «Recorre dos líneas y la vía supuesta»: la vía que no existe no cuenta como línea. */
function lineasDe(route: Route): string | null {
  // Una variante puede salir de una línea y regresar a ella. En ese
  // caso hay tres partes del viaje, pero solo dos líneas distintas.
  const reales = route.line_ids.length
  const supuesta = route.legs.some((leg) => !leg.line_id)
  if (route.legs.length < 2) return null
  const n = `${NUMERO[reales] ?? reales} ${reales === 1 ? 'línea' : 'líneas'}`
  return supuesta ? `Recorre ${n} y la vía supuesta` : `Recorre ${n}`
}

/** Ciudades o estaciones que caben en el nombre de un recorrido. */
const NOMBRES_EN_EL_TITULO = 3

/** Como mucho `NOMBRES_EN_EL_TITULO`, repartidos por el recorrido: el primero, el último y los de en medio. */
function repartidos(nombres: string[]): string[] {
  if (nombres.length <= NOMBRES_EN_EL_TITULO) return nombres
  return Array.from({ length: NOMBRES_EN_EL_TITULO }, (_, i) => nombres[Math.round((i * (nombres.length - 1)) / (NOMBRES_EN_EL_TITULO - 1))]!)
}

/** «Por la alta velocidad» o «Por la línea convencional», según por dónde va la mayor parte del recorrido. */
function porTipoDeLinea(route: Route, lines: Map<string, LineSummary>): string {
  const largo = route.legs.reduce<Route['legs'][number] | undefined>((a, b) => (a && a.length_km >= b.length_km ? a : b), undefined)
  const line = largo?.line_id ? lines.get(largo.line_id) : undefined
  if (!line) return 'Por la vía supuesta'
  return lineKind(line) === 'alta velocidad' ? 'Por la alta velocidad' : 'Por la línea convencional'
}

/** Un nombre sin acentos ni signos, para comparar el de una estación con el de una ciudad. */
const llano = (texto: string) =>
  texto
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()

// En las Vegas Bajas los tres enlaces permiten cambiar de vía. La distancia
// redondeada no distingue los caminos. Basta indicar qué apeaderos quedan
// en el trazado, aunque el tren no haga parada en ellos.
function vegasBajas(route: Route): string | null {
  const nodos = route.node_ids
  if (!nodos.includes('bif-san-nicolas') || !(nodos.includes('bif-la-isla') || nodos.includes('bif-la-isla-026'))) return null
  const lugares = nodos.flatMap((id) => {
    if (id === 'garrovilla-las-vegas') return ['La Garrovilla']
    if (id === 'guadiana') return ['Guadiana']
    if (id === 'montijo' && !(nodos.includes('garrovilla-las-vegas') && nodos.includes('guadiana'))) return ['Montijo']
    return []
  })
  return lugares.length ? enumerar(lugares) : 'la línea nueva de Extremadura'
}

// Dos túneles de ancho ibérico entre las mismas estaciones. La vía de
// alta velocidad bajo Atocha tiene otros extremos.
const tunelesDeMadrid = new Map([
  ['enlace-atocha-chamartin', 'Recoletos'],
  ['enlace-tunel-sol', 'Sol'],
])

function tunelDeMadrid(route: Route): string | undefined {
  const linea = route.line_ids.find((id) => tunelesDeMadrid.has(id))
  return linea && tunelesDeMadrid.get(linea)
}

/**
 * Pone nombre a los recorridos de una lista. El de una sola línea se llama por su tipo («Por la alta
 * velocidad»). El que encadena varias, por las ciudades por las que pasa: las de las zonas (las de
 * la lista de líneas) con estación en el recorrido y las estaciones en las que cambia de línea. De
 * ellas se quedan las que no están en todos los demás recorridos de la lista, que son las que lo
 * distinguen. Nunca se nombra por sus bifurcaciones: quien llega no sabe dónde están.
 */
function nombrar(recorridos: Recorrido[], graph: Graph, lines: Map<string, LineSummary>): void {
  const ciudades = [...new Set([...lines.values()].flatMap((l) => l.zone?.cities ?? []))].map((c) => ({ nombre: c, clave: llano(c) }))
  const ciudadDe = (nodeId: string): string | null => {
    const node = graph.nodes.get(nodeId)
    if (node?.kind !== 'estacion') return null
    const nombre = llano(node.name)
    return ciudades.find((c) => nombre.startsWith(c.clave))?.nombre ?? null
  }
  const pasos = recorridos.map(({ route }) => {
    if (route.legs.length < 2) return []
    const extremos = new Set([ciudadDe(route.from_node_id), ciudadDe(route.to_node_id)])
    const cambios = new Set(route.legs.slice(0, -1).map((leg) => leg.to_node_id))
    const hitos = route.node_ids.slice(1, -1).flatMap((id) => {
      const ciudad = ciudadDe(id)
      if (ciudad) return extremos.has(ciudad) ? [] : [ciudad]
      const node = graph.nodes.get(id)
      return cambios.has(id) && node?.kind === 'estacion' ? [shortStop(node.name)] : []
    })
    return [...new Set(hitos)]
  })
  recorridos.forEach((r, i) => {
    const mios = pasos[i]!
    const otros = pasos.filter((_, j) => j !== i)
    const propios = otros.length ? mios.filter((n) => !otros.every((o) => o.includes(n))) : mios
    const nombres = repartidos(propios.length ? propios : mios)
    r.titulo = nombres.length ? `Por ${enumerar(nombres)}` : porTipoDeLinea(r.route, lines)
    // Si todos sus nombres están también en los demás («Por Córdoba», cuando todos pasan por
    // Córdoba), se le añade el tipo de la línea que solo recorre él.
    if (mios.length && !propios.length && otros.length) {
      const propia = r.route.line_ids.find((id) => recorridos.every((o) => o === r || !o.route.line_ids.includes(id)))
      const line = propia ? lines.get(propia) : undefined
      if (line) r.titulo += lineKind(line) === 'alta velocidad' ? ' y la alta velocidad' : ' y la línea convencional'
    }
  })
  const estacionesDeInversion = new Set(graph.linkReversalAt.values())
  for (const r of recorridos) {
    // Si la estación tiene dos anchos, el trayecto puede empezar o acabar en el
    // acceso al cambiador. En Burgos las dos salidas dan la misma longitud.
    const nodos = r.route.node_ids
    const extremos = [[nodos[0], r.route.segment_ids[0]], [nodos.at(-1), r.route.segment_ids.at(-1)]] as const
    const porCambiador = extremos.some(([id, tramo]) => {
      if (!id || !tramo) return false
      const linea = graph.adjacent.get(id)?.find((e) => e.id === tramo)?.line_id
      return linea && graph.linkOf.has(linea) && recorridos.some((o) => !o.route.segment_ids.includes(tramo))
    })
    if (porCambiador) {
      const cambio = nodos.map((id) => graph.nodes.get(id)).find((n) => n?.kind === 'cambiador')
      if (cambio) {
        r.titulo = 'Por el ' + cambio.name.replace(/^Cambiador/, 'cambiador')
        continue
      }
    }
    // El cambiador de Villamuriel desemboca a mitad del ramal de Magaz.
    // Una entrada por ese lado no implica haber pasado por Magaz.
    const tramos = new Set(r.route.segment_ids)
    const ramales = r.route.segment_ids.flatMap((id) => [...(graph.linkSides.get(id) ?? [])]).filter(([linea, lado]) => lado === 0 && graph.linkReversalAt.has(linea))
    const enlace = ramales.find(([linea]) => [...graph.linkSides].every(([id, lados]) => lados.get(linea) !== 0 || tramos.has(id)))
    const nombre = enlace && graph.lineNames.get(enlace[0])
    if (nombre) r.titulo = `Por el ${nombre.replace(/^Enlace/, 'enlace').replace(/^Ramal/, 'ramal')}`
    else if (r.route.reverse_node_ids.some((id) => estacionesDeInversion.has(id))) {
      r.titulo = `Por ${enumerar(r.route.reverse_node_ids.map((id) => shortStop(graph.nodes.get(id)?.name)))}`
    } else if (ramales.length) {
      const cambiador = r.route.node_ids.map((id) => graph.nodes.get(id)).find((n) => n?.kind === 'cambiador')
      if (cambiador) r.titulo = `Por el ${cambiador.name.replace(/^Cambiador/, 'cambiador')}`
    }
  }
  // Las mismas estaciones pueden tener dos accesos de distinto ancho.
  // Cuando los nombres coinciden, se indica el cambiador que los distingue.
  const titulos = recorridos.map((r) => r.titulo)
  recorridos.forEach((r, i) => {
    const iguales = recorridos.filter((_, j) => j !== i && titulos[i] === titulos[j])
    if (!iguales.length) return
    const cambio = r.route.node_ids.find((id) => graph.nodes.get(id)?.kind === 'cambiador'
      && iguales.every((otro) => !otro.route.node_ids.includes(id)))
    const nombre = cambio && graph.nodes.get(cambio)?.name
    if (nombre) r.titulo = 'Por el ' + nombre.replace(/^Cambiador/, 'cambiador')
  })
  // Atocha y Chamartín son comunes, pero no se cambia de túnel en Nuevos
  // Ministerios. Nombrar también el paso cuando el viaje sigue fuera de Madrid.
  const tuneles = recorridos.map((r) => tunelDeMadrid(r.route))
  if (tuneles.includes('Sol') && tuneles.includes('Recoletos')) {
    recorridos.forEach((r, i) => {
      const paso = tuneles[i]
      if (!paso) return
      r.titulo = r.titulo === 'Por la línea convencional' || r.route.legs.length === 1
        ? 'Por ' + paso
        : r.titulo + ' · por ' + paso
    })
  }
  // Dos recorridos con el mismo nombre se distinguen por el tipo de la línea que solo recorre uno.
  for (const r of recorridos) {
    const iguales = recorridos.filter((o) => o !== r && o.titulo === r.titulo)
    if (!iguales.length || !r.titulo.startsWith('Por ') || /^Por la (alta velocidad|línea convencional|vía supuesta)$/.test(r.titulo)) continue
    const propia = r.route.line_ids.find((id) => iguales.every((o) => !o.route.line_ids.includes(id)))
    const line = propia ? lines.get(propia) : undefined
    if (line) r.titulo += lineKind(line) === 'alta velocidad' ? ' y la alta velocidad' : ' y la línea convencional'
  }
  // Una variante sin paradas puede unir los mismos nodos que la vía directa.
  // Un tren puede pasar por el río Lena, por Olloniego o por ambos.
  for (const r of recorridos) {
    const paralelas = recorridos.filter((o) => o !== r && mismosNodos(o.route, r.route))
    if (!paralelas.length) continue
    const variantes = r.route.line_ids.flatMap((id) => {
      if (paralelas.every((o) => o.route.line_ids.includes(id))) return []
      const nombre = lines.get(id)?.name
      if (nombre?.startsWith('Variante de ')) return ['la ' + nombre.replace(/^Variante/, 'variante')]
      const por = nombre?.split(' por ')[1]
      return por ? [por] : []
    })
    if (variantes.length) r.titulo = 'Por ' + enumerar(variantes)
  }
  // Dentro de un mismo corredor hay recorridos que combinan ambas vías.
  const vegas = recorridos.filter((r) => vegasBajas(r.route))
  if (vegas.length > 1) {
    for (const r of vegas) {
      const paso = vegasBajas(r.route)!
      const por = r.route.node_ids.filter((id) =>
        ['merida', 'canaveral', 'plasencia', 'ciudad-real'].includes(id) &&
        vegas.some((o) => !o.route.node_ids.includes(id)),
      ).map((id) => shortStop(graph.nodes.get(id)?.name))
      r.titulo = 'Por ' + (por.length ? enumerar(por) + ' · ' : '') + paso
    }
  }
  // Y dos de una sola línea del mismo tipo (dos líneas convencionales), por el nombre de su línea.
  for (const r of recorridos) {
    const line = r.route.legs.length === 1 && r.route.legs[0]?.line_id ? lines.get(r.route.legs[0].line_id) : undefined
    if (line && recorridos.some((o) => o !== r && o.titulo === r.titulo)) r.titulo = `Por la ${line.name.replace(/^Línea/, 'línea')}`
  }
}

/** «Invierte la marcha en Córdoba.», o nada si el recorrido no la invierte. */
function inversionDe(route: Route, graph: Graph): string | null {
  const donde = [...new Set(route.reverse_node_ids.map((id) => shortStop(graph.nodes.get(id)?.name)))].filter(Boolean)
  return donde.length ? `Invierte la marcha en ${enumerar(donde)}.` : null
}

/**
 * Lo que un recorrido rodea por sus baipases, en una frase, o nada si no va por ninguno. Un baipás es
 * parte de su línea y el recorrido se mide por él; la frase dice qué estaciones deja a un lado y cuánto
 * más recorre el tren que para en ellas.
 */
function baipasesDe(route: Route, graph: Graph, lines: Map<string, LineSummary>, segments: Map<string, SegmentOut>): string | null {
  const suyos = new Set(route.segment_ids)
  const rodeados: string[] = []
  const estaciones: string[] = []
  let ahorro = 0
  for (const line of lines.values()) {
    const propios = [...segments.values()].filter((s) => s.line_id === line.id)
    if (!line.bypass_of || !propios.length || !propios.every((s) => suyos.has(s.id))) continue
    const km = graph.lineKm.get(line.id)
    const enLinea = graph.lineKm.get(line.bypass_of)
    if (!km || !enLinea) continue
    const extremos = [...km.keys()].filter((n) => enLinea.has(n)).sort((a, b) => enLinea.get(a)! - enLinea.get(b)!)
    const [a, b] = [extremos[0], extremos.at(-1)]
    if (!a || !b || a === b) continue
    rodeados.push(line.name.replace(/^Baipás de /, ''))
    ahorro += enLinea.get(b)! - enLinea.get(a)! - Math.abs(km.get(b)! - km.get(a)!)
    for (const [id, at] of [...enLinea].sort((x, y) => x[1] - y[1])) {
      const node = graph.nodes.get(id)
      if (node?.kind === 'estacion' && node.rank === 'principal' && at > enLinea.get(a)! && at < enLinea.get(b)!) estaciones.push(node.name)
    }
  }
  if (!rodeados.length) return null
  const rodea = `Rodea ${enumerar(rodeados)} por ${rodeados.length === 1 ? 'su baipás' : 'sus baipases'}`
  if (!estaciones.length) return `${rodea}.`
  return `${rodea}; el tren que para en ${enumerar(estaciones.map((e, i) => (i ? `en ${e}` : e)))} recorre ${formatLength(ahorro)} más.`
}

/**
 * Primer y último tramo de cada trecho del recorrido. Un baipás o un enlace es parte de su línea: no abre trecho, y
 * así el tren que entra en la estación que el baipás rodea sigue contando en el recorrido.
 */
function tramosClave(graph: Graph, route: Route, segments: Map<string, SegmentOut>, lines: Map<string, LineSummary>): string[] {
  const clave = new Set<string>()
  let anterior: string | null | undefined
  let ultimo: string | undefined
  for (const id of route.segment_ids) {
    // Un enlace hipotético no es un tramo de ninguna línea ni tiene trenes: cuenta como trecho propio.
    const lados = graph.linkSides.get(id)
    // El enlace y los dos brazos de la estación distinguen los trenes, también en sentido inverso.
    if (lados && [...lados.keys()].some((linea) => graph.linkReversalAt.has(linea))) clave.add(id)
    const propia = segments.get(id)?.line_id ?? null
    const lineId = propia === null ? null : (parentOf(lines.get(propia) ?? {}) ?? propia)
    if (lineId !== anterior || lineId === null) {
      if (ultimo) clave.add(ultimo)
      clave.add(id)
    }
    anterior = lineId
    ultimo = id
  }
  if (ultimo) clave.add(ultimo)
  return [...clave]
}

/**
 * Los recorridos que el comparador enseña entre dos nodos. Los cierres del escenario y las
 * interrupciones vigentes no quitan recorridos: los señalan como cortados, para que se vea cuál se
 * pierde y cuál queda. Los enlaces y las velocidades del escenario sí cambian la red.
 */
export function compararRecorridos(
  graph: Graph,
  network: { lines: LineSummary[]; segments: SegmentOut[] },
  from: string,
  to: string,
  interrupted: Map<string, InterruptionOut[]>,
  scenarioCode?: string,
  maxRatio?: number,
): Comparacion {
  const leido = leerEscenario(scenarioCode)
  let { scenario } = leido
  let ilegible = leido.ilegible
  const lines = new Map(network.lines.map((l) => [l.id, l]))
  const segments = new Map(network.segments.map((s) => [s.id, s]))
  const base: Scenario = { ...scenario, closures: [] }
  let found: Route[]
  try {
    found = findRoutes(graph, from, to, base, undefined, maxRatio)
    // un cierre sobre un tramo que no existe hace el escenario inválido, como en el servidor
    for (const id of scenario.closures) if (!segments.has(id)) throw new ScenarioError(id)
  } catch (e) {
    if (!(e instanceof ScenarioError)) throw e
    scenario = scenarioFromCode('')
    ilegible = true
    found = findRoutes(graph, from, to, undefined, undefined, maxRatio)
  }
  const cerrados = new Set(scenario.closures)
  const cortesDe = (route: Route): Corte[] => {
    const cortes = new Map<string, Corte>()
    for (const id of route.segment_ids) {
      const s = segments.get(id)
      if (cerrados.has(id) && s) cortes.set(id, { id, from_name: s.from_name, to_name: s.to_name, interruption: null })
      for (const i of interrupted.get(id) ?? []) cortes.set(i.id, { id: i.id, from_name: i.from_name, to_name: i.to_name, interruption: i })
    }
    return [...cortes.values()]
  }
  const presentar = (route: Route): Recorrido => ({
    key: route.segment_ids.join('|'),
    route,
    titulo: porTipoDeLinea(route, lines),
    inversion: inversionDe(route, graph),
    lineas: lineasDe(route),
    baipases: baipasesDe(route, graph, lines, segments),
    cortes: cortesDe(route),
    alternativa: false,
    tramosClave: tramosClave(graph, route, segments, lines),
  })
  // En León se puede cambiar de ancho dos veces antes de llegar al andén.
  // Al elegir tres opciones, una combinación así dejaría fuera la vía de
  // Sahagún. Se conserva el camino más corto y se da prioridad a los que
  // no encadenan dos cambiadores entre las mismas estaciones.
  const dobleCambio = (route: Route): boolean => {
    let cambio = false
    for (const id of route.node_ids) {
      const tipo = graph.nodes.get(id)?.kind
      if (tipo === 'estacion') cambio = false
      if (tipo !== 'cambiador') continue
      if (cambio) return true
      cambio = true
    }
    return false
  }
  // Si el más corto está interrumpido, no llenar el comparador con variaciones
  // que tropiezan con el mismo corte. Desde Chamartín, tanto Alcázar como
  // Cuenca llevan a Cieza. Interesa ver también los dos caminos abiertos por Elche.
  // La vía nueva y la antigua entre La Isla y San Nicolás empatan a la
  // décima. Entre los empates se enseñan primero ambas vías completas
  // y el acceso a Montijo por sus dos enlaces, también a la vuelta.
  const ordenVegas = (r: Route) => {
    if (!vegasBajas(r) || !r.node_ids.includes('montijo')) return 0
    const este = r.node_ids.includes('garrovilla-las-vegas')
    const oeste = r.node_ids.includes('guadiana')
    return este && oeste ? 1 : !este && !oeste ? 2 : 3
  }
  // Al ampliar la búsqueda, los enlaces de Montijo pueden llenar las doce
  // plazas antes de llegar al rodeo por Plasencia. Consultar también las
  // opciones con hasta tres cambios de línea, sobre el mismo escenario.
  const entradasDirectas = new Set<string>()
  if (maxRatio === 100 && found.length === MAX_ROUTES &&
    found.some((r) => vegasBajas(r) && r.node_ids.includes('canaveral'))) {
    const directas = findRoutes(graph, from, to, base, 3, maxRatio)
    const clave = (r: Route) => r.segment_ids.join('|')
    for (const r of directas) entradasDirectas.add(clave(r))
    found = [...directas, ...found.filter((r) => !entradasDirectas.has(clave(r)))].slice(0, MAX_ROUTES)
  }
  if (found.some(vegasBajas)) found.sort((a, b) => a.length_km - b.length_km || ordenVegas(a) - ordenVegas(b))
  const cortesDelPrimero = new Set(found[0]?.segment_ids.flatMap(id =>
    interrupted.get(id)?.map(i => i.id) ?? [],
  ))
  const repiteCorte = (ruta: Route) => cortesDelPrimero.size > 0 &&
    ruta.segment_ids.some(id => interrupted.get(id)?.some(i => cortesDelPrimero.has(i.id)))
  // El rodeo por Montijo puede volver a la misma bifurcación tras
  // invertir allí. De Madrid a Mérida se prioriza el acceso por Puertollano.
  const aplazados = new Set(found.slice(1).filter((r) =>
    dobleCambio(r) || repiteCorte(r) || r.reverse_node_ids.includes('montijo'),
  ))
  // Si se llega tanto por un enlace como invirtiendo en su estación, reservar sitio
  // para ambas opciones antes de repetir el mismo acceso por una variante local.
  // Así, en Galicia, Portela y Padrón no desplazan a los trenes que entran en Santiago.
  // Si el viaje continúa más allá de Córdoba, los dos accesos a Santa
  // Justa pueden repetir el mismo itinerario por Perales, por Atocha o
  // con inversión en Córdoba. Conservar el acceso sin cambio de ancho
  // cuando deja libre el mismo camino. Un cierre puede distinguirlos.
  const sevilla = 'sevilla-santa-justa'
  const extremo = from === sevilla || to === sevilla
  const acceso = 'lav-madrid-sevilla:majarabique:sevilla-santa-justa'
  const desdeAguja = (r: Route) => {
    const pos = r.node_ids.indexOf('majarabique')
    return (from === sevilla ? r.segment_ids.slice(pos) : r.segment_ids.slice(0, pos)).join('|')
  }
  const sinCambio = new Set<string>()
  if (extremo && from !== 'cordoba' && to !== 'cordoba') {
    for (const r of found) {
      if (r.node_ids.includes('cordoba') && r.segment_ids.includes(acceso) && !aplazados.has(r) && !cortesDe(r).length) {
        sinCambio.add(desdeAguja(r))
      }
    }
  }
  const preferidos = found.filter((r) => {
    if (aplazados.has(r)) return false
    if (!sinCambio.size || !r.node_ids.includes('cambiador-majarabique') || cortesDe(r).length) return true
    return !sinCambio.has(desdeAguja(r))
  })
  // Desde Cáceres o desde Madrid hay también accesos por Mérida o por
  // Cañaveral. Reservar un sitio para cada acceso antes de repetirlo.
  const entradas = new Set<string>()
  const prioridad = (r: Route) => Number(entradasDirectas.has(r.segment_ids.join('|')))
  const porAcceso = entradasDirectas.size
    ? [...preferidos].sort((a, b) => prioridad(b) - prioridad(a))
    : preferidos
  // Si solo cambia el túnel de Madrid, dejar sitio antes a las demás
  // opciones. Hacia Murcia, por ejemplo, se comparan Cieza y Elche.
  // Un corte en un túnel distingue los dos caminos.
  const porMadrid = new Set<string>()
  const distintas = porAcceso.filter((r) => {
    if (tunelDeMadrid(r)) {
      const resto = r.segment_ids.filter((id) => !tunelesDeMadrid.has(segments.get(id)!.line_id))
      const clave = [resto.join('|'), ...cortesDe(r).map((c) => c.id)].join('/')
      if (porMadrid.has(clave)) return false
      porMadrid.add(clave)
    }
    if (!vegasBajas(r)) return true
    const entrada = r.node_ids.filter((id) => ['merida', 'canaveral', 'plasencia', 'ciudad-real'].includes(id)).join('|')
    if (entradas.has(entrada)) return false
    entradas.add(entrada)
    return true
  })
  const visibles = [...distintas, ...preferidos.filter((r) => !distintas.includes(r))].slice(0, RECORRIDOS_A_LA_VISTA)
  if (preferidos.length > visibles.length) {
    // En Asturias, combinar Villallana y Olloniego da cuatro opciones
    // con idénticas paradas. Dejar sitio para el rodeo por Busdongo.
    const primera = visibles[0]
    if (primera && visibles.every((r) => mismosNodos(r, primera))) {
      const distinta = preferidos.find((r) => !mismosNodos(r, primera))
      if (distinta) visibles[visibles.length - 1] = distinta
    }
    for (const [enlace, estacion] of graph.linkReversalAt) {
      // Hacia el cambiador de Villamuriel se usa solo un brazo de Magaz.
      // Ese recorrido no repite el acceso que atraviesa todo el ramal.
      const tramos = network.segments.filter((s) => s.line_id === enlace)
      if (!tramos.length) continue
      const invierte = (r: Route) => r.reverse_node_ids.includes(estacion)
      const directo = (r: Route) => !invierte(r) && tramos.every((s) => r.segment_ids.includes(s.id))
      const porEstacion = (r: Route) => invierte(r) && !tramos.some((s) => r.segment_ids.includes(s.id))
      for (const [via, otra] of [[directo, porEstacion], [porEstacion, directo]] as const) {
        if (visibles.some(otra) || visibles.filter(via).length < 2) continue
        const alternativa = preferidos.find(otra)
        if (alternativa) visibles[visibles.findLastIndex(via)] = alternativa
      }
    }
  }
  const huecos = RECORRIDOS_A_LA_VISTA - visibles.length
  const elegidos = new Set([...visibles, ...[...aplazados].slice(0, huecos)])
  const recorridos = found.filter((r) => elegidos.has(r)).map(presentar)
  let sinPaso = false
  if (recorridos[0]?.cortes.length) {
    let libre = recorridos.find((r) => r.cortes.length === 0)
    // Se busca el más corto con la red de hoy, mida lo que mida. Hace falta también cuando alguno de
    // los que se enseñan no está cortado: puede haber otro más corto que no estaba a la vista, como el
    // que entra en una estación cuando su baipás está cerrado.
    const conocidos = new Set(graph.edges.map((e) => e.id))
    const hoy = withClosures(scenario, [...interrupted.keys()].filter((id) => conocidos.has(id)))
    const [route] = findRoutes(graph, from, to, hoy, undefined, null)
    if (route && (!libre || route.length_km < libre.route.length_km)) {
      const key = route.segment_ids.join('|')
      libre = recorridos.find((r) => r.key === key && r.cortes.length === 0)
      if (!libre) {
        libre = presentar(route)
        // en su sitio, del más corto al más largo
        const sitio = recorridos.findIndex((r) => r.route.length_km > route.length_km)
        recorridos.splice(sitio === -1 ? recorridos.length : sitio, 0, libre)
      }
    } else if (!libre) sinPaso = true
    if (libre) libre.alternativa = true
  }
  nombrar(recorridos, graph, lines)
  const escenario = [
    ...scenario.closures.map((id) => {
      const s = segments.get(id)
      return `cierre de ${s ? `${s.from_name} – ${s.to_name}` : id}`
    }),
    ...scenario.speeds.map((v) => {
      const s = segments.get(v.segment_id)
      return `${s ? `${s.from_name} – ${s.to_name}` : v.segment_id} a ${v.speed_kmh} km/h`
    }),
  ]
  // Con una vía supuesta, lo que existe se calcula aparte, sin ella: así no desplaza de la lista a
  // ningún recorrido de hoy, y los que la usarían se enseñan junto a ellos, no en su lugar.
  if (scenario.links.length) {
    const hoy = compararRecorridos(graph, network, from, to, interrupted, scenarioToCode({ ...scenario, links: [] }), maxRatio)
    const supuestos = found.filter((r) => r.segment_ids.some(esViaSupuesta)).slice(0, SUPUESTOS_A_LA_VISTA).map(presentar)
    nombrar(supuestos, graph, lines)
    return { ...hoy, escenarioIlegible: ilegible, escenario, supuestos }
  }
  // Un desvío abierto puede haber entrado después de la selección inicial.
  // Al priorizar la vía sin dos cambios de ancho, también puede quedar fuera un camino más corto.
  const mostrados = new Set(recorridos.map((r) => r.key))
  const omitidos = found.filter((r) => !elegidos.has(r) && !mostrados.has(r.segment_ids.join('|')))
  const mayor = recorridos.at(-1)?.route.length_km ?? 0
  const ocultosMasLargos = omitidos.length > 0 && omitidos.every((r) => r.length_km > mayor)
  return { recorridos, ocultos: omitidos.length, ocultosMasLargos, sinPaso, escenarioIlegible: ilegible, escenario, supuestos: [] }
}

/**
 * Velocidad habitual de las líneas cargadas de cada tipo: la mediana de sus tramos, pesada por
 * kilómetros y redondeada a la decena. Es lo que el comparador propone para una vía supuesta.
 */
export function velocidadesHabituales(network: { lines: LineSummary[]; segments: SegmentOut[] }): { convencional: number; altaVelocidad: number } {
  const lines = new Map(network.lines.map((l) => [l.id, l]))
  const mediana = (tipo: ReturnType<typeof lineKind>, sinDato: number): number => {
    const tramos = network.segments
      .filter((s) => {
        const line = lines.get(s.line_id)
        return line && lineKind(line) === tipo && (s.typical_speed_kmh ?? s.max_speed_kmh)
      })
      .map((s) => [(s.typical_speed_kmh ?? s.max_speed_kmh)!, s.length_km] as const)
      .sort((a, b) => a[0] - b[0])
    const mitad = tramos.reduce((km, t) => km + t[1], 0) / 2
    let acumulado = 0
    for (const [kmh, km] of tramos) {
      acumulado += km
      if (acumulado >= mitad) return Math.round(kmh / 10) * 10
    }
    return sinDato
  }
  return { convencional: mediana('convencional', 160), altaVelocidad: mediana('alta velocidad', 300) }
}

/**
 * Lo que cambiaría con la vía supuesta respecto a hoy, en una o dos frases: el tiempo del recorrido
 * más rápido que la usa frente al más rápido de hoy, y los kilómetros del más corto frente al más
 * corto de hoy. Nulo si ningún recorrido la usa.
 */
export function diferenciaConSupuesto(hoy: Recorrido[], supuestos: Recorrido[]): string | null {
  const porTiempo = (lista: Recorrido[]) => lista.filter((r) => r.route.time_min !== null).sort((a, b) => a.route.time_min! - b.route.time_min!)[0]
  const porKm = (lista: Recorrido[]) => [...lista].sort((a, b) => a.route.length_km - b.route.length_km)[0]
  const corto = porKm(supuestos)
  if (!corto) return null
  const rapido = porTiempo(supuestos)
  const cortoHoy = porKm(hoy)
  const rapidoHoy = porTiempo(hoy)
  if (!cortoHoy) {
    const tiempo = rapido ? `, y el más rápido tardaría ${formatDuracion(rapido.route.time_min!)} sin paradas` : ''
    return `Hoy no hay ningún recorrido entre estas dos estaciones con las líneas cargadas. Con esta vía, el más corto mediría ${formatLength(corto.route.length_km)}${tiempo}.`
  }
  const frases: string[] = []
  if (rapido && rapidoHoy) {
    if ([...hoy, ...supuestos].some(({ route }) => route.time_min === null)) {
      frases.push('Solo se comparan los tiempos disponibles.')
    }
    const d = rapido.route.time_min! - rapidoHoy.route.time_min!
    const comparado = d === 0 ? 'lo mismo que' : `${formatDuracion(Math.abs(d))} ${d < 0 ? 'menos' : 'más'} que`
    const porDonde = rapidoHoy.titulo.replace(/^Por /, 'por ')
    frases.push(`El más rápido con esta vía tardaría ${formatDuracion(rapido.route.time_min!)} sin paradas: ${comparado} el más rápido de hoy (${formatDuracion(rapidoHoy.route.time_min!)}, ${porDonde}).`)
  }
  const k = corto.route.length_km - cortoHoy.route.length_km
  const comparado = Math.abs(k) < 0.0005 ? 'lo mismo que' : `${formatLength(Math.abs(k))} ${k < 0 ? 'menos' : 'más'} que`
  frases.push(`El más corto mediría ${formatLength(corto.route.length_km)}: ${comparado} el más corto de hoy.`)
  return frases.join(' ')
}

/** Un tren que para en las dos estaciones, en ese orden. */
export interface TrenDirecto {
  itinerary?: NodeCall['itinerary']
  service_id: string
  train_number: string
  product: string
  otraOferta?: Pick<NodeCall, 'product' | 'train_number'>
  departure: string
  arrival: string
  minutes: number
}

/**
 * Trenes que paran en el origen y después en el destino, por hora de salida. No cuentan los que en
 * el origen solo dejan viajeros ni los que en el destino solo los recogen: es el mismo criterio de
 * los destinos directos de la ficha de una estación (`destinations_from_node` en el backend).
 */
export function trenesDirectos(enOrigen: NodeCall[], enDestino: NodeCall[]): TrenDirecto[] {
  // En L'Aldea un tren puede parar antes y después de entrar en Tortosa.
  // Primera llegada posible y, para esa llegada, última salida válida.
  const destinos = new Map<string, string[]>()
  for (const c of enDestino) {
    const hora = c.arrival ?? c.departure
    if (!hora || c.alights === false) continue
    const llegadas = destinos.get(c.service_id) ?? []
    llegadas.push(hora)
    destinos.set(c.service_id, llegadas)
  }
  const trenes = new Map<string, TrenDirecto>()
  for (const c of enOrigen) {
    const departure = c.departure ?? c.arrival
    if (!departure || c.boards === false) continue
    for (const arrival of destinos.get(c.service_id) ?? []) {
      const minutes = minutosEntre(departure, arrival)
      if (minutes <= 0) continue
      // Se han cotejado las dos paradas del mismo billete. Solo entonces
      // se agrupa por tren para no conceder permisos de otra oferta.
      const id = c.train_service_id ?? c.service_id
      const mejor = trenes.get(id)
      // Solo se muestran juntos dos billetes que permiten subir y bajar en las mismas
      // estaciones y a las mismas horas. El orden de las llamadas no decide el rótulo.
      if (mejor && mejor.arrival === arrival && mejor.departure === departure && mejor.train_number !== c.train_number) {
        if (c.train_service_id) {
          mejor.otraOferta = { product: c.product, train_number: c.train_number }
        } else {
          const otraOferta = { product: mejor.product, train_number: mejor.train_number }
          trenes.set(id, { ...mejor, product: c.product, train_number: c.train_number, itinerary: c.itinerary, otraOferta })
        }
        continue
      }
      if (mejor && (minutoDeServicio(mejor.arrival) < minutoDeServicio(arrival) || (mejor.arrival === arrival && mejor.minutes <= minutes))) continue
      trenes.set(id, { itinerary: c.itinerary, service_id: id, train_number: c.train_number, product: c.product, departure, arrival, minutes })
    }
  }
  return [...trenes.values()].sort((a, b) => minutoDeServicio(a.departure) - minutoDeServicio(b.departure))
}

/** De los trenes directos, los que siguen un recorrido: pasan por todos sus tramos clave. */
export function trenesDelRecorrido(recorrido: Recorrido, trenes: TrenDirecto[], pasos: Map<string, Set<string>>): TrenDirecto[] {
  return trenes.filter((t) => recorrido.tramosClave.every((id) => pasos.get(id)?.has(t.service_id)))
}

/**
 * De los trenes directos, cuántos quedan fuera de los recorridos mostrados. Pueden seguir un
 * camino más largo que el límite elegido o circular por vías que faltan en la red.
 */
export function trenesFueraDeLosRecorridos(recorridos: Recorrido[], trenes: TrenDirecto[], pasos: Map<string, Set<string>>): number {
  return trenes.filter((t) => !recorridos.some((r) => trenesDelRecorrido(r, [t], pasos).length > 0)).length
}

/** Lo anterior, en una frase para poner tras «Hay N trenes directos…»; nada si todos siguen algún recorrido. */
export function fraseTrenesFuera(fuera: number, directos: number, recorridos: number): string | null {
  if (fuera <= 0 || directos <= 0) return null
  const estos = recorridos === 1 ? 'este recorrido' : 'ninguno de estos recorridos'
  if (fuera >= directos) {
    if (directos === 1) return `No va por ${estos}.`
    return recorridos === 1 ? `Ninguno va por este recorrido.` : `Ninguno va por estos recorridos.`
  }
  return `De ellos, ${fuera} no ${fuera === 1 ? 'va' : 'van'} por ${estos}.`
}
