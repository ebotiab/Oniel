import { expect, test } from '@playwright/test'
import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'

const referencias = [
  { id: 'orduna', codigo: '13100', nombre: 'Orduña' },
  { id: 'el-barrial-centro-comercial-pozuelo', codigo: '10010', nombre: 'El Barrial-Centro Comercial Pozuelo' },
  { id: 'majadahonda', codigo: '10007', nombre: 'Majadahonda' },
]
const acceso = 'enlace-principe-pio-pinar:'
const tramos = ['pozuelo:el-barrial-centro-comercial-pozuelo', 'el-barrial-centro-comercial-pozuelo:majadahonda', 'majadahonda:las-rozas'].map(
  (tramo) => acceso + tramo,
)

test('el buscador distingue las referencias de paso de las estaciones atendidas', async ({ page }) => {
  await page.goto('/')
  for (const { id, codigo, nombre } of referencias) {
    const lupa = page.getByTestId('buscador-abrir')
    if (await lupa.isVisible()) await lupa.click()
    await page.getByRole('combobox', { name: 'Buscar una estación o una línea' }).fill(codigo)
    const opcion = page.getByRole('option').filter({ hasText: nombre })
    await expect(opcion).toHaveCount(1)
    await expect(opcion).toContainText('Punto de referencia')
    await opcion.click()
    await expect(page).toHaveURL(new RegExp('/nodo/' + id + '$'))
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: nombre, exact: true })).toBeVisible()
    await expect(ficha).toContainText('Punto de referencia')
    await expect(ficha).toContainText('solo paran trenes de Cercanías')
    await expect(ficha.getByTestId('recorridos-desde-aqui')).toHaveCount(0)
    await expect(ficha.getByTestId('lista-destinos')).toHaveCount(0)
    await expect(ficha.locator('ol.lista-servicios')).toHaveCount(0)
  }
})

test('el cierre entre Pozuelo y Las Rozas agrupa los tres tramos físicos', async ({ page }) => {
  await page.goto('/tramo/' + tramos[1] + '/cierre')
  const cierre = page.getByTestId('cierre-estaciones')
  await expect(cierre.getByRole('link', { name: 'Pozuelo', exact: true })).toHaveAttribute('href', '/nodo/pozuelo')
  await expect(cierre.getByRole('link', { name: 'Las Rozas', exact: true })).toHaveAttribute('href', '/nodo/las-rozas')
  await expect(cierre.getByRole('link', { name: /Barrial|Majadahonda/ })).toHaveCount(0)
})

test('la API mantiene los puntos sin servicios propios y las tres entradas al cierre @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Necesita la API local.')
  if (!cobertura.reference_date) throw new Error('Falta la fecha de referencia del visor')
  const params = { date: cobertura.reference_date }
  for (const { id, codigo } of referencias) {
    const resp = await request.get('/api/nodes/' + id + '/services', { params })
    expect(resp.ok()).toBe(true)
    const ficha = await resp.json() as NodeServicesOut
    expect(ficha.node).toMatchObject({ id, kind: 'referencia', adif_code: codigo })
    expect(ficha.calls).toEqual([])
    expect(ficha.destinations).toEqual([])
  }
  for (const id of tramos) {
    const resp = await request.get('/api/segments/' + id + '/services', { params })
    expect(resp.ok()).toBe(true)
    const ficha = await resp.json() as SegmentServicesOut
    expect(ficha.segment.station_closure).toMatchObject({ from_id: 'pozuelo', to_id: 'las-rozas', segment_ids: tramos })
  }
})
