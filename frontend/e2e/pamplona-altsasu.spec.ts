import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { compararRecorridos, trenesDelRecorrido, trenesDirectos } from '../src/app/recorridos.ts'
import { composeNetwork } from '../src/data/network.ts'
import type { NodeServicesOut, Route, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'
import { indice } from './instantanea.ts'
import { abrirLinea } from './navegar.ts'

const linea = 'pamplona-altsasu'
const enlace = 'enlace-altsasu-vitoria'
const aguja = 'bif-km-231-5'
const comun = `${linea}:pamplona:uharte-arakil`
const norte = `${linea}:${aguja}:altsasu`
const sur = `${enlace}:${aguja}:bif-altsasu`
const red = composeNetwork(indice, {})
const grafo = buildGraph(red)
const controles = [
  ['pamplona', 'altsasu', norte, '00530', '00533'],
  ['pamplona', 'san-sebastian-donostia', norte, '00530', '00533'],
  ['pamplona', 'vitoria-gasteiz', sur, '00622', '00621'],
  ['zaragoza-delicias', 'miranda-de-ebro', sur, '18021', '18029'],
] as const
const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(`../public/data/${ruta}.json`, import.meta.url), 'utf8')) as T
const ficha = (id: string) => leer<SegmentServicesOut>(`segments/${id.replaceAll(':', '--')}`)
const llamadas = (id: string) => leer<NodeServicesOut>(`nodes/${id}`).calls

test('el mapa y el esquema muestran las estaciones y los dos accesos cargados', async ({ page }) => {
  expect(red.connections.map((c) => c.id)).not.toContain('conv-pamplona-altsasu')
  expect(red.connections.map((c) => c.id)).not.toContain('conv-bif-altsasu-pamplona')
  expect(red.segments.filter((s) => s.id === comun)).toHaveLength(1)

  await page.goto('/')
  await abrirLinea(page, linea)
  await expect(page.locator('.maplibregl-canvas')).toBeVisible()
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toContainText('Pamplona/Iruña')
  await expect(esquema).toContainText('Uharte-Arakil')
  await expect(esquema).toContainText('Etxarri-Aranatz')
  await expect(esquema).toContainText('Altsasu-Pueblo')
  await esquema.getByTestId('esquema-nodo-altsasu-pueblo').getByText('Altsasu-Pueblo', { exact: true }).click()
  await expect(page.getByTestId('detalle-nodo').getByRole('heading', { name: 'Altsasu-Pueblo' })).toBeVisible()
  await page.goto(`/linea/${linea}`)
  await esquema.getByTestId('esquema-nodo-altsasu').getByText('Altsasu', { exact: true }).click()
  await expect(page.getByTestId('detalle-nodo').getByRole('heading', { name: 'Altsasu', exact: true })).toBeVisible()
  await page.goto(`/linea/${enlace}`)
  await expect(esquema).toContainText('Bif. de Altsasu')
})

test('el comparador asigna los directos a su brazo en ambos sentidos', () => {
  for (const [origen, destino, brazo, ida, vuelta] of controles) {
    for (const [from, to, numero] of [[origen, destino, ida], [destino, origen, vuelta]] as const) {
      const directos = trenesDirectos(llamadas(from), llamadas(to))
      const { recorridos } = compararRecorridos(grafo, red, from, to, new Map())
      const ruta = recorridos.find((r) => r.route.segment_ids.includes(brazo))
      expect(ruta, `${from} → ${to}`).toBeDefined()
      if (!ruta) continue
      expect(ruta.route.segment_ids.filter((id) => id === comun)).toHaveLength(1)
      expect(ruta.route.reverse_node_ids).toHaveLength(0)
      const pasos = new Map(ruta.tramosClave.map((id) => [id, new Set(ficha(id).passes.map((p) => p.service.id))]))
      expect(trenesDelRecorrido(ruta, directos, pasos).map((t) => t.train_number)).toContain(numero)
    }
  }
})

for (const [origen, destino, brazo] of controles.slice(0, 3)) {
  for (const [from, to] of [[origen, destino], [destino, origen]] as const) {
    test(`API e instantánea de ${from} a ${to} con y sin cierres @api`, async ({ request }) => {
      test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Necesita la API local.')
      test.setTimeout(120_000)
      for (const cerrado of ['', comun, norte, sur]) {
        const scenario = cerrado ? `c~${cerrado}` : ''
        const maxChanges = 5
        const esperados = findRoutes(grafo, from, to, scenarioFromCode(scenario), maxChanges)
        const response = await request.get('/api/routes', { params: { from, to, scenario, max_changes: maxChanges } })
        expect(response.ok()).toBeTruthy()
        const { routes } = await response.json() as { routes: Route[] }
        const resumir = (r: Route) => [r.length_km, r.segment_ids, r.reverse_node_ids]
        expect(routes.map(resumir)).toEqual(esperados.map(resumir))
        if (cerrado === comun || cerrado === brazo) {
          expect(routes[0]?.segment_ids).not.toContain(brazo)
        } else {
          expect(routes[0]?.segment_ids).toContain(brazo)
        }
      }
    })
  }
}

