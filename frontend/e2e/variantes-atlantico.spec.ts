import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

test('el grafo ofrece las cuatro combinaciones por Padrón y Portela en ambos sentidos', () => {
  const index = JSON.parse(readFileSync(new URL('../public/data/index.json', import.meta.url), 'utf-8')) as NetworkIndexOut
  const graph = buildGraph(composeNetwork(index, {}))
  for (const [from, to] of [['santiago', 'vigo-urzaiz'], ['vigo-urzaiz', 'santiago']] as const) {
    const rutas = findRoutes(graph, from, to)
    expect(rutas.map(r => r.length_km)).toEqual([93.8, 94, 95.7, 95.9])
    expect(rutas.map(r => ['angueira-vilagarcia', 'faxil-san-amaro'].map(id => r.line_ids.includes(id)))).toEqual([
      [false, false], [false, true], [true, false], [true, true],
    ])
  }
})

test('los apeaderos de Padrón, Portela y Cesantes tienen su propia línea', async ({ page }) => {
  for (const [id, total, nombres] of [
    ['angueira-vilagarcia', 5, ['Padrón', 'Pontecesures', 'Catoira', 'Vilagarcía de Arousa']],
    ['faxil-san-amaro', 2, ['Faxil', 'Portela', 'San Amaro']],
    ['arcade-redondela', 6, ['Cesantes', 'Redondela-Picota', 'Aguja de entrada a Redondela']],
  ] as const) {
    await page.goto('/linea/' + id)
    const esquema = page.getByTestId('esquema')
    await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(total)
    for (const nombre of nombres) await expect(esquema).toContainText(nombre)
  }
})

test('entre Santiago y Vigo-Urzáiz se distinguen las combinaciones de Padrón y Portela', async ({ page }) => {
  await page.goto('/recorridos/santiago/vigo-urzaiz')
  const opciones = page.getByTestId('recorrido')
  await expect(opciones).toHaveCount(3)
  const longitudes = [/93,8 km/, /94(,0)? km/, /95,7 km/]
  for (const [i, km] of longitudes.entries()) await expect(opciones.nth(i)).toContainText(km)
  const detalle = page.getByTestId('mas-detalle')
  await detalle.locator('summary').click()
  await expect(detalle).toContainText('uno más, más largo, que no se enseña')
})

test('los trenes de Portela dejan libre la directa y el 12484 pasa por Cesantes @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Requiere consultar cada fecha con la API')
  const fecha = '2026-12-18'
  const trenes = async (tramo: string, date = fecha) => {
    const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    const { passes } = await res.json() as { passes: { service: { train_number: string }, later_passes?: unknown[] }[] }
    expect(passes.every(p => !p.later_passes?.length)).toBe(true)
    return passes.map(p => p.service.train_number).sort()
  }
  const portela = await trenes('faxil-san-amaro:bif-faxil:portela')
  expect(portela).toEqual(['12441', '12488'])
  const directa = await trenes('eje-atlantico:bif-faxil:bif-san-amaro')
  expect(directa).toHaveLength(49)
  for (const n of portela) expect(directa).not.toContain(n)
  expect(await trenes('angueira-vilagarcia:padron:pontecesures')).toHaveLength(20)
  const cesantes = 'arcade-redondela:bif-arcade:cesantes'
  const compartida = 'ourense-vigo-guixar:aguja-redondela:redondela'
  expect(await trenes(cesantes)).toContain('12484')
  expect(await trenes(cesantes)).toEqual(await trenes(compartida))
  expect(await trenes(cesantes, '2027-01-11')).toHaveLength(13)
  expect(await trenes(cesantes, '2027-01-12')).toEqual([])
})
