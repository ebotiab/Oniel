import { expect, test } from '@playwright/test'

import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'

const tramo = 'villabona-aviles:nubledo:aviles'

test('la 144 se separa de la vía de Gijón en Villabona y pasa a vía única en Nubledo', async ({ page }) => {
  await page.goto('/linea/villabona-aviles')
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toContainText('Villabona de Asturias')
  await expect(esquema.getByRole('button', { name: /^Nubledo, kilómetro 10,5/ })).toBeVisible()
  await expect(esquema.getByRole('button', { name: /^Tramo Nubledo – Avilés, 6,9 km, vía única/ })).toBeVisible()
  await expect(esquema).toContainText('Avilés')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(4)
  await expect(esquema.locator('[data-trazo="via-unica"]')).toHaveCount(1)

  await page.goto('/tramo/' + tramo)
  await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
  await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
  for (const [desde, hasta] of [['oviedo', 'aviles'], ['aviles', 'oviedo']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const recorrido = page.getByTestId('recorrido')
    await expect(recorrido).toHaveCount(1)
    await expect(recorrido).toContainText('30,1 km')
  }
})

test('los trenes de Madrid se separan en Villabona y respetan las condiciones de venta @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se necesitan los horarios por día')
  async function numeros(id: string, fecha: string) {
    const consulta = await request.get('/api/segments/' + id + '/services?date=' + fecha)
    expect(consulta.ok()).toBeTruthy()
    const { passes } = await consulta.json() as SegmentServicesOut
    return passes.map(p => p.service.train_number).sort()
  }
  const viernes = '2026-12-18'
  const antes = await numeros('leon-oviedo-gijon:oviedo:villabona-de-asturias', viernes)
  const gijon = await numeros('leon-oviedo-gijon:villabona-de-asturias:calzada-de-asturias', viernes)
  const aviles = await numeros(tramo, viernes)
  expect(aviles).toEqual(['04091', '04170'])
  expect(antes).toEqual([...aviles, ...gijon].sort())
  expect(await numeros(tramo, '2026-12-19')).toEqual([])
  expect(await numeros(tramo, '2026-12-25')).toEqual(['04170', '04221'])

  // De camino a Madrid el tren para en Oviedo solo para recoger viajeros.
  const ficha = await request.get('/api/nodes/aviles/services?date=' + viernes)
  expect(ficha.ok()).toBeTruthy()
  const { destinations } = await ficha.json() as NodeServicesOut
  expect(destinations?.map(d => d.node_id).sort()).toEqual([
    'leon', 'madrid-chamartin', 'palencia', 'valladolid-campo-grande',
  ])
})
