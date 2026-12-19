import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'moreda-guadix-almeria'
const paso = linea + ':huercal-viator:almeria'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('la 410 conserva la estación de Moreda y el acceso a Almería durante las obras', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/moreda')
  await expect(page.getByTestId('nodo-linea-linares-baeza-moreda-granada')).toBeVisible()
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  const tramos = esquema.getByRole('button', { name: /^Tramo / })
  await expect(tramos).toHaveCount(9)
  // El esquema móvil abrevia u omite rótulos. Los botones identifican los dos extremos.
  const nodos = ['Moreda', 'Bifurcación Granada', 'Benalúa de Guadix', 'Guadix', 'Huéneja-Dólar', 'Fiñana', 'Gérgal', 'Gádor', 'Huércal-Viator', 'Almería']
  for (const [i, desde] of nodos.slice(0, -1).entries()) {
    await expect(tramos.nth(i)).toHaveAccessibleName(new RegExp(`^Tramo ${desde} – ${nodos[i + 1]},`))
  }
  for (const nombre of ['Moreda', 'Benalúa de Guadix', 'Guadix', 'Fiñana', 'Gérgal', 'Gádor', 'Huércal-Viator', 'Almería']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('autobús')
  await expect(page.getByTestId('interrupcion')).toContainText('Huércal-Viator')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
})

test('la curva de Granada a Guadix evita la estación de Moreda en ambos sentidos', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [desde, hasta] of [['granada', 'almeria'], ['almeria', 'granada']]) {
    const [ruta] = findRoutes(grafo, desde, hasta)
    expect(ruta.node_ids).not.toContain('moreda')
    expect(ruta.node_ids).toContain('bif-almeria')
    expect(ruta.node_ids).toContain('bif-granada')
    expect(ruta.segment_ids).toContain('enlace-moreda:bif-almeria:bif-granada')
    expect(ruta.segment_ids.at(desde === 'granada' ? -1 : 0)).toBe(paso)
  }
})

test('en Gádor pasan diez trenes distintos y ninguno sigue hasta Almería @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  for (const tramo of [linea + ':gador:huercal-viator', 'enlace-moreda:bif-almeria:bif-granada']) {
    const r = await request.get('/api/segments/' + tramo + '/services?date=' + fecha)
    expect(r.ok()).toBe(true)
    const s = await r.json() as SegmentServicesOut
    expect(s.passes.map((p) => p.service.train_number).sort()).toEqual([
      '02087', '02366', '13940', '13942', '13944', '13946', '13951', '13953', '13955', '13957',
    ])
  }
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['huercal-almeria-2024-03-05'])
  expect(s.passes).toEqual([])
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['huercal-almeria-2024-03-05'])
})
