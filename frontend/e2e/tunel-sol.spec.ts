import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const atocha = 'madrid-puerta-de-atocha'
const chamartin = 'madrid-chamartin'
const sol = 'enlace-tunel-sol'
const recoletos = 'enlace-atocha-chamartin'
const paso = 'paso-nuevos-ministerios-sol'
const sur = [sol, atocha, paso].join(':')
const norte = [sol, paso, chamartin].join(':')
const paseo = [recoletos, atocha, 'madrid-recoletos'].join(':')
const date = '2026-12-28'

test('un corte en cada túnel deja libre el otro en ambos sentidos', () => {
  const indice = JSON.parse(readFileSync(new URL('../public/data/index.json', import.meta.url), 'utf-8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [inicio, fin] of [[atocha, chamartin], [chamartin, atocha]]) {
    const rutas = findRoutes(grafo, inicio, fin)
    expect(rutas.map(r => r.line_ids)).toEqual([[recoletos], [sol]])
    expect(rutas[1].segment_ids).toEqual(inicio === atocha ? [sur, norte] : [norte, sur])
    for (const [corte, abierta] of [[sur, recoletos], [norte, recoletos], [paseo, sol]]) {
      const libres = findRoutes(grafo, inicio, fin, { closures: [corte], speeds: [], links: [] })
      expect(libres.map(r => r.line_ids)).toEqual([[abierta]])
    }
  }
})

test('los trenes de Sol se distinguen de los que paran en Recoletos en la instantánea y en la API @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Necesita la API local.')
  const leer = async (id: string, cantidad: number) => {
    const local = await request.get('/data/segments/' + id.replaceAll(':', '--') + '.json')
    const respuesta = await request.get('/api/segments/' + id + '/services', { params: { date } })
    expect(local.ok()).toBe(true)
    expect(respuesta.ok()).toBe(true)
    const tramo = await respuesta.json() as SegmentServicesOut
    expect(tramo.date).toBe(date)
    expect(tramo).toEqual(await local.json())
    expect(tramo.passes).toHaveLength(cantidad)
    expect(new Set(tramo.passes.map(p => p.service.id)).size).toBe(cantidad)
    return tramo.passes
  }
  const primero = await leer(sur, 28)
  const segundo = await leer(norte, 28)
  const otro = await leer(paseo, 11)
  const enSol = new Set(primero.map(p => p.service.id))
  expect(otro.some(p => enSol.has(p.service.id))).toBe(false)
  expect(otro.map(p => p.service.train_number)).toEqual(expect.arrayContaining(['17106', '17100']))
  expect(primero.map(p => p.service.train_number)).toEqual(expect.arrayContaining(['00190', '18041', '18030']))
  for (const p of primero) {
    const q = segundo.find(s => s.service.id === p.service.id)!
    expect(q.km_increasing).toBe(p.km_increasing)
    expect(p.km_increasing ? p.exit : p.enter).toBe(p.km_increasing ? q.enter : q.exit)
  }
  const cierre = await request.post('/api/simulations/closure', {
    data: { segment_id: sur, date, start: '08:53', end: '08:58' },
  })
  expect(cierre.ok()).toBe(true)
  const resultado = await cierre.json() as ClosureResult
  expect(resultado.items.filter(i => i.status !== 'no_afectado').map(i => i.service.train_number)).toEqual(['18041'])
})
