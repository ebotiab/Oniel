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
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(19)
  for (const nombre of ['Grijota', 'Becerril', 'Paredes de Nava', 'Cisneros', 'Villada', 'Grajal', 'Sahagún', 'El Burgo Ranero', 'Santas Martas', 'Palanquinos']) {
    await expect(esquema).toContainText(nombre)
  }
  for (const [desde, hasta] of [['palencia', 'leon'], ['leon', 'palencia']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const rutas = page.getByTestId('recorrido')
    await expect(rutas).toHaveCount(3)
    await expect(rutas.first()).toContainText('cambiador de Vilecha')
    await expect(rutas.first()).toContainText('114,7 km')
    await expect(rutas.first()).not.toContainText('Sahagún')
    await expect(rutas.nth(1)).toContainText('114,7 km')
    await expect(rutas.nth(1)).toContainText('Por la alta velocidad')
    await expect(rutas.nth(2)).toContainText('122,2 km')
    await expect(rutas.nth(2)).toContainText('Sahagún')
    const detalle = page.getByTestId('mas-detalle')
    await detalle.locator('summary').click()
    await expect(detalle).toContainText('2 más que no se enseñan')
    await expect(detalle).not.toContainText('más largos, que no se enseñan')
  }
})

test('el cierre en Sahagún deja libre la línea de alta velocidad y viceversa', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const [inicio, fin] of [['palencia', 'leon'], ['leon', 'palencia']]) {
    const rutas = findRoutes(grafo, inicio, fin)
    const [vilecha, rapida, dosCambios, convencional, clasificacion] = rutas
    expect(rutas.map(r => r.length_km)).toEqual([114.7, 114.7, 114.7, 122.2, 122.2])
    expect(vilecha.node_ids).toContain('cambiador-vilecha')
    expect(clasificacion.node_ids).toContain('cambiador-clasificacion')
    expect(dosCambios.node_ids).toEqual(expect.arrayContaining(['cambiador-vilecha', 'cambiador-clasificacion']))
    expect(rapida.segment_ids).toHaveLength(6)
    expect(rapida.segment_ids.every(id => id.startsWith('lav-valladolid-leon:'))).toBe(true)
    expect(convencional.segment_ids).toHaveLength(19)
    expect(convencional.segment_ids).toContain(sahagun)
    expect(convencional.segment_ids.every(id => id.startsWith('palencia-leon:'))).toBe(true)
    for (const tramo of [sahagun, 'lav-valladolid-leon:palencia:bif-las-barreras']) {
      const cierre = findRoutes(grafo, inicio, fin, { closures: [tramo], speeds: [], links: [] })
      const libres = rutas.filter((r) => !r.segment_ids.includes(tramo))
      expect(cierre.map(r => r.segment_ids)).toEqual(libres.map(r => r.segment_ids))
      expect(cierre.some((r) => r.segment_ids.includes(sahagun))).toBe(tramo !== sahagun)
    }
  }
})

test('ocho trenes en Sahagún el 18 de diciembre, incluidos los dos de Asturias @api', async ({ request }) => {
  test.skip(estatico, 'Consulta los horarios y simula un cierre')
  const numeros = ['12100', '12101', '18002', '18003', '18005', '18006', '18214', '18215']
  for (const tramo of ['palencia-leon:palencia:salida-palencia', sahagun, 'palencia-leon:entrada-vilecha:aguja-iberica-vilecha']) {
    const respuesta = await request.get('/api/segments/' + tramo + '/services?date=' + fecha)
    expect(respuesta.ok()).toBe(true)
    const { passes } = await respuesta.json() as SegmentServicesOut
    expect(passes.map(x => x.service.train_number).sort()).toEqual(numeros)
    expect(passes.filter(x => x.km_increasing)).toHaveLength(4)
  }
  // En el andén se suman los trenes de Quintana y los que han pasado por Vilecha.
  const anden = await request.get('/api/segments/palencia-leon:entrada-leon:leon/services?date=' + fecha)
  expect(anden.ok()).toBe(true)
  const accesos = (await anden.json() as SegmentServicesOut).passes
  expect(accesos).toHaveLength(25)
  expect(accesos.map((p) => p.service.train_number)).toEqual(expect.arrayContaining(numeros))
  const respuesta = await request.post('/api/simulations/closure', {
    data: { segment_id: sahagun, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(respuesta.ok()).toBe(true)
  const cierre = await respuesta.json() as ClosureResult
  expect(cierre.items.map(x => x.service.train_number).sort()).toEqual(numeros)
})

test('el corte del acceso ibérico de Palencia no permite volver por la misma aguja', () => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  const tramo = 'venta-de-banos-palencia:aguja-villalobon:palencia-arroyo-de-villalobon'
  for (const [inicio, fin] of [['alicante-terminal', 'santander'], ['santander', 'alicante-terminal']]) {
    expect(findRoutes(grafo, inicio, fin).length).toBeGreaterThan(0)
    const sil = 'monforte-ourense:canaval:areas'
    const rodeos = findRoutes(grafo, inicio, fin, { closures: [tramo], speeds: [], links: [] })
    expect(rodeos[0].length_km).toBe(1571.7)
    const lugo = 'monforte-lugo-coruna:guitiriz:teixeiro'
    for (const ruta of rodeos) {
      expect(ruta.segment_ids.includes(sil)).not.toBe(ruta.segment_ids.includes(lugo))
      expect(ruta.segment_ids).not.toContain(tramo)
    }
    const porLugo = findRoutes(grafo, inicio, fin, { closures: [tramo, sil], speeds: [], links: [] })
    expect(porLugo[0].length_km).toBe(1862.1)
    expect(porLugo[0].reverse_node_ids).toContain('a-coruna')
    for (const ruta of porLugo) {
      expect(ruta.segment_ids).toContain(lugo)
      expect(ruta.segment_ids).not.toContain(sil)
      expect(ruta.segment_ids).not.toContain(tramo)
    }
    expect(findRoutes(grafo, inicio, fin, { closures: [tramo, sil, lugo], speeds: [], links: [] })).toEqual([])
  }
})
