import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'torralba-soria'
const paso = linea + ':almazan-villa:tardelcuende'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('el mapa conserva la línea de Soria y avisa del transporte por carretera', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const nombre of ['Torralba', 'Almazán-Villa', 'Tardelcuende', 'Quintana Redonda', 'Soria']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('autobuses')
  await expect(page.getByTestId('nota-horario')).toContainText('1 de abril de 2025')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
})

test('el recorrido entre Torralba y Soria tiene cinco estaciones y pasa por Coscurita en ambos sentidos', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  const nodos = ['torralba', 'coscurita', 'almazan-villa', 'tardelcuende', 'quintana-redonda', 'soria']
  for (const esperado of [nodos, [...nodos].reverse()]) {
    const [ruta] = findRoutes(grafo, esperado[0], esperado[5])
    expect(ruta.node_ids).toEqual(esperado)
    expect(ruta.reverse_node_ids).toEqual([])
  }
})

test('el cierre de un tramo de la 202 conserva la interrupción y no cuenta los autobuses @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['soria-servicio-2025-04-01'])
  expect(s.passes).toEqual([])
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['soria-servicio-2025-04-01'])
})