test('las fichas conservan las ofertas y las paradas del plan antes y después del cambio de horario @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Necesita la API local.')
  const numeros = (f: SegmentServicesOut) => f.passes.map((p) => p.service.train_number).sort()
  for (const date of ['2026-11-20', '2026-12-11', '2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15']) {
    const irun = date >= '2026-12-18'
    for (const [id, total] of [[comun, 14], [norte, 2], [sur, 12]] as const) {
      const response = await request.get(`/api/segments/${id}/services`, { params: { date } })
      expect(response.ok()).toBeTruthy()
      const servicios = await response.json() as SegmentServicesOut
      expect(numeros(servicios)).toHaveLength(total)
      expect(numeros(servicios)).toEqual(numeros(ficha(id)))
    }
    for (const [id, trenes] of [
      ['uharte-arakil', [['18021', '15:54'], ['18029', '16:11']]],
      ['etxarri-aranatz', [['18021', '16:03'], ['18029', '15:59']]],
      ['altsasu-pueblo', [['18021', '16:10'], ['18029', '15:53']]],
      ['altsasu', [['00530', '19:23'], ['00533', irun ? '08:23' : '08:20']]],
    ] as const) {
      const response = await request.get(`/api/nodes/${id}/services`, { params: { date } })
      expect(response.ok()).toBeTruthy()
      const { calls } = await response.json() as NodeServicesOut
      for (const [numero, llegada] of trenes) {
        const publicada = calls.find((c) => c.train_number === numero)
        expect(publicada?.arrival).toBe(llegada)
        const actual = llamadas(id).find((c) => c.train_number === numero)
        expect(actual).toBeDefined()
        if (date === '2026-12-28') {
          expect(publicada).toEqual(actual)
        } else if (date === '2026-12-21') {
          const viaje = numero === '00530' || numero === '00533'
            ? `${numero}12026-12-19+${numero}22026-12-19`
            : numero + '12026-12-18'
          expect(publicada).toEqual({ ...actual, service_id: viaje })
        } else if (date === '2026-12-18') {
          const viaje = numero === '00530' || numero === '00533'
            ? `${numero}12026-12-18+${numero}22026-12-18`
            : numero + '12026-12-17'
          expect(publicada).toEqual({ ...actual, service_id: viaje })
        } else if (irun) {
          const viaje = numero === '00530' || numero === '00533'
            ? `${numero}12027-01-01+${numero}22027-01-01`
            : numero + '12027-01-01'
          expect(publicada).toEqual({ ...actual, service_id: viaje })
        } else if (numero === '00533') {
          expect(publicada).toEqual({ ...actual, service_id: '0053312026-11-17+0053322026-11-17', origin_name: 'San Sebastián-Donostia', arrival: '08:20', departure: '08:21' })
        } else if (numero === '00530') {
          expect(publicada).toEqual({ ...actual, service_id: '0053012026-11-17+0053022026-11-17', destination_name: 'San Sebastián-Donostia' })
        } else {
          expect(publicada).toEqual({ ...actual, service_id: numero + '12026-11-16' })
        }
      }
      expect(calls.map((c) => c.train_number)).not.toContain('00622')
      expect(calls.map((c) => c.train_number)).not.toContain('00621')
    }
  }
})

test('Pamplona comparte la parada de la 710 y Altsasu distingue los andenes de la 100', () => {
  const contorno = (id: string) => {
    const tramo = indice.segment_features.features.find(f => f.id === id)
    if (tramo?.geometry.type !== 'LineString') throw new Error(id)
    return tramo.geometry.coordinates
  }
  const estacion = contorno('castejon-pamplona:tafalla:pamplona').at(-1)
  expect(estacion).toEqual([-1.661553, 42.825099])
  expect(contorno(comun)[0]).toEqual(estacion)
  expect(contorno(norte).at(-1)).toEqual([-2.181223, 42.895554])
  const donostia = contorno('vitoria-irun:altsasu:brinkola')[0]
  expect(contorno('vitoria-irun:bif-altsasu:altsasu').at(-1)).toEqual(donostia)
  expect(donostia).not.toEqual(contorno(norte).at(-1))
})
