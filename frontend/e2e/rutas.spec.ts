import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut, Route } from '../src/data/types.ts'
import { buildGraph, closureDetours, findRoutes, type ClosureDetours } from '../src/routing/graph.ts'
import { ScenarioError, closureScenario, scenarioFromCode, scenarioToCode } from '../src/routing/scenario.ts'

const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

// El grafo de rutas se calcula igual en el servidor (`backend/src/oniel/routing`) y en el cliente
// (`src/routing`). Los casos y lo que da el servidor están en `fixtures/rutas-paridad.json`, que
// genera y comprueba `backend/tests/test_routing.py`; aquí el cliente tiene que dar lo mismo sobre
// la instantánea estática: le basta el índice, que lleva todas las líneas, nodos y tramos.
interface Paridad {
  routes: { from: string; to: string; scenario: string; max_changes: number | null; max_ratio: number | null; expected: Route[] }[]
  detours: { segment_id: string; scenario: string; expected: ClosureDetours }[]
}
const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(ruta, import.meta.url), 'utf-8')) as T
const paridad = leer<Paridad>('./fixtures/rutas-paridad.json')
const red = composeNetwork(leer<NetworkIndexOut>('../public/data/index.json'), {})

const MADRID = 'madrid-puerta-de-atocha'
const URDA_CIUDAD_REAL = 'lav-madrid-sevilla:urda:ciudad-real'

