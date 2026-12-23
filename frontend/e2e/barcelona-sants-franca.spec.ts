import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

import { trenesDirectos } from '../src/app/recorridos.ts'
import { composeNetwork } from '../src/data/network.ts'
import type { LineDetailOut, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'
import { cobertura, indice } from './instantanea.ts'

const linea = 'barcelona-sants-franca'
const girona = 'barcelona-girona-portbou'
const terminal = 'barcelona-estacio-de-franca'
const sants = 'barcelona-sants'
const passeig = 'barcelona-passeig-de-gracia'
const comun = [girona + ':' + sants + ':' + passeig, girona + ':' + passeig + ':bif-arago']
const salida = girona + ':bif-arago:barcelona-el-clot'
const ramal = [linea + ':bif-arago:bif-glories-clot', linea + ':bif-glories-clot:' + terminal]
const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL('../public/data/' + ruta + '.json', import.meta.url), 'utf8')) as T
const trenes = (id: string) => leer<SegmentServicesOut>('segments/' + id.replaceAll(':', '--')).passes.map((p) => p.service.id).sort()
const llamadas = (id: string) => leer<NodeServicesOut>('nodes/' + id).calls

test('el túnel cuenta una sola vez cada tren de Estació de França y de Girona', () => {
  const barcelona = leer<LineDetailOut>('lines/' + linea)
  const portbou = leer<LineDetailOut>('lines/' + girona)
  expect(barcelona.segments.map((s) => s.id)).toEqual([...comun, ...ramal])
  expect(portbou.segments.slice(0, 3).map((s) => s.id)).toEqual([...comun, salida])
  const ids = trenes(ramal[0])
  expect(trenes(ramal[1])).toEqual(ids)
  expect(llamadas(terminal).map((c) => c.service_id).sort()).toEqual(ids)
  const todos = [...trenes(salida), ...ids].sort()
  expect(new Set(todos).size).toBe(todos.length)
  for (const id of comun) {
    expect(trenes(id)).toEqual(todos)
    expect(barcelona.counts[id]).toBe(todos.length)
    expect(portbou.counts[id]).toBe(todos.length)
  }
  for (const parada of [sants, passeig]) {
    expect(trenesDirectos(llamadas(terminal), llamadas(parada))).toEqual([])
    expect(trenesDirectos(llamadas(parada), llamadas(terminal))).toEqual([])
  }
})

test('el corte de un brazo deja abierto el otro y el del túnel afecta a ambos', () => {
  const graph = buildGraph(composeNetwork(indice, {}))
  for (const [fin, sigue, evita] of [[terminal, ramal[0], salida], ['barcelona-el-clot', salida, ramal[0]]]) {
    for (const [from, to] of [[sants, fin], [fin, sants]]) {
      const ruta = findRoutes(graph, from, to, scenarioFromCode('c~' + evita))[0]
      expect(ruta.segment_ids).toEqual(expect.arrayContaining([...comun, sigue]))
      expect(ruta.segment_ids).not.toContain(evita)
      const cierre = findRoutes(graph, from, to, scenarioFromCode('c~' + comun[1]))
      expect(cierre.every((r) => !r.segment_ids.includes(comun[1]))).toBe(true)
      if (fin === terminal) expect(cierre).toEqual([])
    }
  }
})

test('el buscador encuentra la terminal y el esquema distingue la salida a Girona', async ({ page }) => {
  await page.goto('/')
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  await page.getByRole('combobox', { name: 'Buscar una estación o una línea' }).fill('79400')
  const opcion = page.getByRole('option').filter({ hasText: 'Barcelona-Estació de França' }).filter({ hasText: 'Estación' })
  await expect(opcion).toHaveCount(1)
  await opcion.click()
  await expect(page).toHaveURL(/\/nodo\/barcelona-estacio-de-franca$/)
  const ficha = page.getByTestId('detalle-nodo')
  await expect(ficha.getByRole('heading', { name: 'Barcelona-Estació de França', exact: true })).toBeVisible()
  await expect(ficha.getByTestId('lista-destinos')).toContainText('Tarragona')
  await expect(ficha.getByTestId('lista-destinos')).not.toContainText('Barcelona-Sants')
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const id of [sants, passeig, 'bif-arago', terminal]) await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeAttached()
  await expect(esquema.getByTestId('esquema-nodo-barcelona-el-clot')).toHaveCount(0)
  await page.goto('/linea/' + girona)
  await expect(esquema.getByTestId('esquema-nodo-bif-arago')).toBeAttached()
  await expect(esquema.getByTestId('esquema-nodo-barcelona-el-clot')).toBeAttached()
  await expect(esquema.getByTestId('esquema-nodo-' + terminal)).toHaveCount(0)
})

