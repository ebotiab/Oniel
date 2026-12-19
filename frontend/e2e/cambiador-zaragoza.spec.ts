import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut, Route, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'

const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const enlace = 'enlace-cambiador-zaragoza'
const bif = 'bif-cambiador-zaragoza'
const cambio = 'cambiador-zaragoza-delicias'
const aguja = 'aguja-cim-zaragoza'
const delicias = 'zaragoza-delicias'
const lav = 'lav-madrid-barcelona'
const ebro = 'zaragoza-castejon-logrono'
const via060 = [enlace, bif, cambio].join(':')
const via290 = [enlace, cambio, aguja].join(':')
const date = '2026-12-18'
const lista = ['00437', '00438', '00530', '00533', '00562', '00621', '00622']
const grafo = buildGraph(composeNetwork(JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut, {}))

test('las dos vías del cambiador tienen los mismos pasos sin parada comercial', async ({ page }) => {
  await page.clock.setFixedTime(new Date(date + 'T09:00:00+01:00'))
  await page.goto('/linea/' + enlace)
  await expect(page.getByRole('heading', { name: 'Enlace del cambiador de Zaragoza-Delicias' })).toBeVisible()
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toContainText('Cambiador de Zaragoza-Delicias')
  await expect(esquema).toContainText('Aguja de la CIM de Zaragoza')
  // El 00562 figura el viernes 18 en la API, pero no el lunes 21 de la instantánea.
  const esperados = estatico ? lista.filter(n => n !== '00562') : lista
  for (const id of [via060, via290]) {
    await page.goto('/tramo/' + id)
    const servicios = page.getByTestId('lista-servicios')
    await expect(servicios.locator('li')).toHaveCount(esperados.length)
    for (const n of esperados) await expect(servicios).toContainText(n)
  }
  await page.goto('/recorridos/lleida-pirineus/tudela-de-navarra')
  await expect(page.getByTestId('recorrido').first()).toContainText('213,5 km')
})

test('el túnel de Goya no permite pasar directamente al ancho estándar en Delicias', () => {
  for (const [origen, nodos] of [
    ['zaragoza-goya', ['zaragoza-portillo', delicias, aguja, 'utebo']],
    ['bif-huesca', [delicias, bif, cambio, aguja, 'utebo']],
    ['bif-moncasi', [bif, delicias, bif, cambio, aguja, 'utebo']],
  ] as const) {
    const ruta = [origen, ...nodos]
    for (const orden of [ruta, [...ruta].reverse()]) {
      const [primera] = findRoutes(grafo, orden[0], orden[orden.length - 1])
      expect(primera.node_ids).toEqual(orden)
      expect(primera.reverse_node_ids).toEqual(origen === 'bif-moncasi' ? [delicias] : [])
    }
  }
})

test('las circulaciones del enlace se separan de las de Moncasi y las del túnel @api', async ({ request }) => {
  test.skip(estatico, 'Necesita los horarios de la API local.')
  const numeros = async (id: string) => {
    const r = await request.get('/api/segments/' + id + '/services', { params: { date } })
    expect(r.ok()).toBeTruthy()
    return ((await r.json()) as SegmentServicesOut).passes.map((p) => p.service.train_number).sort()
  }
  expect(await numeros(via060)).toEqual(lista)
  expect(await numeros(via290)).toEqual(lista)
  const moncasi = await numeros([lav, 'bif-moncasi', bif].join(':'))
  const tunel = await numeros([ebro, delicias, aguja].join(':'))
  expect(await numeros([lav, bif, delicias].join(':'))).toEqual([...moncasi, ...lista].sort())
  expect(await numeros([ebro, aguja, 'utebo'].join(':'))).toEqual([...tunel, ...lista].sort())
})

test('un corte en cada lado del cambiador quita la ruta de alta velocidad en ambos sentidos @api', async ({ request }) => {
  test.skip(estatico, 'Necesita la API local.')
  for (const [from, to] of [['lleida-pirineus', 'tudela-de-navarra'], ['tudela-de-navarra', 'lleida-pirineus']]) {
    for (const tramo of ['', via060, via290]) {
      const scenario = tramo ? 'c~' + tramo : ''
      const r = await request.get('/api/routes', { params: { from, to, date, scenario } })
      expect(r.ok()).toBeTruthy()
      const json = (await r.json()) as { routes: (Route & { interruptions: unknown })[] }
      const local = findRoutes(grafo, from, to, scenarioFromCode(scenario))
      expect(json.routes.map(({ interruptions: _avisos, ...route }) => route)).toEqual(local)
      // Si se cierra cualquiera de los dos lados, el desvío por Tardienta
      // cruza el andén convencional de Delicias y el túnel de Portillo.
      expect(local[0].length_km).toBe(tramo ? 265.7 : 213.5)
      expect(local[0].node_ids.includes('zaragoza-portillo')).toBe(Boolean(tramo))
      expect(local[0].node_ids.includes(cambio)).toBe(!tramo)
      expect(local[0].node_ids.includes('tardienta')).toBe(Boolean(tramo))
    }
  }
})
