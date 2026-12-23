import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { compararRecorridos, trenesDelRecorrido, trenesDirectos } from '../src/app/recorridos.ts'
import { composeNetwork } from '../src/data/network.ts'
import type { LineDetailOut, NodeServicesOut, Route, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'
import { indice } from './instantanea.ts'

const linea = 'logrono-miranda'
const aguja = 'aguja-haro-miranda'
const miranda = 'miranda-de-ebro'
const acceso = `burgos-miranda-vitoria:${aguja}:${miranda}`
const cambiador = 'enlace-cambiador-burgos:cambiador-burgos:salida-iberica-burgos'
const pancorbo = `burgos-miranda-vitoria:pancorbo:${aguja}`
const haro = `${linea}:haro:${aguja}`
const viaCambiador = 'enlace-cambiador-zaragoza:bif-cambiador-zaragoza:cambiador-zaragoza-delicias'
const viaConvencional = 'zaragoza-castejon-logrono:zaragoza-delicias:aguja-cim-zaragoza'
const propio = `${linea}:logrono:haro`
const orduna = 'miranda-bilbao:miranda-de-ebro:orduna'
const red = composeNetwork(indice, {})
const grafo = buildGraph(red)
const numeros = ['00437', '00438', '04687', '04786', '37437', '37438']
const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(`../public/data/${ruta}.json`, import.meta.url), 'utf8')) as T

test('el mapa y el esquema comparten el acceso a Miranda', async ({ page }) => {
  expect(red.segments.filter((s) => s.id === acceso)).toHaveLength(1)
  expect(red.turns[aguja]?.[pancorbo]).toBe(red.turns[aguja]?.[haro])
  expect(red.turns[aguja]?.[haro]).not.toBe(red.turns[aguja]?.[acceso])
  expect(red.connections.some((c) => c.id === 'conv-miranda-logrono')).toBe(false)
  const ficha = leer<LineDetailOut>(`lines/${linea}`)
  expect(ficha.segments.map((s) => s.id)).toEqual([propio, haro, acceso])
  expect(ficha.segments.at(-1)?.km_to).toBe(68.812)

  await page.goto(`/linea/${linea}`)
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toContainText('Logroño')
  await expect(esquema).toContainText('Miranda de Ebro')
  await esquema.getByTestId('esquema-nodo-haro').click()
  await expect(page.getByTestId('detalle-nodo').getByRole('heading', { name: 'Haro' })).toBeVisible()
  const billetes = page.locator('.lista-servicios li')
  await expect(billetes).toHaveCount(numeros.length)
  for (const numero of numeros) await expect(billetes.locator('strong').filter({ hasText: numero })).toHaveCount(1)
  for (const [regional, tren] of [['37437', '00437'], ['37438', '00438']] as const) {
    await expect(billetes.filter({ hasText: 'Regional ' + regional })).toContainText('plazas en el tren ' + tren)
  }
})

test('el comparador enseña tres billetes para dos trenes por Haro en cada sentido', async ({ page }) => {
  for (const [from, to, propios] of [
    ['logrono', miranda, ['00438', '04786', '37438']],
    [miranda, 'logrono', ['00437', '04687', '37437']],
  ] as const) {
    await page.goto(`/recorridos/${from}/${to}`)
    const ruta = page.getByTestId('recorrido').filter({ hasText: '68,8 km' }).first()
    await expect(ruta).toBeVisible()
    await expect(ruta.getByTestId('recorrido-trenes')).toContainText('2 trenes directos')
    await expect(ruta.locator('.lista-servicios li')).toHaveCount(2)
    await expect(ruta.locator('.lista-servicios li').filter({ hasText: propios[0] })).toContainText('también como Regional ' + propios[2])
    for (const numero of propios) await expect(ruta.locator('.lista-servicios li').filter({ hasText: numero })).toHaveCount(1)
  }
})