test('la distancia entre Sants y la terminal no crea un viaje comercial urbano', async ({ page }) => {
  for (const [a, b] of [[sants, terminal], [terminal, sants]] as const) {
    await page.goto('/recorridos/' + a + '/' + b)
    const ruta = page.getByTestId('recorrido').first()
    await expect(ruta).toContainText('7,5 km')
    await expect(ruta.getByTestId('recorrido-trenes')).toContainText(/Ningún tren directo|Sin tren directo/)
    await expect(ruta).not.toContainText('El Clot')
  }
})

test('la API da los dos brazos y respeta la restricción de subida o bajada @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Necesita la API local.')
  if (!cobertura.reference_date) throw new Error('Falta la fecha de la instantánea')
  for (const date of new Set(['2026-12-11', '2026-12-18', '2026-12-22', cobertura.reference_date])) {
    const params = { date }
    const viajes = async (id: string) => {
      const r = await request.get('/api/segments/' + id + '/services', { params })
      expect(r.ok()).toBe(true)
      const out = await r.json() as SegmentServicesOut
      return out.passes.map((p) => p.service.id).sort()
    }
    const oferta = await viajes(ramal[1])
    expect(await viajes(ramal[0])).toEqual(oferta)
    const total = [...oferta, ...await viajes(salida)].sort()
    expect(new Set(total).size).toBe(total.length)
    for (const id of comun) expect(await viajes(id)).toEqual(total)
    const r = await request.get('/api/nodes/' + terminal + '/services', { params })
    expect(r.ok()).toBe(true)
    const est = await r.json() as NodeServicesOut
    expect(est.calls.map((c) => c.service_id).sort()).toEqual(oferta)
    if (date === '2026-12-18') {
      expect(oferta).toHaveLength(8)
      expect(total).toHaveLength(56)
      expect(est.destinations?.find((d) => d.node_id === 'tarragona')?.trains).toBe(4)
      expect(est.destinations?.some((d) => d.node_id === sants || d.node_id === passeig)).toBe(false)
    }
  }
})

test('el esquema ordena un tramo inverso por su posición en la ficha que lo comparte', async ({ page }) => {
  // Se invierte el primer tramo del titular en la respuesta de prueba.
  // Los kilómetros del ramal y el identificador de selección no cambian.
  await page.route(/\/(data\/index\.json|api\/lines)$/, async (route) => {
    const response = await route.fetch()
    const network = await response.json() as typeof indice
    const f = network.segment_features.features.find((s) => s.id === comun[0])!
    const p = f.properties
    Object.assign(p, {
      from_node_id: p.to_node_id, to_node_id: p.from_node_id,
      from_name: p.to_name, to_name: p.from_name, seq: 42,
    })
    await route.fulfill({ json: network })
  })
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  const tramo = esquema.getByTestId('esquema-tramo-1')
  await expect(tramo).toHaveAccessibleName(/Passeig.*Sants/)
  const zona = tramo.locator('rect').first()
  expect(Number(await zona.getAttribute('height'))).toBeGreaterThan(4)
  const siguiente = esquema.getByTestId('esquema-tramo-2').locator('rect').first()
  expect(Number(await zona.getAttribute('y'))).toBeLessThan(Number(await siguiente.getAttribute('y')))
  await expect(esquema.getByTestId('esquema-tramo-42')).toHaveCount(0)
})
