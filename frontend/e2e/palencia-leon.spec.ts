import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const sahagun = 'palencia-leon:sahagun:el-burgo-ranero'

test('de Palencia a León se puede ir por Sahagún en ambos sentidos', async ({ page }) => {
  await page.goto('/linea/palencia-leon')
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(18)
  for (const nombre of ['Grijota', 'Becerril', 'Paredes de Nava', 'Cisneros', 'Villada', 'Grajal', 'Sahagún', 'El Burgo Ranero', 'Santas Martas', 'Palanquinos']) {
    await expect(esquema).toContainText(nombre)
  }
  for (const [desde, hasta] of [['palencia', 'leon'], ['leon', 'palencia']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const rutas = page.getByTestId('recorrido')
    await expect(rutas).toHaveCount(2)
    await expect(rutas.first()).toContainText('114,7 km')
    await expect(rutas.first()).not.toContainText('Sahagún')
    await expect(rutas.nth(1)).toContainText('122,2 km')
    await expect(rutas.nth(1)).toContainText('Sahagún')
  }
})

test('el cierre en Sahagún deja libre la línea de alta velocidad y viceversa', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [inicio, fin] of [['palencia', 'leon'], ['leon', 'palencia']]) {
    const rutas = findRoutes(grafo, inicio, fin)
    const [rapida, convencional] = rutas
    expect(rutas.map(r => r.length_km)).toEqual([114.7, 122.2])
    expect(rapida.segment_ids).toHaveLength(4)
    expect(convencional.segment_ids).toHaveLength(18)
    expect(convencional.segment_ids).toContain(sahagun)
    expect(convencional.segment_ids.every(id => id.startsWith('palencia-leon:'))).toBe(true)
    for (const [cortada, libre] of [[rapida, convencional], [convencional, rapida]]) {
      const cierre = findRoutes(grafo, inicio, fin, { closures: [cortada.segment_ids[1]], speeds: [], links: [] })
      expect(cierre.map(r => r.segment_ids)).toEqual([libre.segment_ids])
    }
  }
})

test('ocho trenes en Sahagún el 18 de diciembre, incluidos los dos de Asturias @api', async ({ request }) => {
  test.skip(estatico, 'Consulta los horarios y simula un cierre')
  const numeros = ['12100', '12101', '18002', '18003', '18005', '18006', '18214', '18215']
  for (const tramo of ['palencia-leon:palencia:salida-palencia', sahagun, 'palencia-leon:entrada-leon:leon']) {
    const respuesta = await request.get('/api/segments/' + tramo + '/services?date=' + fecha)
    expect(respuesta.ok()).toBe(true)
    const { passes } = await respuesta.json() as SegmentServicesOut
    expect(passes.map(x => x.service.train_number).sort()).toEqual(numeros)
    expect(passes.filter(x => x.km_increasing)).toHaveLength(4)
  }
  const respuesta = await request.post('/api/simulations/closure', {
    data: { segment_id: sahagun, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(respuesta.ok()).toBe(true)
  const cierre = await respuesta.json() as ClosureResult
  expect(cierre.items.map(x => x.service.train_number).sort()).toEqual(numeros)
})
