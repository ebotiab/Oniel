import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, LineDetailOut, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'
import { cobertura, indice } from './instantanea.ts'

const linea = 'sant-vicenc-vilafranca'
const entrada = 'hospitalet-sants'
const sant = 'sant-vicenc-de-calders'
const sants = 'barcelona-sants'
const hospi = 'l-hospitalet-de-llobregat'
const tramo = linea + ':martorell-central:castellbisbal'
const acceso = entrada + ':' + hospi + ':' + sants
const costa = 'tarragona-barcelona:' + sant + ':vilanova-i-la-geltru'
const numeros = ['15032', '15035', '17050', '17056', '17501', '17505', '18093', '18096']
const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL('../public/data/' + ruta + '.json', import.meta.url), 'utf8')) as T
const obras = cobertura.reference_date !== null && cobertura.reference_date >= '2026-12-15' && cobertura.reference_date <= '2026-12-21'
const paso = (id: string) => leer<SegmentServicesOut>('segments/' + id.replaceAll(':', '--'))

test('en ambos sentidos se distinguen la costa, la 240 y la entrada por la 276', () => {
  const red = composeNetwork(indice, {})
  const grafo = buildGraph(red)
  const via = leer<LineDetailOut>('lines/' + linea)
  expect(via.segments).toHaveLength(6)
  expect(via.nodes.filter((n) => n.kind === 'estacion').map((n) => n.id)).toEqual([sant])
  expect(via.nodes.find((n) => n.adif_code === '72204')?.id).toBe('vilafranca-del-penedes-convencional')
  expect(red.lines.find((l) => l.id === entrada)?.observed_passes_only).toBeFalsy()
  const ruta = [...via.segments.map((s) => s.id), acceso]
  for (const [a, b] of [[sant, sants], [sants, sant]]) {
    const alternativas = findRoutes(grafo, a, b, scenarioFromCode(''))
    expect(alternativas.some((r) => r.segment_ids.includes(costa))).toBe(true)
    const interior = alternativas.find((r) => r.segment_ids.includes(tramo))
    expect(interior?.segment_ids).toEqual(a === sant ? ruta : ruta.toReversed())
    const sinEntrada = findRoutes(grafo, a, b, scenarioFromCode('c~' + acceso))
    expect(sinEntrada.some((r) => r.segment_ids.includes(costa))).toBe(true)
    expect(sinEntrada.every((r) => !r.segment_ids.includes(tramo))).toBe(true)
  }
  const esperado = obras ? numeros : []
  for (const s of via.segments) {
    const pasos = paso(s.id).passes
    expect(pasos.map((p) => p.service.train_number).sort()).toEqual(esperado)
    expect(pasos.every((p) => p.kind === 'estimado' && p.basis.includes('km de referencia'))).toBe(true)
    expect(pasos.filter((p) => p.km_increasing)).toHaveLength(esperado.length / 2)
  }
  expect(paso(acceso).passes.map((p) => p.service.id).sort()).toEqual(paso(tramo).passes.map((p) => p.service.id).sort())
  for (const id of ['martorell-central', hospi]) {
    const punto = leer<NodeServicesOut>('nodes/' + id)
    expect(punto.calls).toEqual([])
    expect(punto.destinations).toEqual([])
  }
})

test('el esquema del interior ya no es una conexión a trazos y el acceso explica el recuento', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const id of [sant, 'vilafranca-del-penedes-convencional', 'martorell-central', hospi]) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeAttached()
  }
  await expect(esquema.getByTestId('esquema-nodo-vilanova-i-la-geltru')).toHaveCount(0)
  await page.goto('/linea/' + entrada)
  const detalle = page.getByTestId('mas-detalle')
  await detalle.locator('summary').click()
  await expect(detalle).toContainText('permiten situar 27 de los 56 viajes')
  await page.goto('/tramo/' + acceso)
  const ficha = page.getByTestId('detalle-tramo')
  await expect(ficha.getByRole('heading', { name: /Trenes que lo recorren/ })).not.toContainText('con paso acreditado')
})

