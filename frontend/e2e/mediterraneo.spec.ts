import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { emptyScenario, withClosures } from '../src/routing/scenario.ts'

const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(ruta, import.meta.url), 'utf-8')) as T
const red = composeNetwork(leer<NetworkIndexOut>('../public/data/index.json'), {})
const grafo = buildGraph(red)

const LINEA = 'valencia-castello-tarragona'
const NORD = 'valencia-estacio-del-nord'
const SOROLLA = 'valencia-joaquin-sorolla'
const JESUS = 'bif-jesus'
const UIC = 'bif-joaquin-sorolla-uic'
const ENLACE = 'enlace-jesus-joaquin-sorolla'
const AV = 'lav-madrid-valencia'
const CASTELLO = 'castello-de-la-plana'
const CAMP = 'camp-de-tarragona'
const BOELLA_CAMP = `${LINEA}:cambiador-la-boella:${CAMP}`
const SAGUNT_LES_VALLS = `${LINEA}:sagunt:les-valls`
const CASTELLO_BENICASSIM = `${LINEA}:castello-de-la-plana:benicassim`

test.describe('Línea de València a Camp de Tarragona: une la alta velocidad de Valencia y la de Barcelona', () => {
  test('sale del Nord y se une a la alta velocidad por la 044 y en Camp de Tarragona', () => {
    const nodos = red.nodes.filter((n) => n.line_id === LINEA).sort((a, b) => a.km - b.km)
    expect(nodos).toHaveLength(36)
    expect(nodos.slice(0, 2).map((n) => n.id)).toEqual([NORD, UIC])
    expect(nodos.at(-1)?.id).toBe(CAMP)
    const lineasDe = (id: string) => red.nodes.filter((n) => n.id === id).map((n) => n.line_id).sort()
    expect(lineasDe(SOROLLA)).toEqual([AV])
    expect(lineasDe(JESUS)).toEqual([ENLACE, AV])
    expect(lineasDe(UIC)).toEqual([ENLACE, LINEA])
    expect(lineasDe(CAMP)).toEqual(['lav-madrid-barcelona', LINEA])
    // la Estació del Nord es también el origen de la línea de Xàtiva y Alicante (#208)
    expect(lineasDe(NORD)).toEqual([LINEA, 'valencia-xativa-alicante'])
  })

  test('el ancho cambia por tramos: mixto desde la bifurcación UIC hasta Castelló, ibérico hasta La Boella y estándar hasta Camp de Tarragona', () => {
    const anchos = red.segments.filter((s) => s.line_id === LINEA && s.attributes?.gauge).map((s) => [s.id, s.attributes?.gauge?.value])
    expect(anchos.filter(([, v]) => v === 'mixto')).toHaveLength(18)
    expect(anchos.filter(([, v]) => v === 'estandar')).toEqual([[BOELLA_CAMP, 'estandar']])
    expect(anchos.map(([id]) => id)).toContain(SAGUNT_LES_VALLS)
    expect(anchos.map(([id]) => id)).not.toContain(CASTELLO_BENICASSIM)
    expect(anchos.map(([id]) => id)).not.toContain(`${LINEA}:${NORD}:${UIC}`)
    expect(red.lines.find((l) => l.id === LINEA)?.gauge_mm).toBe(1668)
  })

  test('el AVE vuelve a Jesús al invertir en Sorolla y el regional sale del Nord sin pasar por ella', () => {
    const madrid = 'madrid-puerta-de-atocha'
    const tension = 'cambio-tension-jesus'
    const font = 'valencia-la-font-de-sant-lluis'
    const puntos = new Set([JESUS, SOROLLA, UIC, tension, font, NORD])
    for (const inversa of [false, true]) {
      const via = (origen: string) => findRoutes(grafo, inversa ? CASTELLO : origen, inversa ? origen : CASTELLO)[0]
      const directo = via(madrid)
      expect(directo.length_km).toBe(462.6)
      expect(directo.reverse_node_ids).toEqual([SOROLLA])
      const orden = [JESUS, SOROLLA, JESUS, tension, UIC, font]
      expect(directo.node_ids.filter(n => puntos.has(n))).toEqual(inversa ? orden.reverse() : orden)
      expect(directo.segment_ids.filter(s => s === `${AV}:${JESUS}:${SOROLLA}`)).toHaveLength(2)
      expect(directo.segment_ids.filter(s => s.startsWith(`${ENLACE}:`))).toHaveLength(2)
      const desdeNord = via(NORD)
      expect(desdeNord.length_km).toBe(73.7)
      expect(desdeNord.node_ids.filter(n => puntos.has(n))).toEqual(inversa ? [font, UIC, NORD] : [NORD, UIC, font])
      expect(via(SOROLLA).length_km).toBe(72.9)
    }
  })

  test('de València a Barcelona hay cinco recorridos por la costa, Vilafranca, Valls o Camp de Tarragona y se descarta la vuelta por Madrid', () => {
    const costa = findRoutes(grafo, SOROLLA, 'barcelona-sants')
    expect(costa.map((r) => r.length_km)).toEqual([345.2, 360.4, 365.4, 377.6, 392.8])
    expect(costa[0].line_ids).toEqual([AV, LINEA, 'tarragona-barcelona'])
    expect(costa[1].line_ids).toEqual([AV, LINEA, 'tarragona-barcelona', 'sant-vicenc-vilafranca'])
    expect(costa[1].segment_ids.at(-1)).toBe('hospitalet-sants:l-hospitalet-de-llobregat:barcelona-sants')
    expect(costa[2].line_ids).toEqual([AV, LINEA, 'lav-madrid-barcelona'])
    const valls = [AV, LINEA, 'tarragona-barcelona', 'reus-bif-vila-seca', 'la-plana-reus', 'lleida-valls-sant-vicenc']
    expect(costa[3].line_ids).toEqual(valls)
    expect(costa[4].line_ids).toEqual([...valls, 'sant-vicenc-vilafranca'])
    // Sin el filtro de rodeos entran antes los que dan la vuelta por Teruel.
    const todos = findRoutes(grafo, SOROLLA, 'barcelona-sants', undefined, null, null)
    expect(todos.slice(5, 7).map(r => r.length_km)).toEqual([679, 700.2])
    for (const r of todos.slice(5, 7)) {
      expect(r.node_ids).toContain('teruel')
      expect(r.reverse_node_ids).toEqual(['sagunt'])
    }
    // Al cortar la línea de Teruel vuelven a entrar los dos por Caspe y Monzón entre los doce primeros.
    const corte = withClosures(emptyScenario(), ['zaragoza-teruel-sagunt:teruel:puerto-escandon'])
    const sinTeruel = findRoutes(grafo, SOROLLA, 'barcelona-sants', corte, null, null)
    expect(sinTeruel.slice(5, 7).map(r => r.length_km)).toEqual([845.3, 860.5])
    for (const r of sinTeruel.slice(5, 7)) {
      expect(r.node_ids).toContain('caspe')
      expect(r.node_ids).toContain('monzon-rio-cinca')
    }
    // Con dos cambios de línea caben tanto la costa como la vuelta por Atocha.
    const dosCambios = findRoutes(grafo, SOROLLA, 'barcelona-sants', undefined, 2, null)
    expect(dosCambios.find(r => r.length_km === 1009.8)?.node_ids).toContain('madrid-puerta-de-atocha')
    expect(findRoutes(grafo, SOROLLA, 'barcelona-sants', undefined, 2).map(r => r.length_km)).toEqual([345.2, 365.4])
    expect(findRoutes(grafo, NORD, 'castello-de-la-plana').map((r) => r.length_km)).toEqual([73.7])
    // y de Madrid a Barcelona hay ya otros caminos por València, por Cuenca o por Albacete, que acaban por la
    // alta velocidad, por Vilafranca o por la costa de Tarragona, y uno que deja la alta velocidad en Camp de Tarragona
    const cambio = 'enlace-cambiador-plasencia-de-jalon:union-plasencia-de-jalon:cambiador-plasencia-de-jalon'
    const abiertos = findRoutes(grafo, 'madrid-puerta-de-atocha', 'barcelona-sants')
    expect(abiertos.map(r => r.length_km)).toEqual([620.1, 627.2, 648.4, 648.6, 655.7, 660.8, 661.5, 662.9, 663.7, 663.8, 665, 670.9])
    expect(abiertos[0].segment_ids).not.toContain(cambio)
    expect(abiertos[1].segment_ids).toContain(cambio)
    expect(abiertos[1].node_ids).toContain('cambiador-zaragoza-delicias')
    expect(abiertos[2].segment_ids).toContain(cambio)
    expect(abiertos[2].node_ids).toContain('caspe')
    expect(abiertos[2].node_ids).not.toContain('cambiador-zaragoza-delicias')
    // Sin el cambiador de Plasencia de Jalón quedan las alternativas por Guadalajara.
    const sinPlasencia = withClosures(emptyScenario(), [cambio])
    const directos = findRoutes(grafo, 'madrid-puerta-de-atocha', 'barcelona-sants', sinPlasencia)
    // El Jalón y Caspe se pueden alcanzar por Sol o por Recoletos. Solo cambia el túnel de Madrid.
    expect(directos.map(r => r.length_km)).toEqual([620.1, 648.6, 660.8, 661.5, 663.8, 681, 682, 682.8, 689.3, 690, 696.2, 696.5])
    for (const i of [2, 6, 8]) {
      expect(directos[i].line_ids[0]).toBe('enlace-atocha-chamartin')
      expect(directos[i + 1].line_ids[0]).toBe('enlace-tunel-sol')
      expect(directos[i + 1].segment_ids.slice(2)).toEqual(directos[i].segment_ids.slice(3))
    }
    expect(directos[2].node_ids).toContain('cambiador-zaragoza-delicias')
    expect(directos[6].node_ids).toContain('caspe')
    expect(directos[11].node_ids).toContain('valls')
    // Al cerrar también la vía de contorno vuelven a caber las opciones de la costa y Almansa.
    const sinHenares = withClosures(emptyScenario(), ['madrid-guadalajara:hortaleza:odonnell', cambio])
    const aBarcelona = findRoutes(grafo, 'madrid-puerta-de-atocha', 'barcelona-sants', sinHenares)
    // y, desde la línea de València a Alicante por Xàtiva, dos más: por Albacete, Alicante y Xàtiva
    // por la costa de Tarragona hay que invertir la marcha en Cambrils (648,6 km; sin la regla de giro, 632,0), y los
    // dos que iban por Albacete a València ya no salen: giraban en la bifurcación de Albacete
    expect(aBarcelona.slice(0, 8).map((r) => r.length_km)).toEqual([620.1, 648.6, 663.8, 681, 696.2, 734.9, 750.1, 755.1])
    expect(aBarcelona[2].node_ids).toContain('vilafranca-del-penedes-convencional')
    expect(aBarcelona[3].node_ids).toContain('valls')
    expect(aBarcelona[4].node_ids).toContain('vilafranca-del-penedes-convencional')
    expect(aBarcelona[6].node_ids).toContain('vilafranca-del-penedes-convencional')
    expect(aBarcelona.some(r => r.node_ids.includes('almansa') && r.length_km === 829.9)).toBe(true)
    expect(aBarcelona[1].reverse_node_ids).toEqual(['cambrils'])
  })

  test('la ficha del último tramo dice que es de ancho estándar; la de un tramo de ancho ibérico no dice nada', async ({ page }) => {
    await page.goto(`/tramo/${BOELLA_CAMP}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('tramo-atributo-gauge')).toHaveText('Estándar: el de la alta velocidad')
    await page.goto(`/tramo/${SAGUNT_LES_VALLS}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('tramo-atributo-gauge')).toHaveText('Mixto: caben trenes de los dos anchos')
    await page.goto(`/tramo/${CASTELLO_BENICASSIM}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('tramo-vias')).toBeVisible()
    await expect(page.getByTestId('tramo-atributo-gauge')).toHaveCount(0)
  })
})
