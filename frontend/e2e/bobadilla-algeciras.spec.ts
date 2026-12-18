import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'bobadilla-ronda-algeciras'
const paso = linea + ':ronda:arriate'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('la vía de Ronda conserva el enlace en Bobadilla y el aviso de las obras', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/bobadilla')
  await expect(page.getByTestId('nodo-linea-utrera-osuna-bobadilla')).toBeVisible()
  await expect(page.getByTestId('nodo-linea-bobadilla-el-chorro-malaga')).toBeVisible()
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(15)
  for (const nombre of ['Bobadilla', 'Campillos', 'Setenil', 'Ronda', 'Arriate', 'Gaucín', 'Los Barrios', 'Algeciras']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('autobús')
  await expect(page.getByTestId('interrupcion')).toContainText('San Roque')
  await expect(page.getByTestId('nota-horario')).toContainText('16 de marzo de 2026')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
})

test('ambos sentidos de la línea 420 se unen a Osuna sin duplicar Bobadilla', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  const inicio = 'osuna'
  for (const [desde, hasta] of [[inicio, 'algeciras'], ['algeciras', inicio]]) {
    const [ruta] = findRoutes(grafo, desde, hasta)
    expect(ruta.node_ids.filter((n) => n === 'bobadilla')).toHaveLength(1)
    expect(ruta.node_ids).toContain('ronda')
    expect(ruta.segment_ids).toHaveLength(25)
    expect(ruta.segment_ids.filter((id) => id.startsWith(linea + ':'))).toHaveLength(15)
  }
})

test('el cierre de un tramo de la 420 conserva la interrupción y no cuenta los autobuses @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['bobadilla-algeciras-2026-03-16'])
  expect(s.passes).toEqual([])
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['bobadilla-algeciras-2026-03-16'])
})
