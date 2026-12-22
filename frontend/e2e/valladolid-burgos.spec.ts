import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const valladolid = 'valladolid-campo-grande'
const burgos = 'burgos-rosa-manzano'
const ramal = 'ramal-magaz:bif-villamuriel-de-cerrato:magaz'
const acceso = 'venta-de-banos-palencia:palencia-arroyo-de-villalobon:palencia'
const sentido = ['18010', '18012', '18014', '18061', '18063', '18065']

test('el mapa enlaza la vía de Burgos con las dos entradas de Palencia', async ({ page }) => {
  await page.goto('/linea/valladolid-burgos')
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(12)
  for (const nombre of ['Valladolid Universidad', 'Dueñas', 'Venta de Baños', 'Magaz', 'Quintana del Puente', 'Villaquirán']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/recorridos/' + valladolid + '/' + burgos)
  const rutas = page.getByTestId('recorrido')
  await expect(rutas).toHaveCount(3)
  await expect(rutas.first()).toContainText('124,7 km')
  await expect(rutas.nth(1)).toContainText('124,8 km')
  await expect(rutas.nth(2)).toContainText('139,8 km')
  await expect(rutas.nth(2)).toContainText('Palencia')
})

test('la inversión se hace en Palencia y no se puede acortar si se cierra la entrada', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [inicio, fin] of [[valladolid, burgos], [burgos, valladolid]]) {
    const rutas = findRoutes(grafo, inicio, fin)
    expect(rutas.map(r => r.length_km)).toEqual([124.7, 124.8, 139.8, 142.1, 142.4, 151])
    expect(rutas.slice(0, 3).map(r => r.reverse_node_ids)).toEqual([[], [], ['palencia']])
    expect(rutas.slice(3).every(r => r.node_ids.includes('cambiador-villamuriel') && r.reverse_node_ids.includes('palencia'))).toBe(true)
    expect(rutas[2].node_ids.filter(n => n === 'aguja-villalobon')).toHaveLength(2)
    expect(rutas[2].segment_ids.filter(n => n === acceso)).toHaveLength(2)
    expect(rutas[2].segment_ids).toContain(ramal)
    expect(rutas[1].segment_ids).not.toContain(ramal)
    const cierre = findRoutes(grafo, inicio, fin, { closures: [acceso], speeds: [], links: [] })
    expect(cierre.map(r => r.length_km)).toEqual([124.7, 124.8])
  }
})

test('cada tren por Magaz recorre dos veces la entrada de Palencia y cuenta una vez en el cierre @api', async ({ request }) => {
  test.skip(estatico, 'Consulta los horarios y simula un cierre')
  const pasos = async (tramo: string) => {
    const respuesta = await request.get('/api/segments/' + tramo + '/services?date=' + fecha)
    expect(respuesta.ok()).toBe(true)
    return ((await respuesta.json()) as SegmentServicesOut).passes
  }
  const entrada = await pasos(acceso)
  expect(entrada).toHaveLength(53)
  const doble = entrada.filter(x => x.later_passes?.length)
  expect(doble.map(x => x.service.train_number).sort()).toEqual(sentido)
  for (const x of doble) {
    expect(x.later_passes).toHaveLength(1)
    expect(x.km_increasing).toBe(true)
    expect(x.later_passes?.[0].km_increasing).toBe(false)
  }
  expect((await pasos(ramal)).map(x => x.service.train_number).sort()).toEqual(sentido)
  const directo = await pasos('valladolid-burgos:venta-de-banos:magaz')
  expect(directo.map(x => x.service.train_number).sort()).toEqual(['00631', '00632', '18009', '37631', '37632'])
  const respuesta = await request.post('/api/simulations/closure', {
    data: { segment_id: ramal, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(respuesta.ok()).toBe(true)
  const cierre = await respuesta.json() as ClosureResult
  expect(cierre.items.map(x => x.service.train_number).sort()).toEqual(sentido)
})

test('el mapa conserva el punto de parada de la 100 en ambos lados de Valladolid', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const contorno = (id: string) => {
    const tramo = indice.segment_features.features.find(f => f.id === id)
    if (tramo?.geometry.type !== 'LineString') throw new Error(id)
    return tramo.geometry.coordinates
  }
  const desdeViana = contorno('madrid-avila-valladolid:viana:valladolid-campo-grande')
  const aUniversidad = contorno('valladolid-burgos:valladolid-campo-grande:valladolid-universidad')
  expect(desdeViana.at(-1)).toEqual([-4.726861, 41.641874])
  expect(aUniversidad[0]).toEqual(desdeViana.at(-1))
})
