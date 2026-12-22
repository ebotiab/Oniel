import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'antequera-av-las-maravillas'
const enlace = 'enlace-cambiador-antequera'
const ana = 'antequera-santa-ana'
const centro = 'antequera-av'
const paso = linea + ':bif-las-maravillas:bif-la-veronica'
const fecha = '2026-12-18'

test('el esquema de Las Maravillas lleva de una estación a otra sin perder la salida de Osuna', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/' + centro)
  await expect(page.getByTestId('nodo-linea-lav-antequera-granada')).toBeVisible()
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(6)
  for (const id of [ana, 'aguja-las-maravillas', 'bif-las-maravillas', centro]) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeVisible()
  }
  // En móvil el primer párrafo también está en Más detalle.
  await page.getByTestId('mas-detalle').locator('summary').click()
  await expect(page.getByText(/Por La Verónica llega a la vía 11 de Antequera AV/).first()).toBeVisible()
  await page.goto('/linea/' + enlace)
  await expect(esquema.getByTestId('esquema-nodo-cambiador-antequera')).toBeVisible()
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(2)
})

test('la inversión de Antequera hacia Ronda se hace por el andén del mismo ancho', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [desde, hasta] of [[centro, 'ronda'], ['ronda', centro]]) {
    const regional = findRoutes(grafo, desde, hasta).filter((r) => r.node_ids.includes('bif-las-maravillas'))
    expect(regional).toHaveLength(1)
    expect(regional[0]!.reverse_node_ids).toEqual([ana])
    expect(regional[0]!.node_ids).not.toContain('cambiador-antequera')
  }
  for (const [desde, hasta] of [['puente-genil-herrera', 'ronda'], ['ronda', 'puente-genil-herrera']]) {
    const [ruta] = findRoutes(grafo, desde, hasta)
    expect(ruta.node_ids.filter((x) => x === 'cambiador-antequera')).toHaveLength(1)
    expect(ruta.reverse_node_ids).toEqual([])
  }
})

test('los regionales comparten dos tramos antes del corte, sin autobuses en la simulación @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta la API')
  for (const id of ['antequera-santa-ana:aguja-antequera-sur', 'aguja-antequera-sur:aguja-las-maravillas']) {
    const r = await request.get('/api/segments/utrera-osuna-bobadilla:' + id + '/services?date=' + fecha)
    expect(r.ok()).toBe(true)
    const s = await r.json() as SegmentServicesOut
    expect(s.passes.map((p) => p.service.train_number).sort()).toEqual(Array.from({ length: 12 }, (_, i) => String(13900 + i)))
    expect(s.interruptions ?? []).toEqual([])
  }
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['antequera-av-maravillas-2026-03-16'])
})