test('cada oferta sigue su recorrido en el comparador y el cierre afecta a los dos brazos', () => {
  const llamadas = (id: string) => leer<NodeServicesOut>(`nodes/${id}`).calls
  for (const [origen, destino, km, ida, vuelta, tramos] of [
    ['zaragoza-delicias', miranda, 234.5, '00438', '00437', [viaCambiador, propio, acceso]],
    ['barcelona-sants', 'bilbao-abando', 657.1, '00438', '00437', [propio, acceso, orduna]],
    ['madrid-chamartin', 'logrono', 456.0, '04687', '04786', [cambiador, pancorbo, acceso, haro]],
    ['madrid-chamartin', 'bilbao-abando', 491.2, '04187', '04186', [cambiador, pancorbo, acceso, orduna]],
    ['burgos-rosa-manzano', 'haro', 103.4, '04687', '04786', [cambiador, pancorbo, acceso, haro]],
  ] as const) {
    for (const [from, to, numero] of [[origen, destino, ida], [destino, origen, vuelta]] as const) {
      const directos = trenesDirectos(llamadas(from), llamadas(to))
      const { recorridos } = compararRecorridos(grafo, red, from, to, new Map())
      const ruta = recorridos.find((r) => tramos.every((id) => r.route.segment_ids.includes(id)))
      expect(ruta, `${from} → ${to}`).toBeDefined()
      if (!ruta) continue
      if (origen === 'burgos-rosa-manzano') {
        expect(ruta.route.reverse_node_ids).toContain(miranda)
        expect(ruta.route.segment_ids.filter((id) => id === acceso)).toHaveLength(2)
      } else {
        expect(ruta.route.length_km).toBeCloseTo(km, 0)
      }
      if (destino === 'bilbao-abando' && origen === 'madrid-chamartin') expect(ruta.route.segment_ids).not.toContain(propio)
      const pasos = new Map(ruta.tramosClave.map((id) => [
        id, new Set(leer<SegmentServicesOut>(`segments/${id.replaceAll(':', '--')}`).passes.map((p) => p.service.id)),
      ]))
      const trenes = trenesDelRecorrido(ruta, directos, pasos)
      expect(trenes.map((t) => t.train_number)).toContain(numero)
      const tren = trenes.find((t) => t.train_number === numero)
      if (origen === 'zaragoza-delicias') {
        expect(ruta.route.segment_ids).not.toContain(viaConvencional)
        expect(tren?.otraOferta).toEqual({ product: 'Regional', train_number: '37' + numero.slice(2) })
        const invertidos = trenesDirectos([...llamadas(from)].reverse(), [...llamadas(to)].reverse())
        expect(invertidos.find((t) => t.service_id === tren?.service_id)).toEqual(tren)
        const soloIntercity = trenesDirectos(llamadas(from), llamadas(to).filter((c) => c.train_number !== tren?.otraOferta?.train_number))
        expect(soloIntercity.find((t) => t.service_id === tren?.service_id)?.otraOferta).toBeUndefined()
      } else {
        expect(tren?.otraOferta).toBeUndefined()
      }
    }
  }
  const { passes } = leer<SegmentServicesOut>(`segments/${propio.replaceAll(':', '--')}`)
  expect(passes.map((p) => p.service.train_number).sort()).toEqual(['00437', '00438', '04687', '04786'])
  expect(passes.filter((p) => p.service.regional_number).map(({ service: s }) => [s.train_number, s.regional_number, s.regional_product] as const).sort((a, b) => a[0].localeCompare(b[0])))
    .toEqual([['00437', '37437', 'Regional'], ['00438', '37438', 'Regional']])
  for (const id of [viaCambiador, viaConvencional, orduna]) {
    const { passes } = leer<SegmentServicesOut>(`segments/${id.replaceAll(':', '--')}`)
    for (const [fisico, billete] of [['00437', '37437'], ['00438', '37438']] as const) {
      expect(passes.some((s) => s.service.train_number === fisico)).toBe(id !== viaConvencional)
      expect(passes.some((s) => s.service.regional_number === billete)).toBe(id === viaCambiador)
      expect(passes.some((s) => s.service.train_number === billete)).toBe(false)
    }
  }
  const manzanos = 'burgos-miranda-vitoria--miranda-de-ebro--manzanos'
  expect(leer<SegmentServicesOut>(`segments/${manzanos}`).passes.map((p) => p.service.train_number)).toEqual(expect.arrayContaining(['18021', '18029']))
  const corte = scenarioFromCode(`c~${acceso}`)
  for (const salida of ['logrono', 'burgos-rosa-manzano']) {
    const rodeos = findRoutes(grafo, salida, miranda, corte)
    expect(rodeos.length).toBeGreaterThan(0)
    for (const rodeo of rodeos) {
      expect(rodeo.segment_ids).not.toContain(acceso)
      expect(rodeo.line_ids).toContain('pamplona-altsasu')
    }
  }
  const [alternativa] = findRoutes(grafo, 'logrono', miranda, scenarioFromCode(`c~${propio}`))
  expect(alternativa?.line_ids).toContain('pamplona-altsasu')
  expect(alternativa?.segment_ids).not.toContain(acceso)
  expect(alternativa?.segment_ids).not.toContain(propio)
})

