import { expect, test } from '@playwright/test'
import type { ClosureResult, SegmentServicesOut } from '../src/data/types.ts'

const enlace = 'enlace-cambiador-majarabique'
const entrada = enlace + ':majarabique:cambiador-majarabique'
const centro = enlace + ':cambiador-majarabique:bif-san-jeronimo-cambiador'
const salida = enlace + ':bif-san-jeronimo-cambiador:aguja-los-naranjos'
const haciaSevilla = 'cordoba-sevilla-convencional:aguja-los-naranjos:bif-los-naranjos'
const alta = 'lav-madrid-sevilla:majarabique:sevilla-santa-justa'
const desdeSevilla = 'sevilla-huelva:bif-los-naranjos:bif-san-jeronimo'
const comun = 'sevilla-huelva:bif-san-jeronimo:bif-cartuja'
const cambiador = ['02074', '02075', '02124', '02135', '02164', '02175', '02375', '02494']
const date = '2026-12-21'

test('el esquema de Majarabique distingue el cambio de ancho de las dos bifurcaciones', async ({ page }) => {
  await page.goto('/linea/' + enlace)
  await expect(page.getByRole('heading', { name: 'Enlace del cambiador de Majarabique' })).toBeVisible()
  await expect(page.getByTestId('ficha-linea')).toContainText('1,7 km')
  const esquema = page.getByTestId('esquema')
  for (const id of ['majarabique', 'cambiador-majarabique', 'bif-san-jeronimo-cambiador', 'aguja-los-naranjos']) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeAttached()
  }
  await expect(esquema).toContainText('Cambiador de Majarabique')
  await expect(esquema).toContainText('Los Naranjos')
  await expect(esquema.getByText('Desvío a San Jerónimo', { exact: true })).toBeVisible()
})

test('los trenes de Cádiz y los de Huelva que paran en Sevilla toman la 442', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const [tramo, total] of [
    [entrada, 8], [centro, 8], [salida, 8], [haciaSevilla, 24], [alta, 68], [desdeSevilla, 10], [comun, 11],
  ] as const) {
    const r = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    const paso = await r.json() as SegmentServicesOut
    const numeros = paso.passes.map((p) => p.service.train_number)
    expect(numeros).toHaveLength(total)
    const ouigo = paso.passes.filter(p => p.service.operator_id === 'ouigo')
    expect(ouigo.map(p => p.service.train_number).sort()).toEqual(
      tramo === alta ? ['6412', '6415', '6507', '6536'] : [],
    )
    const haciaHuelva = [desdeSevilla, comun].includes(tramo)
    expect(numeros.filter((n) => cambiador.includes(n)).sort()).toEqual(
      tramo === alta ? [] : haciaHuelva ? ['02375', '02494'] : cambiador,
    )
    const directo = paso.passes.find((p) => p.service.train_number === '02384')
    if (tramo === comun) {
      expect(directo?.service.resolution).toBe('parcial')
      expect(directo?.basis).toContain('no está confirmado')
      expect(directo?.basis).not.toContain('Los Naranjos')
    } else {
      expect(directo).toBeUndefined()
    }
  }
})

test('el cierre del cambiador incluye los dos directos a Jerez y deja fuera el 02384', { tag: '@api' }, async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el cierre se contrasta con la API')
  const r = await request.post('/api/simulations/closure', {
    data: { segment_id: centro, date, start: '00:00', end: '23:59' },
  })
  expect(r.ok()).toBe(true)
  const cierre = await r.json() as ClosureResult
  expect(cierre.items.map((p) => p.service.train_number).sort()).toEqual(cambiador)
  await page.goto('/tramo/' + centro + '/cierre/' + date + '/00:00-23:59')
  const lista = page.getByTestId('sim-resultado')
  for (const id of ['02164', '02175', '02375', '02494']) await expect(lista).toContainText(id)
  await expect(lista).not.toContainText('02384')
})