test('el comparador reparte los trenes del desvío por el acceso de L’Hospitalet', async ({ page }) => {
  for (const [a, b] of [[sant, sants], [sants, sant]]) {
    await page.goto('/recorridos/' + a + '/' + b)
    const fichas = page.getByTestId('recorrido')
    await expect(fichas.first().getByTestId('recorrido-trenes')).toBeVisible()
    const porDentro = fichas.filter({ hasText: 'Acceso a Barcelona-Sants desde L’Hospitalet' })
    await expect(porDentro).toHaveCount(1)
    if (obras) {
      await expect(page.getByTestId('recorridos-resumen')).toContainText('4 trenes directos')
      await expect(page.getByTestId('itinerario-pendiente')).toHaveCount(0)
      const directos = paso(acceso).passes.filter((p) => p.km_increasing === (a === sant))
      for (const p of directos) await expect(porDentro).toContainText(p.service.train_number)
    }
    if (cobertura.reference_date === '2026-12-28' || cobertura.reference_date === '2027-01-15') {
      const n = (a === sant ? 37 : 36) + Number(cobertura.reference_date === '2026-12-28')
      await expect(page.getByTestId('recorridos-resumen')).toContainText(n + ' trenes directos')
      await expect(page.getByTestId('itinerario-pendiente')).toHaveCount(0)
    }
  }
})

test('los 56 viajes desviados por Vilafranca entran por la 276 en ambos sentidos @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Requiere las consultas por fecha de la API.')
  for (const dia of ['11', '15', '16', '17', '18', '19', '20', '21', '22']) {
    const date = '2026-12-' + dia
    const enObras = dia >= '15' && dia <= '21'
    const obtener = async (id: string) => {
      const respuesta = await request.get('/api/segments/' + id + '/services', { params: { date } })
      expect(respuesta.ok()).toBeTruthy()
      const detalle = await respuesta.json() as SegmentServicesOut
      expect(detalle.date).toBe(date)
      return detalle
    }
    const interior = await obtener(tramo)
    const final = await obtener(acceso)
    const porVilanova = await obtener(costa)
    expect(interior.passes.map((p) => p.service.train_number).sort()).toEqual(enObras ? numeros : [])
    expect(interior.passes.filter((p) => p.km_increasing)).toHaveLength(enObras ? 4 : 0)
    expect(final.passes.map((p) => p.service.id).sort()).toEqual(interior.passes.map((p) => p.service.id).sort())
    expect(final.passes.filter((p) => p.km_increasing)).toHaveLength(enObras ? 4 : 0)
    for (const p of [...final.passes, ...interior.passes]) expect(p.service.itinerary).toBeUndefined()
    expect(porVilanova.interruptions?.some((i) => i.id === 'regionales-castelldefels-2026-12-15')).toBe(enObras)
    expect(porVilanova.passes.length === 0).toBe(enObras)
    if (enObras || dia === '22') {
      // El 18096 entra a las 23:57 del día de salida y sale a las 00:01 del siguiente.
      const respuesta = await request.post('/api/simulations/closure', {
        data: { segment_id: acceso, date, start: '00:00', end: '23:59' },
      })
      expect(respuesta.ok()).toBe(true)
      const { items } = await respuesta.json() as ClosureResult
      const ayer = items.filter((p) => p.from_previous_day)
      const hoy = items.filter((p) => !p.from_previous_day)
      expect(ayer.map((p) => p.service.train_number)).toEqual(dia >= '16' && dia <= '22' ? ['18096'] : [])
      expect(hoy.map((p) => p.service.id).sort()).toEqual(final.passes.map((p) => p.service.id).sort())
      expect(items.every((p) => !p.from_next_day)).toBe(true)
      if (ayer.length) expect(ayer[0].exit).toBe('00:01')
    }
  }
})