test('el Intercity de Logroño ocupa el acceso a Miranda antes y después de la parada', async ({ page }) => {
  const tramo = leer<SegmentServicesOut>(`segments/${acceso.replaceAll(':', '--')}`)
  const dobles = tramo.passes.filter((p) => p.later_passes?.length)
  expect(dobles.map((p) => p.service.train_number).sort()).toEqual(['04687', '04786'])
  expect(new Set(tramo.passes.map((p) => p.service.train_number)).size).toBe(tramo.passes.length)
  await page.goto('/tramo/' + acceso)
  const lista = page.getByTestId('lista-servicios')
  await expect(lista.locator('li')).toHaveCount(tramo.passes.length)
  for (const p of dobles) {
    const tren = lista.locator('li').filter({ hasText: p.service.train_number })
    await expect(tren).toHaveCount(1)
    const intervalos = tren.getByTestId('intervalo-de-paso')
    await expect(intervalos).toHaveCount(2)
    const [salida] = p.later_passes ?? []
    expect([p.km_increasing, salida?.km_increasing]).toEqual([true, false])
    expect(p.direction_label).toBe('Aguja de Haro → Miranda de Ebro')
    expect(salida?.direction_label).toBe('Miranda de Ebro → Aguja de Haro')
    for (const [i, paso] of [p, salida].entries()) {
      await expect(intervalos.nth(i)).toContainText(`${paso.enter}–${paso.exit}`)
      await expect(intervalos.nth(i)).toContainText(paso.direction_label)
    }
    if (tramo.date === '2026-12-21') {
      expect([p.exit, salida?.enter]).toEqual(p.service.train_number === '04687' ? ['11:32', '11:39'] : ['17:17', '17:23'])
    }
  }
})

test('la API conserva las seis ofertas y coincide con los recorridos del visor @api', async ({ page, request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Necesita la API local.')
  for (const date of ['2026-11-20', '2026-12-11']) {
    const params = { date }
    const response = await request.get('/api/nodes/haro/services', { params })
    expect(response.ok()).toBeTruthy()
    const ficha = await response.json() as NodeServicesOut
    expect(ficha.calls.map((c) => c.train_number).sort()).toEqual(numeros)
    for (const [id, total] of [[propio, 6], [haro, 6], [pancorbo, 29], [acceso, 33]] as const) {
      const response = await request.get(`/api/segments/${id}/services`, { params })
      expect(response.ok()).toBeTruthy()
      const { passes } = await response.json() as SegmentServicesOut
      expect(new Set(passes.map((p) => p.service.train_number)).size).toBe(total)
      const dosPasos = passes.filter((p) => p.later_passes?.length).map((p) => p.service.train_number).sort()
      expect(dosPasos).toEqual(id === acceso ? ['04687', '04786'] : [])
    }
  }
  for (const [from, to] of [['logrono', miranda], [miranda, 'logrono']] as const) {
    const response = await request.get('/api/routes', { params: { from, to } })
    expect(response.ok()).toBeTruthy()
    const { routes } = await response.json() as { routes: Route[] }
    expect(routes[0]).toMatchObject({ length_km: 68.8, segment_ids: findRoutes(grafo, from, to)[0]?.segment_ids })
    await page.goto(`/recorridos/${from}/${to}`)
    await expect(page.getByTestId('recorrido').first()).toContainText('68,8 km')
  }
})

test('la vía de Haro conserva las dos reanudaciones sin extender los cortes a Burgos', async ({ page }) => {
  for (const id of [linea + ':logrono:haro', haro, acceso]) {
    await page.goto('/tramo/' + id)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await page.getByTestId('mas-detalle').locator('summary').click()
    const anteriores = page.getByTestId('interrupcion-anterior')
    const cortes = anteriores.filter({ hasText: 'vía de Haro' })
    if (id === acceso) {
      await expect(cortes).toHaveCount(0)
      continue
    }
    await expect(cortes).toHaveCount(2)
    for (const [inicio, fin] of [['21 de noviembre', '23 de noviembre'], ['12 de diciembre', '14 de diciembre']]) {
      const corte = cortes.filter({ hasText: 'Desde el ' + inicio })
      await expect(corte).toHaveCount(1)
      await expect(corte.getByTestId('interrupcion-anterior-fechas')).toContainText('La circulación se reanudó el ' + fin + ' de 2026.')
      await expect(corte).toContainText('00437')
      await expect(corte).toContainText('00438')
      await expect(corte).toContainText('autobús en Logroño y los de Madrid, en Miranda de Ebro')
      await expect(corte.locator('.senal.roja')).toHaveCount(0)
    }
  }
})
