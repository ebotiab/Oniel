import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'
import type { FeatureCollection } from 'geojson'
import type { GeoJSONSource, Map as MapLibreMap } from 'maplibre-gl'

import { referenciaBreve } from './instantanea.ts'
import { irA } from './navegar.ts'

import { activeInterruptions, bySegment } from '../src/app/interruptions.ts'
import { compararRecorridos, formatDuracion, fraseTrenesFuera, minutosEntre, trenesDelRecorrido, trenesDirectos, trenesFueraDeLosRecorridos } from '../src/app/recorridos.ts'
import { lineKind, parseRoute, routePath } from '../src/app/state.ts'
import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut, NodeCall } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(ruta, import.meta.url), 'utf-8')) as T
const red = composeNetwork(leer<NetworkIndexOut>('../public/data/index.json'), {})
const grafo = buildGraph(red)

const MADRID = 'madrid-puerta-de-atocha'
const URDA_CIUDAD_REAL = 'lav-madrid-sevilla:urda:ciudad-real'
const sinCortes = new Map<string, never[]>()

test.describe('Comparador de recorridos: qué se enseña', () => {
  test('el corte por Cieza deja sitio a la alta velocidad por Elche en ambos sentidos', () => {
    const antes = bySegment(activeInterruptions(red, '2022-08-31'))
    const hoy = bySegment(activeInterruptions(red, '2026-12-21'))
    const murcia = 'murcia-del-carmen'
    for (const [madrid, viaCieza, viaCuenca, viaAlcazar, altaVelocidad] of [
      [MADRID, 443.7, 479.9, 485.8, 522],
      ['madrid-chamartin', 451.6, 487.7, 493.8, 529.8],
    ] as const) {
      for (const [a, b] of [[madrid, murcia], [murcia, madrid]] as const) {
        const previo = compararRecorridos(grafo, red, a, b, antes).recorridos
        expect(previo.map(r => r.route.length_km)).toEqual([viaCieza, viaCuenca, viaAlcazar])
        const actual = compararRecorridos(grafo, red, a, b, hoy).recorridos
        expect(actual.map(r => r.route.length_km)).toEqual([viaCieza, viaAlcazar, altaVelocidad])
        expect(actual.map(r => r.cortes.length)).toEqual([1, 0, 0])
        expect(actual.map(r => r.alternativa)).toEqual([false, true, false])
        expect(actual[0].route.line_ids).toContain('chinchilla-murcia')
        expect(actual[2].route.line_ids).toContain('lav-monforte-murcia')
      }
    }
  })

  test('el tipo de las líneas del comparador se mantiene al cambiar de ancho', () => {
    for (const line of red.lines) {
      for (const gauge of [1000, 1435, 1668, null]) {
        expect(lineKind({ ...line, gauge_mm: gauge }), line.id).toBe(lineKind(line))
      }
    }
    for (const id of ['baipas-zaragoza', 'baipas-lleida', 'enlace-monforte-del-cid', 'enlace-soto-de-cerrato', 'enlace-gobantes-bobadilla']) {
      expect(lineKind(red.lines.find((l) => l.id === id)!)).toBe('alta velocidad')
    }
    expect(lineKind(red.lines.find((l) => l.id === 'enlace-atocha-chamartin')!)).toBe('convencional')
  })

  test('los tiempos se dicen como en un horario', () => {
    expect(formatDuracion(40)).toBe('40 min')
    expect(formatDuracion(81)).toBe('1 h 21 min')
    expect(formatDuracion(120)).toBe('2 h')
    expect(minutosEntre('06:00', '08:35')).toBe(155)
  })

  test('la ruta del comparador va y vuelve de la URL', () => {
    expect(parseRoute('/recorridos').recorridos).toEqual({ from: null, to: null })
    expect(parseRoute('/recorridos/manzanares').recorridos).toEqual({ from: 'manzanares', to: null })
    expect(parseRoute('/recorridos/-/cordoba').recorridos).toEqual({ from: null, to: 'cordoba' })
    const conSupuesto = `/recorridos/${MADRID}/ciudad-real/c~${URDA_CIUDAD_REAL}`
    expect(parseRoute(conSupuesto).recorridos).toEqual({ from: MADRID, to: 'ciudad-real', escenario: `c~${URDA_CIUDAD_REAL}` })
    for (const ruta of ['/recorridos', '/recorridos/manzanares', '/recorridos/-/cordoba', `/recorridos/${MADRID}/cordoba`, conSupuesto]) {
      expect(routePath(parseRoute(ruta))).toBe(ruta)
    }
  })

  test('de Madrid a Córdoba solo enlazan las vías de cada ancho', () => {
    const c = compararRecorridos(grafo, red, MADRID, 'cordoba', sinCortes)
    expect(c.recorridos.map((r) => r.route.length_km)).toEqual([343.7, 440.7])
    expect(c.recorridos.map((r) => r.titulo)).toEqual(['Por la alta velocidad', 'Por la línea convencional'])
    expect(c.recorridos.map((r) => r.lineas)).toEqual([null, null])
    expect(c.ocultos).toBe(0)
    expect(c.ocultosMasLargos).toBe(false)
    expect(c.recorridos.every((r) => r.cortes.length === 0 && !r.alternativa)).toBe(true)
    // primer y último tramo de cada línea que recorre
    expect(c.recorridos[0]!.tramosClave).toEqual([`lav-madrid-sevilla:${MADRID}:bif-los-gavilanes`, 'lav-madrid-sevilla:adamuz:cordoba'])
    expect(c.recorridos[1]!.tramosClave).toHaveLength(2)
  })

  test('Madrid – Mérida enseña tres recorridos y deja los dos rodeos para después', () => {
    const c = compararRecorridos(grafo, red, MADRID, 'merida', sinCortes)
    expect(c.recorridos.map((r) => r.route.length_km)).toEqual([399.1, 399.8, 539.2])
    expect(c.recorridos[2]!.titulo).toBe('Por Manzanares y Ciudad Real')
    expect(c.recorridos[2]!.lineas).toBe('Recorre tres líneas')
    expect(c.recorridos[2]!.tramosClave).toHaveLength(6)
    expect(c.ocultos).toBe(2)
    // El rodeo por Montijo tiene menos kilómetros que el de Manzanares.
    expect(c.ocultosMasLargos).toBe(false)
  })

  test('Sevilla – Manzanares por Córdoba o por Mérida, también con inversión en Huelva', () => {
    const c = compararRecorridos(grafo, red, 'sevilla-santa-justa', 'manzanares', sinCortes)
    expect(c.recorridos.map((r) => r.route.length_km)).toEqual([373.8, 582.1, 710.8])
    expect(c.ocultos).toBe(0)
    expect(c.ocultosMasLargos).toBe(false)
    expect(c.recorridos.map((r) => r.titulo)).toEqual(['Por Córdoba', 'Por Mérida y Ciudad Real', 'Por Huelva, Mérida y Ciudad Real'])
    const vuelta = compararRecorridos(grafo, red, 'manzanares', 'sevilla-santa-justa', sinCortes)
    expect(vuelta.recorridos.map((r) => r.route.length_km)).toEqual([373.8, 582.1, 710.8])
    expect(vuelta.recorridos.map((r) => r.titulo)).toEqual(['Por Córdoba', 'Por Ciudad Real y Mérida', 'Por Ciudad Real, Mérida y Huelva'])
  })

  test('un cierre en la alta velocidad señala el recorrido por Manzanares como alternativa', () => {
    const c = compararRecorridos(grafo, red, MADRID, 'ciudad-real', sinCortes, `c~${URDA_CIUDAD_REAL}`)
    expect(c.recorridos.map((r) => r.route.length_km)).toEqual([170.9, 260.5])
    expect(c.recorridos[0]!.cortes).toEqual([{ id: URDA_CIUDAD_REAL, from_name: 'Urda', to_name: 'Ciudad Real', interruption: null }])
    expect(c.recorridos.map((r) => r.alternativa)).toEqual([false, true])
    expect(c.escenario).toEqual(['cierre de Urda – Ciudad Real'])
    expect(c.sinPaso).toBe(false)
  })

  test('con los cortes del 11 de noviembre se llega a Córdoba por Extremadura y Sevilla', () => {
    const cortes = bySegment(activeInterruptions(red, '2026-11-11'))
    const aCordoba = compararRecorridos(grafo, red, MADRID, 'cordoba', cortes)
    expect(aCordoba.recorridos.map((r) => r.cortes.length > 0)).toEqual([true, true, false])
    expect(aCordoba.sinPaso).toBe(false)
    expect(aCordoba.recorridos[2]!.route.node_ids).toContain('los-rosales')
    const sinSierra = compararRecorridos(grafo, red, MADRID, 'cordoba', cortes, 'c~zafra-huelva:bif-zafra:fregenal-de-la-sierra')
    expect(sinSierra.recorridos[2]!.route.length_km).toBe(764.7)
    const sinAmbas = compararRecorridos(grafo, red, MADRID, 'cordoba', cortes, 'c~zafra-huelva:bif-zafra:fregenal-de-la-sierra;c~cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion')
    expect(sinAmbas.recorridos.map((r) => r.cortes.length > 0)).toEqual([true, true])
    expect(sinAmbas.sinPaso).toBe(true)
    const aCiudadReal = compararRecorridos(grafo, red, MADRID, 'ciudad-real', cortes)
    expect(aCiudadReal.recorridos.map((r) => r.alternativa)).toEqual([false, true])
    // si el único recorrido a la vista está cortado, se añade el más corto que no lo está, mida lo que mida
    const corto = compararRecorridos(grafo, red, 'manzanares', 'ciudad-real', sinCortes, 'c~manzanares-ciudad-real:daimiel:almagro')
    expect(corto.recorridos.map((r) => [r.route.length_km, r.alternativa])).toEqual([
      [64.4, false],
      [602.9, true],
    ])
  })

  test('un supuesto que no encaja con la red se ignora y se dice', () => {
    const c = compararRecorridos(grafo, red, MADRID, 'cordoba', sinCortes, 'c~no:existe')
    expect(c.escenarioIlegible).toBe(true)
    expect(c.recorridos).toHaveLength(2)
    expect(compararRecorridos(grafo, red, MADRID, 'cordoba', sinCortes, 'esto no es').escenarioIlegible).toBe(true)
  })

  test('los trenes directos de la instantánea se reparten entre los recorridos', () => {
    const paradas = (nodo: string) => leer<{ calls: NodeCall[] }>(`../public/data/nodes/${nodo}.json`).calls
    const directos = trenesDirectos(paradas(MADRID), paradas('cordoba'))
    expect(directos.length).toBeGreaterThan(0)
    expect(directos.every((t) => t.minutes > 0)).toBe(true)
    // en sentido contrario son otros trenes
    const vuelta = trenesDirectos(paradas('cordoba'), paradas(MADRID))
    expect(vuelta.some((t) => directos.some((d) => d.service_id === t.service_id))).toBe(false)
    const c = compararRecorridos(grafo, red, MADRID, 'cordoba', sinCortes)
    const pasos = new Map(
      [...new Set(c.recorridos.flatMap((r) => r.tramosClave))].map((id) => [
        id,
        new Set(leer<{ passes: { service: { id: string } }[] }>(`../public/data/segments/${id.replaceAll(':', '--')}.json`).passes.map((p) => p.service.id)),
      ]),
    )
    const porRecorrido = c.recorridos.map((r) => trenesDelRecorrido(r, directos, pasos))
    // ninguno cuenta dos veces, y por la convencional entera no hay directos
    expect(porRecorrido).toHaveLength(2)
    expect(porRecorrido[0]).toHaveLength(directos.length)
    expect(porRecorrido[1]).toHaveLength(0)
    // todos siguen alguno de los recorridos: no hay nada que explicar
    expect(trenesFueraDeLosRecorridos(c.recorridos, directos, pasos)).toBe(0)
  })

  test('los recorridos no tienen tope de líneas: de Madrid-Puerta de Atocha a Bilbao hay recorrido', () => {
    // Encadenaba siete líneas, y hasta noviembre de 2026 el comparador paraba en seis y decía que no había
    // ninguno. La convencional continua entre Valladolid y Burgos deja el camino más corto en cinco.
    const c = compararRecorridos(grafo, red, MADRID, 'bilbao-abando', sinCortes)
    expect(c.recorridos.length).toBeGreaterThan(0)
    expect(c.recorridos[0]!.route.line_ids).toEqual(['enlace-pasillo-verde', 'madrid-avila-valladolid', 'valladolid-burgos', 'burgos-miranda-vitoria', 'miranda-bilbao'])
    expect(findRoutes(grafo, MADRID, 'bilbao-abando').some(r => r.line_ids.length > 6)).toBe(true)
    expect(c.recorridos[0]!.route.line_ids.at(-1)).toBe('miranda-bilbao')
  })

  test('se cuentan los trenes que quedan fuera de los recorridos mostrados', () => {
    const paradas = (nodo: string) => leer<{ calls: NodeCall[] }>(`../public/data/nodes/${nodo}.json`).calls
    // De Mérida a Sevilla los directos van por Los Rosales y no por Huelva.
    const directos = trenesDirectos(paradas('merida'), paradas('sevilla-santa-justa'))
    expect(directos.length).toBeGreaterThan(0)
    const c = compararRecorridos(grafo, red, 'merida', 'sevilla-santa-justa', sinCortes)
    const pasos = new Map(
      [...new Set(c.recorridos.flatMap((r) => r.tramosClave))].map((id) => [
        id,
        new Set(leer<{ passes: { service: { id: string } }[] }>(`../public/data/segments/${id.replaceAll(':', '--')}.json`).passes.map((p) => p.service.id)),
      ]),
    )
    expect(trenesFueraDeLosRecorridos(c.recorridos, directos, pasos)).toBe(0)
    expect(trenesDelRecorrido(c.recorridos[0]!, directos, pasos)).toEqual(directos)
    expect(trenesFueraDeLosRecorridos(c.recorridos.slice(1), directos, pasos)).toBe(directos.length)
    expect(fraseTrenesFuera(3, 3, 3)).toBe('Ninguno va por estos recorridos.')
    expect(fraseTrenesFuera(3, 3, 1)).toBe('Ninguno va por este recorrido.')
    expect(fraseTrenesFuera(1, 1, 2)).toBe('No va por ninguno de estos recorridos.')
    expect(fraseTrenesFuera(4, 9, 2)).toBe('De ellos, 4 no van por ninguno de estos recorridos.')
    expect(fraseTrenesFuera(1, 9, 1)).toBe('De ellos, 1 no va por este recorrido.')
    expect(fraseTrenesFuera(0, 9, 2)).toBeNull()
  })
})

