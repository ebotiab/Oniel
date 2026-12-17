import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, Route, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'

const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const linea = 'canfranc-huesca'
const bif = 'bif-hoya-de-huesca'
const norte = linea + ':canfranc:villanua'
const enlace = linea + ':aguja-hoya-de-huesca:' + bif
const comun = 'lav-zaragoza-huesca:' + bif + ':huesca'
const delicias = 'zaragoza-delicias'
const date = '2026-12-18'
const lista = ['15640', '15642', '15645', '15653']
const grafo = buildGraph(composeNetwork(JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut, {}))

test('las paradas del regional de Canfranc y los dos pasos por Huesca', async ({ page }) => {
  await page.clock.setFixedTime(new Date(date + 'T09:00:00+01:00'))
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const nombre of ['Canfranc', 'Castiello-Pueblo', 'Jaca', 'Ayerbe', 'Huesca']) {
    await expect(esquema).toContainText(nombre)
  }
  for (const id of [norte, enlace, comun]) {
    await page.goto('/tramo/' + id)
    const servicios = page.getByTestId('lista-servicios')
    await expect(servicios.locator('li')).toHaveCount(id === comun ? 16 : 4)
    for (const numero of lista) await expect(servicios).toContainText(numero)
  }
})

test('entre Zaragoza y Canfranc se invierte en Huesca en los dos sentidos', () => {
  for (const [from, to] of [[delicias, 'canfranc'], ['canfranc', delicias]]) {
    const [ruta] = findRoutes(grafo, from, to)
    expect(ruta.length_km).toBe(225.8)
    expect(ruta.reverse_node_ids).toEqual(['huesca'])
    const i = ruta.node_ids.indexOf('huesca')
    expect(ruta.node_ids.slice(i - 1, i + 2)).toEqual([bif, 'huesca', bif])
    expect(ruta.segment_ids.filter((id) => id === comun)).toHaveLength(2)
    expect(ruta.node_ids).toContain('zaragoza-goya')
    expect(findRoutes(grafo, from, to, scenarioFromCode('c~' + comun))).toEqual([])
  }
})

test('los trenes de Canfranc pasan por la 212 y por la vía convencional de Tardienta @api', async ({ request }) => {
  test.skip(estatico, 'Necesita los horarios de la API local.')
  const pasos = async (id: string) => {
    const r = await request.get('/api/segments/' + id + '/services', { params: { date } })
    expect(r.ok()).toBeTruthy()
    return ((await r.json()) as SegmentServicesOut).passes
  }
  for (const id of [norte, enlace]) {
    expect((await pasos(id)).map((p) => p.service.train_number).sort()).toEqual(lista)
  }
  const doble = (await pasos(comun)).filter((p) => p.later_passes?.length)
  expect(doble.map((p) => p.service.train_number).sort()).toEqual(lista)
  for (const p of doble) {
    expect(p.km_increasing).toBe(true)
    expect(p.later_passes?.[0].km_increasing).toBe(false)
  }
  const alta = await pasos('lav-zaragoza-huesca:bif-huesca:tardienta')
  const regionales = await pasos('miraflores-tardienta-lleida:almudevar:tardienta')
  for (const numero of lista) {
    expect(regionales.some((p) => p.service.train_number === numero)).toBe(true)
    expect(alta.some((p) => p.service.train_number === numero)).toBe(false)
  }
})

test('el corte distingue las dos visitas a la bifurcación y cuenta cada tren una vez @api', async ({ request }) => {
  test.skip(estatico, 'Necesita el simulador.')
  for (const [start, end, numero] of [
    ['08:44', '08:45', '15645'], ['08:51', '08:52', '15645'],
    ['09:44', '09:45', '15640'], ['09:51', '09:52', '15640'],
    ['00:00', '23:59', ''],
  ]) {
    const r = await request.post('/api/simulations/closure', { data: { segment_id: comun, date, start, end } })
    expect(r.ok()).toBeTruthy()
    const afectados = ((await r.json()) as ClosureResult).items.map((i) => i.service.train_number)
    expect(new Set(afectados).size).toBe(afectados.length)
    if (numero) expect(afectados).toContain(numero)
    else expect(afectados).toHaveLength(16)
  }
})

test('la API y el comparador coinciden en la inversión de Huesca y al cerrar el acceso @api', async ({ request }) => {
  test.skip(estatico, 'Necesita la API local.')
  for (const [from, to] of [[delicias, 'canfranc'], ['canfranc', delicias]]) {
    for (const scenario of ['', 'c~' + comun]) {
      const r = await request.get('/api/routes', { params: { from, to, date, scenario } })
      expect(r.ok()).toBeTruthy()
      const json = (await r.json()) as { routes: (Route & { interruptions: unknown })[] }
      const local = findRoutes(grafo, from, to, scenarioFromCode(scenario))
      expect(json.routes.map(({ interruptions: _avisos, ...route }) => route)).toEqual(local)
    }
  }
})
