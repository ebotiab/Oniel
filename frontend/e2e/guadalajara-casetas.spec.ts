import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'guadalajara-casetas'
const paso = linea + ':baides:siguenza'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('el esquema del Jalón une Guadalajara y Casetas y el aviso separa los autobuses', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const nombre of ['Guadalajara', 'Sigüenza', 'Arcos de Jalón', 'Ariza', 'Calatayud', 'Ricla-La Almunia', 'Casetas']) {
    await expect(esquema).toContainText(nombre)
  }
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(35)
  await expect(esquema.getByRole('button', { name: /^Tramo Salillas de Jalón – Épila/ })).toBeVisible()
  await expect(esquema.getByRole('button', { name: /^Tramo Grisén – Casetas/ })).toBeVisible()
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('autobuses')
  await expect(page.getByTestId('nota-horario')).toContainText('1 de abril de 2025')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
})

test('la convencional entra por Casetas en ambos sentidos y no salta al ancho estándar en Calatayud', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  const caminos = ['guadalajara-casetas', 'zaragoza-castejon-logrono']
  const puntos = ['guadalajara', 'siguenza', 'aguja-torralba', 'calatayud', 'grisen', 'casetas', 'utebo', 'zaragoza-delicias']
  for (const vuelta of [false, true]) {
    const orden = vuelta ? [...puntos].reverse() : puntos
    const [ruta] = findRoutes(grafo, orden[0], orden[orden.length - 1])
    expect(ruta.node_ids.filter((id) => puntos.includes(id))).toEqual(orden)
    expect(ruta.line_ids).toEqual(vuelta ? [...caminos].reverse() : caminos)
    expect(ruta.segment_ids.filter((id) => id.startsWith(linea + ':'))).toHaveLength(35)
    expect(ruta.reverse_node_ids).toEqual([])
  }
})

test('el cierre de un tramo del Jalón conserva la interrupción y no cuenta los autobuses @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['jalon-servicio-2025-04-01'])
  expect(s.passes).toEqual([])
  const ebro = 'zaragoza-castejon-logrono:utebo:casetas'
  const comun = await request.get('/api/segments/' + ebro + '/services?date=' + fecha)
  expect(comun.ok()).toBe(true)
  const compartido = await comun.json() as SegmentServicesOut
  // Los billetes 37437 y 37438 viajan en el Intercity y no suman trenes.
  expect(compartido.passes).toHaveLength(29)
  expect(compartido.interruptions ?? []).toEqual([])
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['jalon-servicio-2025-04-01'])
})