test.describe('Comparador de recorridos: la vista', () => {
  test('desde la cabecera se abre el comparador, se eligen dos estaciones y se comparan Madrid y Córdoba', async ({ page }) => {
    await page.goto('/')
    await irA(page, 'recorridos')
    await expect(page).toHaveURL(/\/recorridos$/)
    const panel = page.getByTestId('comparador')
    await expect(panel.getByRole('heading', { name: 'Comparar recorridos' })).toBeVisible()
    await expect(page.getByTestId('recorridos-ayuda')).toBeVisible()

    const desde = page.getByRole('combobox', { name: 'Desde: buscar una estación' })
    await desde.fill('atocha')
    await desde.press('Enter')
    await expect(page).toHaveURL(/\/recorridos\/madrid-puerta-de-atocha$/)
    const hasta = page.getByRole('combobox', { name: 'Hasta: buscar una estación' })
    await hasta.fill('cordoba')
    await page.getByRole('option', { name: /^Córdoba/ }).click()
    await expect(page).toHaveURL(/\/recorridos\/madrid-puerta-de-atocha\/cordoba$/)

    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toHaveCount(2)
    await expect(page.getByTestId('recorridos-resumen')).toContainText('Dos recorridos, del más corto al más largo.')
    await expect(recorridos.nth(0)).toContainText('Por la alta velocidad')
    await expect(recorridos.nth(0)).toContainText('343,7 km · 1 h 21 min sin paradas · sin vía única')
    await expect(recorridos.nth(0)).toContainText('Pasa por Ciudad Real, Puertollano y Villanueva de Córdoba.')
    await expect(recorridos.nth(1)).toContainText('Por la línea convencional')
    await expect(recorridos.nth(1)).toContainText('440,7 km · 3 h 6 min sin paradas · 194,1 km de vía única')
    await expect(recorridos.nth(1)).toContainText('Alcázar de San Juan')
    // trenes directos del día de referencia, por recorrido
    await expect(page.getByTestId('recorridos-resumen')).toContainText(/Hay \d+ trenes directos en este sentido/)
    await expect(recorridos.nth(0).getByTestId('recorrido-trenes')).toContainText(/\d+ trenes directos en el horario del .*; el más rápido tarda \d h/)
    await expect(recorridos.nth(1).getByTestId('recorrido-trenes')).toContainText(`Ningún tren directo en el horario del ${referenciaBreve}.`)
    await expect(page.getByTestId('comparador').getByTestId('horario-parcial')).toHaveCount(0)
    // los dos límites del cálculo, a la vista
    const limites = page.getByTestId('recorridos-limites')
    await expect(limites).toContainText('no es un horario')
    await expect(limites).toContainText('sin mirar el ancho de vía')

    const tramosElegidos = () => page.evaluate(async () => {
      const map = (globalThis as unknown as { __onielMap?: MapLibreMap }).__onielMap
      const source = 'oniel-segments'
      if (!map?.getSource(source)) return null
      const datos = (await (map.getSource(source) as GeoJSONSource).getData()) as FeatureCollection
      let elegidos = 0
      let atenuados = 0
      for (const f of datos.features) {
        const estado = map.getFeatureState({ source, id: f.id! })
        if (Boolean(estado?.recorrido) === Boolean(estado?.atenuado)) return null
        if (estado?.atenuado) atenuados++
        if (estado?.elegido) {
          if (estado.atenuado) return null
          elegidos++
        }
      }
      return atenuados ? elegidos : null
    })
    // el primero es el elegido; al tocar otro, cambia el resaltado del mapa
    await expect(recorridos.nth(0).getByRole('button', { name: 'Por la alta velocidad' })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByTestId('mapa')).toHaveAttribute('data-recorrido-elegido', '10')
    await expect.poll(tramosElegidos).toBe(10)
    await recorridos.nth(1).getByRole('button', { name: 'Por la línea convencional' }).click()
    await expect(recorridos.nth(1).locator('.recorrido-titulo')).toHaveAttribute('aria-pressed', 'true')
    // Las dos agujas de la línea convencional en Espelúy dividen la llegada desde Linares en tres tramos.
    await expect(page.getByTestId('mapa')).toHaveAttribute('data-recorrido-elegido', '27')
    await expect.poll(tramosElegidos).toBe(27)

    // el detalle dice las líneas de cada recorrido y el método
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(page.getByTestId('recorrido-detalle').nth(1)).toContainText('Línea convencional Madrid – Alcázar de San Juan – Córdoba')

    await page.getByTestId('recorridos-invertir').click()
    await expect(page).toHaveURL(/\/recorridos\/cordoba\/madrid-puerta-de-atocha$/)
    await page.getByTestId('volver-red').click()
    await expect(page.getByTestId('vista-red')).toBeVisible()
  })

  test('la lista de sugerencias de «Desde» queda por delante del campo «Hasta» y se puede pulsar', async ({ page }) => {
    await page.goto('/recorridos')
    const desde = page.getByRole('combobox', { name: 'Desde: buscar una estación' })
    await desde.fill('m')
    const primera = page.getByTestId('recorridos-desde').getByRole('option').first()
    await expect(primera).toBeVisible()
    // Playwright solo da por pulsable un elemento si es él quien recibe el clic en ese punto: con la fila «Hasta» encima, falla.
    await primera.click({ trial: true })
    // Y la lista sale alineada con el campo en el que se escribe.
    const campo = await page.getByTestId('recorridos-desde-buscador').boundingBox()
    const lista = await page.getByTestId('recorridos-desde').locator('.buscador-lista').boundingBox()
    expect(Math.abs(lista!.x - campo!.x)).toBeLessThan(2)
    await primera.click()
    await expect(page).toHaveURL(/\/recorridos\/[a-z0-9-]+$/)
  })

  test('Madrid – Ciudad Real con la alta velocidad cerrada señala el recorrido por Manzanares', async ({ page }) => {
    await page.goto(`/recorridos/${MADRID}/ciudad-real/c~${URDA_CIUDAD_REAL}`)
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toHaveCount(2)
    await expect(page.getByTestId('recorridos-escenario')).toContainText('cierre de Urda – Ciudad Real')
    await expect(recorridos.nth(0)).toContainText('170,9 km')
    await expect(recorridos.nth(0).getByTestId('recorrido-corte').first()).toBeVisible()
    await expect(recorridos.nth(0)).toContainText('Cerrado en este supuesto entre Urda y Ciudad Real.')
    await expect(recorridos.nth(1)).toContainText('Por Manzanares')
    await expect(recorridos.nth(1)).toContainText('Recorre dos líneas · el más corto que no está cortado')
    await expect(recorridos.nth(1)).toContainText('260,5 km · 1 h 47 min sin paradas · 64,4 km de vía única')
    // sin el supuesto, la URL vuelve a ser la de las dos estaciones
    await page.getByRole('button', { name: 'Quitar el supuesto' }).click()
    await expect(page).toHaveURL(/\/recorridos\/madrid-puerta-de-atocha\/ciudad-real$/)
    await expect(recorridos).toHaveCount(2)
  })

  test('Madrid – Mérida detalla la vía por Manzanares y cuenta un recorrido más largo', async ({ page }) => {
    await page.goto('/recorridos/madrid-puerta-de-atocha/merida')
    const via = page.getByTestId('recorrido').nth(2)
    await expect(via).toContainText('Por Manzanares y Ciudad Real')
    await expect(via).toContainText('Recorre tres líneas')
    await expect(via).toContainText('539,2 km')
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(page.getByTestId('recorrido-detalle').nth(2)).toContainText('Línea convencional Manzanares – Ciudad Real, de Manzanares a Ciudad Real: 64,4 km')
    await expect(page.getByTestId('mas-detalle')).toContainText('2 más que no se enseñan')
  })

  test('Sevilla – Manzanares tiene tres recorridos con nombres distintos y ningún tren directo', async ({ page }) => {
    await page.goto('/recorridos/sevilla-santa-justa/manzanares')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toHaveCount(3)
    await expect(recorridos.nth(0)).toContainText('Por Córdoba')
    await expect(recorridos.nth(0)).toContainText('373,8 km')
    await expect(recorridos.nth(1)).toContainText('Por Mérida y Ciudad Real')
    await expect(recorridos.nth(1)).toContainText('582,1 km')
    await expect(recorridos.nth(2)).toContainText('Por Huelva, Mérida y Ciudad Real')
    await expect(recorridos.nth(2)).toContainText('710,8 km')
    await expect(page.getByTestId('comparador')).not.toContainText('666,4')
    await expect(page.getByTestId('recorridos-resumen')).toHaveText(/^Tres recorridos, del más corto al más largo\. No hay trenes directos en este sentido en el horario del .+\.$/)
  })

  test('de Chamartín a Atocha se vuelve por Sol o por Recoletos', async ({ page }) => {
    await page.goto('/recorridos/madrid-chamartin/madrid-puerta-de-atocha')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toHaveCount(2)
    await expect(recorridos.locator('.recorrido-titulo')).toHaveText(['Por Recoletos', 'Por Sol'])
    await expect(recorridos.first()).toContainText('8,0 km')
    await expect(recorridos.last()).toContainText('8,7 km')
    await expect(page.getByTestId('comparador')).not.toContainText('Torrejón de Velasco')
    await expect(page.getByTestId('comparador')).not.toContainText('65,2')
  })

  test('de Sevilla a Málaga por Osuna o con inversión de marcha en Córdoba', async ({ page }) => {
    for (const [de, a] of [['sevilla-santa-justa', 'malaga-maria-zambrano'], ['malaga-maria-zambrano', 'sevilla-santa-justa']]) {
      await page.goto('/recorridos/' + de + '/' + a)
      const rutas = page.getByTestId('recorrido')
      await expect(rutas).toHaveCount(3)
      await expect(rutas.first()).toContainText('219,7 km')
      await expect(rutas.first().getByTestId('recorrido-inversion')).toHaveCount(0)
      await expect(rutas.nth(1).locator('.recorrido-titulo')).toHaveText('Por Córdoba')
      await expect(rutas.nth(1)).toContainText('295,7 km')
      await expect(rutas.nth(1).getByTestId('recorrido-inversion')).toHaveText('Invierte la marcha en Córdoba.')
      await expect(rutas.last()).toContainText('311,0 km')
      await expect(rutas.last().locator('.recorrido-titulo')).toHaveText(de === 'sevilla-santa-justa' ? 'Por Córdoba y Bobadilla' : 'Por Bobadilla y Córdoba')
      await expect(rutas.last().getByTestId('recorrido-inversion')).toHaveText('Invierte la marcha en Córdoba.')
    }
    // donde no hace falta invertirla, la frase no sale
    await page.goto('/recorridos/madrid-puerta-de-atocha/cordoba')
    await expect(page.getByTestId('recorrido').first()).toContainText('343,7 km')
    await expect(page.getByTestId('recorrido-inversion')).toHaveCount(0)
  })

  test('los recorridos se nombran por ciudades y estaciones, nunca por bifurcaciones', async ({ page }) => {
    await page.goto('/recorridos/madrid-chamartin/bilbao-abando')
    const titulos = page.locator('.recorrido-titulo')
    // Dos caminos por el cambiador comparten solo parte del ramal de Magaz.
    await expect(titulos).toHaveCount(3)
    await expect(titulos.nth(0)).toHaveText('Por Segovia, Burgos y Miranda de Ebro y la alta velocidad')
    await expect(titulos.nth(1)).toHaveText('Por el ramal de Magaz')
    await expect(titulos.nth(2)).toHaveText('Por Palencia y Venta de Baños')
    await expect(titulos.nth(0)).toBeVisible()
    await expect(titulos.nth(1)).toBeVisible()
    await expect(titulos.nth(2)).toBeVisible()
    for (const ruta of ['/recorridos/caceres/madrid-puerta-de-atocha', '/recorridos/valencia-joaquin-sorolla/barcelona-sants', '/recorridos/merida/sevilla-santa-justa']) {
      await page.goto(ruta)
      await expect(page.getByTestId('recorrido').first()).toBeVisible()
      for (const titulo of await page.locator('.recorrido-titulo').allTextContents()) {
        expect(titulo).toMatch(/^Por /)
        expect(titulo).not.toMatch(/Bifurcación|Bif\./)
      }
    }
  })

  test('los trenes de Mérida y de Huelva encajan en alguno de los recorridos', async ({ page }) => {
    await page.goto('/recorridos/merida/sevilla-santa-justa')
    await expect(page.getByTestId('recorridos-resumen')).toContainText(`Hay 1 tren directo en este sentido en el horario del ${referenciaBreve}.`)
    await expect(page.getByTestId('recorridos-trenes-fuera')).toHaveCount(0)
    await expect(page.getByTestId('recorrido').first()).toContainText('239,0 km')
    await page.goto('/recorridos/madrid-puerta-de-atocha/huelva')
    await expect(page.getByTestId('recorridos-resumen')).toContainText('Hay 2 trenes directos en este sentido')
    // El 02384 va directo por San Jerónimo. El 02494 entra en Santa Justa y cambia de sentido.
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.nth(0)).toContainText('573,6 km')
    await expect(recorridos.nth(0)).toContainText('02384')
    await expect(recorridos.nth(1)).toContainText('587,3 km')
    await expect(recorridos.nth(1)).toContainText('02494')
    await expect(recorridos.nth(1).getByTestId('recorrido-inversion')).toContainText('Sevilla-Santa Justa')
    await expect(page.getByTestId('recorridos-trenes-fuera')).toHaveCount(0)
    // donde todos los trenes directos siguen algún recorrido, la frase no sale
    await page.goto('/recorridos/madrid-puerta-de-atocha/cordoba')
    await expect(page.getByTestId('recorridos-resumen')).toContainText(/Hay \d+ trenes directos en este sentido/)
    await expect(page.getByTestId('recorridos-trenes-fuera')).toHaveCount(0)
  })

  test('de Madrid-Puerta de Atocha a Bilbao el recorrido más corto encadena cinco líneas', async ({ page }) => {
    // El Pasillo Verde, la convencional por Ávila, Valladolid–Burgos, Burgos–Vitoria hasta Miranda y Miranda–Bilbao.
    await page.goto('/recorridos/madrid-puerta-de-atocha/bilbao-abando')
    const corto = page.getByTestId('recorrido').first()
    await expect(corto.locator('.recorrido-titulo')).toHaveText('Por Ávila, Burgos y Miranda de Ebro')
    await expect(corto).toContainText('Recorre cinco líneas')
    await expect(corto).toContainText('569,5 km')
    await expect(corto).toContainText('Madrid-Príncipe Pío')
    await expect(page.getByTestId('comparador')).not.toContainText('No hay ningún recorrido')
  })

  test('la ficha de una estación abre el comparador con ella como salida', async ({ page }) => {
    await page.goto('/nodo/manzanares')
    await page.getByTestId('recorridos-desde-aqui').click()
    await expect(page).toHaveURL(/\/recorridos\/manzanares$/)
    await expect(page.getByTestId('recorridos-desde')).toContainText('Manzanares')
    await page.getByTestId('recorridos-desde').getByRole('button', { name: /Cambiar/ }).click()
    await expect(page).toHaveURL(/\/recorridos$/)
  })

  test('una estación que no existe en la URL queda sin elegir', async ({ page }) => {
    await page.goto('/recorridos/atlantida/cordoba')
    await expect(page.getByRole('combobox', { name: 'Desde: buscar una estación' })).toBeVisible()
    await expect(page.getByTestId('recorridos-hasta')).toContainText('Córdoba')
    await expect(page.getByTestId('recorrido')).toHaveCount(0)
  })
})
