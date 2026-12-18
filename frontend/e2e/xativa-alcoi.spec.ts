import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'xativa-alcoi'
const paso = linea + ':ontinyent:agres'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('la vía hasta Alcoi conserva el transbordo en Xàtiva y el aviso de las obras', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/xativa')
  await expect(page.getByTestId('nodo-linea-valencia-xativa-alicante')).toBeVisible()
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(11)
  for (const nombre of ['Xàtiva', 'El Genovés', 'Albaida', 'Ontinyent', 'Agres', 'Cocentaina', 'Alcoi']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('autobús')
  await expect(page.getByTestId('interrupcion')).toContainText('Cercanías')
  await expect(page.getByTestId('nota-horario')).toContainText('24 de marzo de 2025')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
})

test('ambos sentidos de la línea 342 se unen a Valencia sin duplicar Xàtiva', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  const nord = 'valencia-estacio-del-nord'
  for (const [desde, hasta] of [[nord, 'alcoi'], ['alcoi', nord]]) {
    const [ruta] = findRoutes(grafo, desde, hasta)
    expect(ruta.node_ids.filter((n) => n === 'xativa')).toHaveLength(1)
    expect(ruta.node_ids).toContain('ontinyent')
    expect(ruta.segment_ids.filter((id) => id.startsWith('valencia-xativa-alicante:'))).toHaveLength(2)
    expect(ruta.segment_ids.filter((id) => id.startsWith('xativa-alcoi:'))).toHaveLength(11)
    expect(ruta.segment_ids).toHaveLength(13)
    expect(ruta.node_ids.slice(desde === nord ? 0 : -3, desde === nord ? 3 : undefined))
      .toEqual(desde === nord ? [nord, 'silla', 'xativa'] : ['xativa', 'silla', nord])
    expect(ruta.reverse_node_ids).toEqual([])
  }
})

test('el cierre de un tramo de la 342 conserva la interrupción y no cuenta los autobuses @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['xativa-alcoi-2025-03-24'])
  expect(s.passes).toEqual([])
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['xativa-alcoi-2025-03-24'])
})
