import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'chinchilla-murcia'
const paso = linea + ':agramon:cieza'
const fecha = '2026-12-21'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('desde la bifurcación de Chinchilla se llega a Cieza y se explica el viaje en autobús', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/bif-chinchilla')
  await expect(page.getByTestId('nodo-linea-alcazar-albacete')).toBeVisible()
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(8)
  // En móvil el rótulo de Agramón no cabe entre los de Hellín y Cieza.
  await expect(esquema.getByRole('button', { name: 'Agramón, kilómetro 71,4', exact: true })).toBeVisible()
  if (test.info().project.name === 'escritorio') await expect(esquema).toContainText('Agramón')
  for (const nombre of ['Hellín', 'Cieza', 'Archena-Fortuna', 'Murcia del Carmen']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('autobús')
  await expect(page.getByTestId('interrupcion')).toContainText('Cieza')
  await expect(page.getByTestId('nota-horario')).toContainText('1 de septiembre de 2022')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
})

test('la línea por Cieza permite continuar a Cartagena sin invertir en Murcia en ninguno de los sentidos', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  const albacete = 'albacete-los-llanos'
  for (const [desde, hasta] of [[albacete, 'cartagena'], ['cartagena', albacete]]) {
    const ruta = findRoutes(grafo, desde, hasta).find((r) => r.segment_ids.includes(paso))!
    expect(ruta.node_ids.filter((n) => n === 'murcia-del-carmen')).toHaveLength(1)
    expect(ruta.node_ids).toContain('bif-chinchilla')
    expect(ruta.node_ids).toContain('hellin')
    expect(ruta.node_ids).toContain('archena-fortuna')
    expect(ruta.segment_ids.filter((id) => id.startsWith(linea + ':'))).toHaveLength(8)
    expect(ruta.segment_ids.filter((id) => id.startsWith('murcia-cartagena:'))).toHaveLength(4)
    expect(ruta.reverse_node_ids).toEqual([])
  }
})

test('el cierre de un tramo de la 320 conserva la interrupción y no cuenta los autobuses @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['chinchilla-murcia-2022-09-01'])
  expect(s.passes).toEqual([])
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['chinchilla-murcia-2022-09-01'])
})
