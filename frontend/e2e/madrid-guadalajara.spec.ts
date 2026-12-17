import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'madrid-guadalajara'
const paso = linea + ':torrejon-de-ardoz:alcala-de-henares'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('el esquema entra en Alcalá por la vía de contorno y explica la interrupción de los regionales', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const nombre of ['Madrid-Chamartín', 'Alcalá de Henares', 'Guadalajara']) {
    await expect(esquema).toContainText(nombre)
  }
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(6)
  await expect(esquema.getByRole('button', { name: /^Tramo Hortaleza – O’Donnell/ })).toBeVisible()
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('sigue abierta a otros trenes')
  await expect(page.getByTestId('nota-horario')).toContainText('1 de abril de 2025')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
})

test('la convencional enlaza con el Jalón por las cuatro vías entre San Fernando y Alcalá', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const tramos = indice.segment_features.features.map((f) => f.properties)
    .filter((s) => s.line_id === linea).sort((a, b) => a.seq - b.seq)
  expect(tramos.map((s) => s.tracks)).toEqual([2, 2, 2, 4, 4, 2])
  const grafo = buildGraph(composeNetwork(indice, {}))
  const puntos = ['madrid-chamartin', 'hortaleza', 'odonnell', 'san-fernando-de-henares',
    'torrejon-de-ardoz', 'alcala-de-henares', 'guadalajara', 'aguja-torralba', 'calatayud', 'casetas']
  for (const vuelta of [false, true]) {
    const orden = vuelta ? [...puntos].reverse() : puntos
    const [ruta] = findRoutes(grafo, orden[0], orden[orden.length - 1])
    expect(ruta.node_ids.filter((id) => puntos.includes(id))).toEqual(orden)
    expect(ruta.line_ids).toEqual(vuelta ? ['guadalajara-casetas', linea] : [linea, 'guadalajara-casetas'])
    expect(ruta.segment_ids).toHaveLength(41)
    expect(ruta.length_km).toBe(322.7)
    expect(ruta.reverse_node_ids).toEqual([])
  }
})

test('los trenes de Cercanías y los autobuses del plan alternativo quedan fuera del tramo @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['henares-servicio-2025-04-01'])
  expect(s.passes).toEqual([])
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['henares-servicio-2025-04-01'])
})
