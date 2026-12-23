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
  expect(red.lines.find((l) => l.id === entrada)?.observed_passes_only).toBe(true)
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
  const acreditados = paso(tramo).passes.filter((p) => p.service.itinerary?.source_id)
  expect(paso(acceso).passes.map((p) => p.service.id).sort()).toEqual(acreditados.map((p) => p.service.id).sort())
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
  await expect(detalle).toContainText('El 19 también llegaron por esta vía el 15032, el 17050, el 17056 y el 18096')
  await expect(detalle.getByText('Este último pasó después de medianoche', { exact: false })).toBeVisible()
  await expect(detalle).toContainText('El 21, el 18093 salió de Sants hacia L’Hospitalet')
  await expect(detalle).toContainText('el 18096, que pasó a las 00:04 del día 22')
  await page.goto('/tramo/' + acceso)
  const ficha = page.getByTestId('detalle-tramo')
  await expect(ficha.getByRole('heading', { name: /Trenes que lo recorren/ })).toContainText('con paso acreditado')
  if (!paso(acceso).passes.length) await expect(ficha.getByTestId('tramo-sin-trenes')).toContainText('Ningún tren tiene un paso acreditado')
})

test('el comparador mantiene los horarios sin atribuir el acceso de los trenes pendientes', async ({ page }) => {
  for (const [a, b] of [[sant, sants], [sants, sant]]) {
    await page.goto('/recorridos/' + a + '/' + b)
    const fichas = page.getByTestId('recorrido')
    await expect(fichas.first().getByTestId('recorrido-trenes')).toBeVisible()
    const porDentro = fichas.filter({ hasText: 'Acceso a Barcelona-Sants desde L’Hospitalet' })
    await expect(porDentro).toHaveCount(1)
    if (cobertura.reference_date === '2026-12-18' || cobertura.reference_date === '2026-12-21') {
      await expect(page.getByTestId('recorridos-resumen')).toContainText('4 trenes directos')
      if (a === sant) {
        await expect(page.getByTestId('itinerario-pendiente')).toHaveCount(0)
        for (const n of ['15032', '17050', '17056', '18096']) await expect(porDentro).toContainText(n)
      } else if (cobertura.reference_date === '2026-12-21') {
        await expect(page.getByTestId('itinerario-pendiente')).toHaveCount(3)
        await expect(porDentro).toContainText('18093')
      } else {
        await expect(page.getByTestId('itinerario-pendiente')).toHaveCount(4)
        await expect(porDentro).toContainText('Ningún tren con paso acreditado')
      }
    }
    if (cobertura.reference_date === '2026-12-28' || cobertura.reference_date === '2027-01-15') {
      const n = (a === sant ? 37 : 36) + Number(cobertura.reference_date === '2026-12-28')
      await expect(page.getByTestId('recorridos-resumen')).toContainText(n + ' trenes directos')
      await expect(page.getByTestId('itinerario-pendiente')).toHaveCount(0)
    }
  }
})

test('la API separa los 56 viajes del plan y los veintisiete pasos comprobados por la 276 @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Requiere las consultas por fecha de la API.')
  const confirmados: Record<string, string[]> = {
    '15': ['17050', '18096'],
    '16': ['15032', '17050', '17056', '18096'],
    '17': ['17050', '17056', '18096'],
    '18': ['15032', '17050', '17056', '18096'],
    '19': ['15032', '17050', '17056', '18096'],
    '20': ['15032', '17050', '17056', '18093', '18096'],
    '21': ['15032', '17050', '17056', '18093', '18096'],
  }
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
    expect(final.passes.map((p) => p.service.train_number).sort()).toEqual(confirmados[dia] ?? [])
    for (const p of final.passes) {
      expect(p.km_increasing).toBe(p.service.train_number !== '18093')
      expect(p.service.itinerary?.source_id).toBe('renfe-276-' + dia + '-' + p.service.train_number)
    }
    for (const p of interior.passes) {
      const numero = p.service.train_number
      expect(p.service.itinerary).toEqual({ line_id: entrada, source_id: confirmados[dia]?.includes(numero) ? 'renfe-276-' + dia + '-' + numero : null })
    }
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
      if (ayer.length) {
        expect(ayer[0].exit).toBe('00:01')
        expect(ayer[0].service.itinerary?.source_id).toBe('renfe-276-' + (Number(dia) - 1) + '-18096')
      }
    }
  }
})
