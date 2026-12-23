import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const fecha = '2026-12-18'
const linea = 'alicante-elx-murcia'
const aguja = 'aguja-alicante-iberica'
const comun = 'valencia-xativa-alicante:' + aguja + ':alicante-terminal'
const nodos = [
  'alicante-terminal', aguja, 'bif-alacant', 'sant-gabriel', 'torrellano', 'elx-parc', 'elx-carrus',
  'crevillent', 'san-isidro-albatera-catral', 'callosa-de-segura', 'orihuela-miguel-hernandez',
  'beniel', 'el-regueron', 'aguja-el-regueron',
]
const tramos = nodos.slice(1).map((nodo, i) => i === 0 ? comun : [linea, nodos[i], nodo].join(':'))
const entrada = 'lav-monforte-murcia:aguja-el-regueron:murcia-del-carmen'
const trenes = ['01460', '01463', '14123', '14202', '35604', '35623']

test('las dos paradas de Elx pertenecen a la línea convencional de Alicante', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T11:00:00+01:00'))
  await page.goto('/nodo/elx-parc')
  await page.getByRole('button', { name: '← Toda la línea' }).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(tramos.length)
  for (const id of nodos) await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeVisible()
  await page.goto('/tramo/' + tramos[5])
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
    const elx = rutas.find((r) => r.segment_ids.includes(tramos[5]))
    const monforte = rutas.find((r) => r.node_ids.includes('elche-av'))
    const camino = [...tramos, entrada]
    expect(elx?.segment_ids).toEqual(desde === 'alicante-terminal' ? camino : camino.reverse())
    expect(monforte?.segment_ids.filter((id) => camino.includes(id))).toEqual([entrada])
  }
})

test('los trenes de Cartagena invierten en Murcia sin duplicarse al cortar el túnel de Elx @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta la API de horarios')
  for (const id of [tramos[5], tramos[10], entrada, 'lav-monforte-murcia:orihuela-miguel-hernandez:beniel']) {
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
    data: { segment_id: tramos[5], date: fecha, start: '00:00', end: '23:59' },
  })
  expect(cierre.ok()).toBe(true)
  const resultado = await cierre.json() as ClosureResult
  expect(resultado.items.map((t) => t.service.train_number).sort()).toEqual(trenes)
})

test('la 336 y la 330 usan la misma aguja en los dos sentidos', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  expect(indice.segment_features.features.filter((f) => f.id === comun)).toHaveLength(1)
  for (const [desde, hasta] of [['universidad-de-alicante', 'sant-gabriel'], ['sant-gabriel', 'universidad-de-alicante']]) {
    const rutas = findRoutes(grafo, desde, hasta)
    const paso = rutas.find((r) => r.node_ids.includes('alicante-terminal'))
    const haciaElx = desde === 'universidad-de-alicante'
    const camino = ['universidad-de-alicante', aguja, 'alicante-terminal', aguja, 'bif-alacant', 'sant-gabriel']
    expect(paso?.node_ids).toEqual(haciaElx ? camino : camino.reverse())
    const inicio = haciaElx ? 1 : 2
    expect(paso?.segment_ids.slice(inicio, inicio + 2)).toEqual([comun, comun])
    expect(paso?.reverse_node_ids).toEqual(['alicante-terminal'])
    expect(rutas.some((r) => r.node_ids.length === 4 && r.node_ids.includes(aguja))).toBe(false)
  }
})

test('los trenes por Elx visitan la vía de Alacant dos veces y solo se anuncian una @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta la API de horarios')
  for (const dia of [fecha, '2026-12-21', '2026-12-27']) {
    const respuesta = await request.get('/api/segments/' + comun + '/services?date=' + dia)
    expect(respuesta.ok()).toBe(true)
    const datos = await respuesta.json() as SegmentServicesOut
    const repetidos = datos.passes.filter((p) => p.later_passes?.length)
    const salidas = await request.get('/api/segments/' + tramos[1] + '/services?date=' + dia)
    expect(salidas.ok()).toBe(true)
    const otros = await salidas.json() as SegmentServicesOut
    const porElx = otros.passes.map((p) => p.service.train_number).sort()
    expect(porElx).toHaveLength(dia === '2026-12-27' ? 5 : 6)
    expect(repetidos.map((p) => p.service.train_number).sort()).toEqual(porElx)
    expect(datos.passes.filter((p) => trenes.includes(p.service.train_number))).toHaveLength(porElx.length)
    for (const p of repetidos) {
      expect(p.km_increasing).toBe(true)
      expect(p.later_passes).toHaveLength(1)
      expect(p.later_passes?.[0].km_increasing).toBe(false)
    }
  }
})