test.describe('Grafo de rutas en el cliente', () => {
  test('Mérida – Sevilla por Los Rosales o con inversión en Huelva en ambos sentidos', () => {
    const grafo = buildGraph(red)
    const sierra = 'zafra-huelva:bif-zafra:fregenal-de-la-sierra'
    const rosales = 'cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion'
    const lora = 'cordoba-sevilla-convencional:lora-del-rio:rosales-400'
    for (const [desde, hasta] of [['merida', 'sevilla-santa-justa'], ['sevilla-santa-justa', 'merida']] as const) {
      const ambas = findRoutes(grafo, desde, hasta)
      expect(ambas.map((r) => r.length_km)).toEqual([239, 367.7])
      expect(ambas[0]!.node_ids).toContain('los-rosales')
      expect(ambas[0]!.reverse_node_ids).toEqual([])
      expect(ambas[1]!.reverse_node_ids).toEqual(['huelva'])
      expect(findRoutes(grafo, desde, hasta, closureScenario(sierra)).map((r) => r.length_km)).toEqual([239])
      expect(findRoutes(grafo, desde, hasta, closureScenario(rosales)).map((r) => r.length_km)).toEqual([367.7])
      // Al cortar las dos salidas y la vía de Lora reaparecen los rodeos con un largo inicio común.
      const rutas = findRoutes(grafo, desde, hasta, scenarioFromCode(`c~${sierra};c~${rosales};c~${lora}`))
      expect(rutas.map((ruta) => ruta.length_km)).toEqual([986.4, 986.4, 1238.5, 1238.5, 1239.2, 1239.3, 1267.1, 1267.1, 1267.8, 1267.9, 1288.7, 1288.7])
      // Cada par usa las dos entradas de Santa Justa. En cuatro de los seis pares,
      // las dos longitudes coinciden al redondear a la décima.
      // Cuatro recorridos cruzan el túnel de Santa Marina entre Casas de Millán y Cañaveral.
      expect(rutas.filter((r) => r.segment_ids.includes('monfrague-caceres:casas-de-millan:canaveral'))).toHaveLength(4)
      // También se distinguen los dos pares que pasan por Olmedo y Medina del Campo.
      expect(rutas.map((r) => r.node_ids.includes('pb-illora'))).toEqual([true, true, true, true, true, true, false, false, false, false, true, true])
      for (let i = 0; i < rutas.length; i += 2) {
        expect(rutas.slice(i, i + 2).filter((r) => r.node_ids.includes('cambiador-majarabique'))).toHaveLength(1)
      }
    }
  })

  test('da los mismos recorridos que el servidor en los casos compartidos', () => {
    const grafo = buildGraph(red)
    for (const caso of paridad.routes) {
      expect(findRoutes(grafo, caso.from, caso.to, scenarioFromCode(caso.scenario), caso.max_changes, caso.max_ratio), `${caso.from} → ${caso.to}`).toEqual(caso.expected)
    }
    for (const caso of paridad.detours) {
      expect(closureDetours(grafo, caso.segment_id, scenarioFromCode(caso.scenario)), caso.segment_id).toEqual(caso.expected)
    }
  })

  test('una vía mixta conserva el ancho de llegada hasta la bifurcación de salida', () => {
    const tramos = [
      ['ax', 'alta', 'a', 'x'], ['bx', 'regional', 'b', 'x'], ['mixta', 'alta', 'x', 'y'],
      ['yc', 'alta', 'y', 'c'], ['yd', 'regional', 'y', 'd'],
    ] as const
    const grupos = { alta: 'estandar', regional: 'iberico', mixta: 'estandar iberico' }
    for (const orden of [tramos, [...tramos].reverse()]) {
      const grafo = buildGraph({
        lines: ['alta', 'regional'].map((id) => ({
          ...red.lines[0]!, id, name: id, bypass_of: null, link_of: null, link_towards: null, link_reversal_at: null,
        })),
        nodes: ['alta', 'regional'].flatMap((line_id) => (line_id === 'alta' ? ['a', 'x', 'y', 'c'] : ['b', 'x', 'y', 'd']).map((id, km) => ({
          ...red.nodes[0]!, id, name: id, line_id, km,
          kind: id === 'x' || id === 'y' ? 'bifurcacion' as const : 'estacion' as const,
          track_groups: id === 'x' || id === 'y' ? grupos : {},
        }))),
        segments: orden.map(([id, line_id, a, b]) => ({
          ...red.segments[0]!, id, line_id, from_node_id: a, to_node_id: b, length_km: 1,
        })),
      })
      for (const [a, b, posible] of [['a', 'c', true], ['b', 'd', true], ['x', 'd', true], ['b', 'y', true], ['a', 'd', false], ['b', 'c', false]] as const) {
        for (const [desde, hasta] of [[a, b], [b, a]] as const) {
          const rutas = findRoutes(grafo, desde, hasta)
          expect(rutas).toHaveLength(posible ? 1 : 0)
          if (posible) expect(rutas[0]!.segment_ids).toContain('mixta')
          expect(findRoutes(grafo, desde, hasta, closureScenario('mixta'))).toEqual([])
        }
      }
    }
  })

  test('un rodeo por un baipás cuenta una sola vez y conserva el orden de los empates', () => {
    const tramos = [0, 1, 2].flatMap((i) => [0, 1, 2, 3, 4].map((j) => ({
      id: `r${i}${j}`, a: `n${i}`, b: `n${i + 1}`, km: j || 5, rodea: j === 1 ? `r${i}0` : null,
    })))
    tramos.push({ id: 'corte', a: 'n0', b: 'n3', km: 3, rodea: null })
    for (const orden of [tramos, [...tramos].reverse()]) {
      const g = buildGraph({
        lines: orden.map(({ id, rodea }) => ({
          ...red.lines[0]!, id, name: id, bypass_of: rodea, link_of: null, link_towards: null, link_reversal_at: null,
        })),
        nodes: orden.flatMap(({ id: line_id, a, b, km: largo }) => [a, b].map((id) => ({
          ...red.nodes[0]!, id, name: id, line_id, km: id === a ? 0 : largo, kind: 'estacion' as const,
        }))),
        segments: orden.map(({ id, a, b, km }) => ({
          ...red.segments[0]!, id, line_id: id, from_node_id: a, to_node_id: b, length_km: km,
        })),
      })
      for (const cierre of ['', 'r11', 'r02']) {
        const escenario = cierre ? closureScenario(cierre) : undefined
        // Enumeración independiente de las cuatro opciones de cada trecho.
        // La vía de cinco kilómetros solo queda si se corta su baipás.
        const vias = (i: number) => tramos.filter((v) => v.a === `n${i}` && v.id !== 'corte'
          && v.id !== cierre && (v.km !== 5 || cierre === `r${i}1`))
        const todos = vias(0).flatMap((a) => vias(1).flatMap((b) => vias(2).map((c) => ({
          km: a.km + b.km + c.km, ids: [a.id, b.id, c.id],
        })))).sort((x, y) => x.km - y.km || x.ids.join().localeCompare(y.ids.join()))
        const lista = closureDetours(g, 'corte', escenario, null)
        expect(lista.detours.map(({ route }) => ({ km: route.length_km, ids: route.segment_ids }))).toEqual(todos.slice(0, 12))
        expect(lista.omitted).toBe(todos.length - 12)
        const minimo = closureDetours(g, 'corte', escenario, 1)
        expect(minimo.detours.map(({ route }) => route.segment_ids)).toEqual([todos[0]!.ids])
        expect(minimo.omitted).toBe(todos.length - 1)
      }
    }
  })

  test('dos enlaces comparten un brazo y solo uno permite invertir la marcha en la estación', () => {
    for (const orden of [['BC', 'BD'], ['BD', 'BC']]) {
      const ids = ['AB', 'AC', 'AD', ...orden]
      const lines = ids.map((id) => ({
        ...red.lines[0]!, id, name: id, bypass_of: null, link_towards: null,
        link_of: orden.includes(id) ? 'A' + id[1]! : null, link_reversal_at: id === 'BC' ? 'A' : null,
      }))
      const nodes = ids.flatMap((line_id) => [line_id[0]!, line_id[1]!].map((id, km) => ({
        ...red.nodes[0]!, id, name: id, line_id, km, kind: 'estacion' as const,
      })))
      const segments = ids.map((id) => ({
        ...red.segments[0]!, id, line_id: id, from_node_id: id[0]!, to_node_id: id[1]!, length_km: 1,
      }))
      const g = buildGraph({ lines, nodes, segments })
      for (const [a, b] of [['B', 'C'], ['C', 'B']] as const) {
        const rutas = findRoutes(g, a, b)
        expect(rutas.map((r) => r.node_ids)).toEqual([[a, b], [a, 'A', b]])
        expect(rutas.map((r) => r.reverse_node_ids)).toEqual([[], ['A']])
        expect(findRoutes(g, a, b, closureScenario('BC'))).toEqual([rutas[1]])
      }
      for (const [a, b] of [['B', 'D'], ['D', 'B']] as const) {
        expect(findRoutes(g, a, b).map((r) => r.segment_ids)).toEqual([['BD']])
        expect(findRoutes(g, a, b, closureScenario('BD'))).toEqual([])
      }
    }
  })

  test('la rama que se separa en la estación intermedia se cuenta aparte del baipás', () => {
    // Tres opciones distintas por tramo. Solo coinciden la principal completa y el baipás.
    const lineas = new Map([['base', ['n0', 'n3']]])
    for (let i = 0; i < 3; i++) {
      const a = 'n' + i, b = 'n' + (i + 1), p = 'p' + i
      lineas.set('principal' + i, [a, p, b])
      lineas.set('baipas' + i, [a, b])
      lineas.set('ramal' + i, [p, b])
      lineas.set('otra' + i, [a, b])
    }
    const lines = [...lineas.keys()].map((id) => ({
      ...red.lines[0]!, id, name: id, link_of: null, link_towards: null, link_reversal_at: null,
      bypass_of: id.startsWith('baipas') ? 'principal' + id.at(-1)! : null,
    }))
    const nodes = [...lineas].flatMap(([line_id, ns]) => ns.map((id, km) => ({
      ...red.nodes[0]!, id, name: id, line_id, km, kind: 'estacion' as const,
    })))
    const segmentos = [...lineas].flatMap(([line_id, ns]) => ns.slice(1).map((to_node_id, j) => ({
      ...red.segments[0]!, id: line_id + ':' + j, line_id, from_node_id: ns[j]!, to_node_id,
      length_km: line_id.startsWith('otra') ? 3 : 1,
    })))
    for (const segments of [segmentos, [...segmentos].reverse()]) {
      const g = buildGraph({ lines, nodes, segments })
      for (const [cierre, total, minimo] of [['', 27, 3], ['baipas1:0', 27, 4], ['ramal1:0', 18, 3], ['principal1:0', 18, 3]] as const) {
        const escenario = cierre ? closureScenario(cierre) : undefined
        const lista = closureDetours(g, 'base:0', escenario, null)
        expect(lista.detours).toHaveLength(12)
        expect(lista.omitted).toBe(total - 12)
        expect(lista.detours[0]!.route.length_km).toBe(minimo)
        if (!cierre) {
          expect(lista.detours[0]!.route.segment_ids).toEqual(['baipas0:0', 'baipas1:0', 'baipas2:0'])
          expect(lista.detours.some((d) => d.route.segment_ids.includes('ramal1:0'))).toBe(true)
        }
        const cortos = closureDetours(g, 'base:0', escenario, 1)
        expect(cortos.omitted + cortos.detours.length).toBe(total)
        expect(cortos.detours[0]).toEqual(lista.detours[0])
        expect(cortos.detours.every(({ route }) => route.length_km === minimo)).toBe(true)
      }
    }
  })

  test('el límite de cambios puede descartar el atajo y exigir varios aumentos del radio de búsqueda', () => {
    // Mismo grafo que test_busqueda_por_distancia.py. Los empates llegan en orden inverso.
    const tramos: [string, string, string, number][] = [['inicio', 'a', 'x', 0.5], ['fin', 'x', 'b', 0.5]]
    for (const [via, km] of [['larga', 64], ['zeta', 63], ['alfa', 63], ['media', 17]] as const) {
      tramos.push([via, 'a', via, km / 2], [via, via, 'b', km / 2])
    }
    const ids = [...new Set(tramos.map(([id]) => id))]
    const lines = ids.map((id) => ({ ...red.lines[0]!, id, name: id, bypass_of: null, link_of: null, link_towards: null, link_reversal_at: null }))
    const nodes = ids.flatMap((line_id) => {
      const partes = tramos.filter(([id]) => id === line_id)
      return [partes[0]![1], ...partes.map((t) => t[2])].map((id, i) => ({
        ...red.nodes[0]!, id, name: id, line_id, km: i * partes[0]![3], kind: 'estacion' as const,
      }))
    })
    const segments = tramos.map(([line_id, from_node_id, to_node_id, length_km]) => ({
      ...red.segments[0]!, id: line_id + ':' + from_node_id, line_id, from_node_id, to_node_id, length_km, status: 'disponible' as const,
    }))
    const g = buildGraph({ lines, nodes, segments })
    for (const [a, b] of [['a', 'b'], ['b', 'a']] as const) {
      const vias = (cambios: number | null, razon: number | null) =>
        findRoutes(g, a, b, undefined, cambios, razon).map((r) => r.node_ids[1])
      expect(vias(null, 2)).toEqual(['x'])
      expect(vias(0, 2)).toEqual(['media'])
      expect(vias(0, 63 / 17)).toEqual(['media', 'alfa', 'zeta'])
      expect(vias(null, 100)).toEqual(['x', 'media', 'alfa', 'zeta', 'larga'])
      expect(vias(0, null)).toEqual(['media', 'alfa', 'zeta', 'larga'])
    }
  })

  test('el límite incluye empates y respeta el orden aunque los enlaces entren al revés', () => {
    const longitudes = [1, 1.2, 2, 2, 2.01, ...Array<number>(11).fill(3)]
    const vias = longitudes.map((_, i) => 'v' + String(i).padStart(2, '0'))
    const nodes = ['a', 'b', 'c', ...vias].map((id) => ({ ...red.nodes[0]!, id, name: id, kind: 'estacion' as const }))
    const grafo = buildGraph({ lines: [], segments: [], nodes })
    const enlaces = vias.flatMap((v, i) => ['a', 'b'].map((end) => ({
      from_node_id: v, to_node_id: end, length_km: longitudes[i]!, speed_kmh: 100,
    })))
    for (const length_km of [-1, Infinity, NaN]) {
      const link = { from_node_id: 'a', to_node_id: 'b', length_km, speed_kmh: 100 }
      expect(() => findRoutes(grafo, 'a', 'b', { ...scenarioFromCode(''), links: [link] })).toThrow(ScenarioError)
    }
    for (const links of [enlaces, enlaces.toReversed()]) {
      const plan = { ...scenarioFromCode(''), links }
      expect(findRoutes(grafo, 'a', 'c', plan)).toEqual([])
      for (const [a, b] of [['a', 'b'], ['b', 'a']] as const) {
        expect(findRoutes(grafo, a, b, plan).map((r) => r.node_ids[1])).toEqual(vias.slice(0, 4))
        expect(findRoutes(grafo, a, b, plan, null, null).map((r) => r.node_ids[1])).toEqual(vias.slice(0, 12))
        expect(findRoutes(grafo, a, b, plan, 0)).toEqual([])
        const sinPrimero = { ...plan, links: links.filter((l) => l.from_node_id !== 'v00') }
        expect(findRoutes(grafo, a, b, sinPrimero).map((r) => r.node_ids[1])).toEqual(vias.slice(1, 5))
      }
    }
  })

  test('Madrid – Córdoba tiene dos recorridos y Madrid – Ciudad Real, dos, uno por Manzanares', () => {
    const grafo = buildGraph(red)
    // En Ciudad Real y Puertollano la vía ibérica y la de alta velocidad quedan separadas.
    expect(findRoutes(grafo, MADRID, 'cordoba').map((r) => r.length_km)).toEqual([343.7, 440.7])
    expect(findRoutes(grafo, MADRID, 'puertollano').map((r) => r.length_km)).toEqual([209.9, 299.9])
    const aCiudadReal = findRoutes(grafo, MADRID, 'ciudad-real')
    // tampoco sin límite de distancia se enlazan andenes de distinto ancho en Córdoba
    expect(aCiudadReal.map((r) => r.length_km)).toEqual([170.9, 260.5])
    expect(aCiudadReal[1]?.line_ids).toEqual(['convencional-madrid-alcazar-cordoba', 'manzanares-ciudad-real'])
    expect(findRoutes(grafo, MADRID, 'ciudad-real', undefined, 1, null).map((r) => r.length_km)).toEqual([170.9, 260.5])
    // con Urda – Ciudad Real cerrado desaparece el recorrido directo
    expect(findRoutes(grafo, MADRID, 'ciudad-real', closureScenario(URDA_CIUDAD_REAL)).map((r) => r.length_km)).toEqual([260.5])
  })

  test('el escenario va y vuelve de la cadena corta de la URL', () => {
    const cadena = `c~${URDA_CIUDAD_REAL};e~alcazar-de-san-juan~ciudad-real~110.5~200;v~manzanares-ciudad-real:almagro:ciudad-real~95`
    const escenario = scenarioFromCode(cadena)
    expect(escenario.closures).toEqual([URDA_CIUDAD_REAL])
    expect(escenario.links).toEqual([{ from_node_id: 'alcazar-de-san-juan', to_node_id: 'ciudad-real', length_km: 110.5, speed_kmh: 200 }])
    expect(scenarioToCode(escenario)).toBe(cadena)
    expect(scenarioFromCode('')).toEqual({ closures: [], links: [], speeds: [] })
    expect(() => scenarioFromCode('x~nada')).toThrow(ScenarioError)
    expect(() => findRoutes(buildGraph(red), MADRID, 'cordoba', closureScenario('no:existe'))).toThrow(ScenarioError)
  })

  test('La API y la instantánea dan los mismos tramos, orden e inversiones en Extremadura y Granada @api', async ({ request }) => {
    test.skip(estatico, 'Necesita la API.')
    const grafo = buildGraph(red)
    for (const caso of paridad.routes.filter((r) => [r.from, r.to].some((nodo) => nodo === 'navalmoral-de-la-mata' || nodo === 'granada'))) {
      const ratio = caso.max_ratio!
      const respuesta = await request.get('/api/routes', { params: { from: caso.from, to: caso.to, scenario: caso.scenario, max_ratio: ratio, ...(caso.max_changes === null ? {} : { max_changes: caso.max_changes }) } })
      expect(respuesta.ok()).toBeTruthy()
      const cuerpo = await respuesta.json() as { routes: (Route & { interruptions?: unknown })[]; scenario_code: string }
      expect(cuerpo.scenario_code).toBe(caso.scenario)
      const cliente = findRoutes(grafo, caso.from, caso.to, scenarioFromCode(caso.scenario), caso.max_changes, ratio)
      expect(cuerpo.routes.map(({ interruptions: _avisos, ...ruta }) => ruta)).toEqual(cliente)
    }
  })

  test('la API da lo mismo que el cliente', { tag: '@api' }, async ({ request }) => {
    test.skip(estatico, 'compara con la API')
    const caso = paridad.routes[3]!
    const respuesta = await request.get('/api/routes', { params: { from: caso.from, to: caso.to, scenario: caso.scenario, ...(caso.max_changes === null ? {} : { max_changes: caso.max_changes }), max_ratio: 100 } })
    expect(respuesta.ok()).toBe(true)
    const cuerpo = (await respuesta.json()) as { routes: (Route & { interruptions?: unknown })[]; scenario_code: string }
    expect(cuerpo.scenario_code).toBe(caso.scenario)
    const delServidor = cuerpo.routes.map((ruta) => {
      const copia = { ...ruta }
      delete copia.interruptions
      return copia
    })
    const redApi = composeNetwork((await (await request.get('/api/lines')).json()) as NetworkIndexOut, {})
    expect(findRoutes(buildGraph(redApi), caso.from, caso.to, scenarioFromCode(caso.scenario), caso.max_changes, 100)).toEqual(delServidor)
  })
})

test.describe('Escenario en la URL', () => {
  test('un escenario que cierra un tramo abre su simulación y la URL lo conserva', async ({ page }) => {
    await page.goto(`/escenario/c~${URDA_CIUDAD_REAL}`)
    const panel = page.getByTestId('panel-simulacion')
    await expect(panel).toBeVisible()
    await expect(panel.getByRole('heading', { name: 'Urda – Ciudad Real' })).toBeVisible()
    await expect(page).toHaveURL(new RegExp(`/escenario/c~${URDA_CIUDAD_REAL}$`))
    // al volver al tramo, la URL deja de ser la del escenario
    await panel.getByRole('button', { name: /Volver al tramo/ }).click()
    await expect(page).toHaveURL(new RegExp(`/tramo/${URDA_CIUDAD_REAL}$`))
  })

  test('un escenario ilegible no rompe el visor', async ({ page }) => {
    await page.goto('/escenario/esto-no-es-un-escenario')
    await expect(page.getByTestId('panel-simulacion')).toHaveCount(0)
    await expect(page.locator('#panel')).toContainText(/Madrid/)
  })
})
