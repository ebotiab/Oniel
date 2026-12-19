import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const fecha = '2026-12-18'
const linea = 'alicante-elx-murcia'
const nodos = [
  'alicante-terminal', 'bif-alacant', 'sant-gabriel', 'torrellano', 'elx-parc', 'elx-carrus',
  'crevillent', 'san-isidro-albatera-catral', 'callosa-de-segura', 'orihuela-miguel-hernandez',
  'beniel', 'el-regueron', 'aguja-el-regueron',
]
const tramos = nodos.slice(1).map((nodo, i) => [linea, nodos[i], nodo].join(':'))
const entrada = 'lav-monforte-murcia:aguja-el-regueron:murcia-del-carmen'
const trenes = ['01460', '01463', '14123', '14202', '35604', '35623']

test('las dos paradas de Elx pertenecen a la línea convencional de Alicante', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/elx-parc')
  await page.getByRole('button', { name: '← Toda la línea' }).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(tramos.length)
  for (const id of nodos) await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeVisible()
  await page.goto('/tramo/' + tramos[4])
  await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
  const lista = page.getByTestId('lista-servicios')
  await expect(lista.locator('li')).toHaveCount(trenes.length)
  for (const numero of trenes) await expect(lista).toContainText(numero)
})

test('los caminos por Elx y por Monforte solo comparten el último tramo de la entrada a Murcia', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [desde, hasta] of [['alicante-terminal', 'murcia-del-carmen'], ['murcia-del-carmen', 'alicante-terminal']]) {
    const rutas = findRoutes(grafo, desde, hasta)
    const elx = rutas.find((r) => r.segment_ids.includes(tramos[4]))
    const monforte = rutas.find((r) => r.node_ids.includes('elche-av'))
    const camino = [...tramos, entrada]
    expect(elx?.segment_ids).toEqual(desde === 'alicante-terminal' ? camino : camino.reverse())
    expect(monforte?.segment_ids.filter((id) => camino.includes(id))).toEqual([entrada])
  }
})

test('los trenes de Cartagena invierten en Murcia sin duplicarse al cortar el túnel de Elx @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta la API de horarios')
  for (const id of [tramos[4], tramos[9], entrada, 'lav-monforte-murcia:orihuela-miguel-hernandez:beniel']) {
    const r = await request.get('/api/segments/' + id + '/services?date=' + fecha)
    expect(r.ok()).toBe(true)
    const s = await r.json() as SegmentServicesOut
    const numeros = s.passes.map((p) => p.service.train_number).sort()
    if (tramos.includes(id)) expect(numeros).toEqual(trenes)
    else if (id === entrada) {
      expect(numeros.filter((n) => trenes.includes(n))).toEqual(trenes)
      const dosPasos = s.passes.filter((p) => p.later_passes?.length)
      expect(dosPasos.map((p) => p.service.train_number).sort()).toEqual(trenes.filter((n) => n !== '14123'))
      for (const p of dosPasos) {
        expect(p.later_passes).toHaveLength(1)
        expect(p.later_passes?.[0].km_increasing).toBe(!p.km_increasing)
      }
    } else expect(numeros.filter((n) => trenes.includes(n))).toEqual([])
  }
  const cierre = await request.post('/api/simulations/closure', {
    data: { segment_id: tramos[4], date: fecha, start: '00:00', end: '23:59' },
  })
  expect(cierre.ok()).toBe(true)
  const resultado = await cierre.json() as ClosureResult
  expect(resultado.items.map((t) => t.service.train_number).sort()).toEqual(trenes)
})
