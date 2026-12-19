import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const fecha = '2026-12-18'
const linea = 'murcia-cartagena'
const entrada = [
  'lav-monforte-murcia:aguja-el-regueron:murcia-del-carmen',
  'lav-monforte-murcia:bif-el-regueron:aguja-el-regueron',
]
const nodos = ['bif-el-regueron', 'balsicas-mar-menor', 'torre-pacheco', 'aguja-cartagena', 'cartagena']
const tramos = nodos.slice(1).map((nodo, i) => [linea, nodos[i], nodo].join(':'))
const trenes = [
  '01460', '01463', '14202', '14510', '14512', '14514', '14515', '14516', '14517', '14518',
  '14519', '14521', '14541', '14542', '14544', '14545', '14546', '14547', '35604', '35623',
]

test('la 352 llega a Cartagena por Balsicas y Torre-Pacheco', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/cartagena')
  await page.getByRole('button', { name: '← Toda la línea' }).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(4)
  for (const nodo of nodos) await expect(esquema.getByTestId('esquema-nodo-' + nodo)).toBeVisible()
  await page.goto('/tramo/' + tramos[1])
  await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
  await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('De liberación automática en vía única')
  const lista = page.getByTestId('lista-servicios')
  await expect(lista.locator('li')).toHaveCount(trenes.length)
  await expect(lista).toContainText('35623')
  await expect(lista).not.toContainText('38623')
})

test('en ambos sentidos se toma una vez el acceso común de El Reguerón', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [desde, hasta] of [['murcia-del-carmen', 'cartagena'], ['cartagena', 'murcia-del-carmen']]) {
    const [ruta] = findRoutes(grafo, desde, hasta)
    const camino = [...entrada, ...tramos]
    expect(ruta.segment_ids).toEqual(desde === 'cartagena' ? camino.reverse() : camino)
  }
})

test('los billetes de Proximidad y los autobuses de Archena no añaden trenes @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta la API de horarios')
  for (const id of [...tramos, ...entrada, 'alcazar-albacete:albacete-los-llanos:bif-chinchilla']) {
    const r = await request.get('/api/segments/' + id + '/services?date=' + fecha)
    expect(r.ok()).toBe(true)
    const s = await r.json() as SegmentServicesOut
    const numeros = s.passes.map((p) => p.service.train_number).sort()
    if (tramos.includes(id)) expect(numeros).toEqual(trenes)
    if (entrada.includes(id)) expect(numeros.filter((n) => trenes.includes(n))).toEqual(trenes)
    for (const numero of ['37460', '37463', '38604', '38623', '38302', '11092', '11093', '11182', '11183']) {
      expect(numeros).not.toContain(numero)
    }
  }
  const cierre = await request.post('/api/simulations/closure', {
    data: { segment_id: tramos[1], date: fecha, start: '00:00', end: '23:59' },
  })
  expect(cierre.ok()).toBe(true)
  const resultado = await cierre.json() as ClosureResult
  expect(resultado.items.map((t) => t.service.train_number).sort()).toEqual(trenes)
})
