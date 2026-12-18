import { expect, test } from '@playwright/test'

import type { SegmentServicesOut } from '../src/data/types.ts'

const linea = 'astorga-ponferrada'
const lazo = linea + ':branuelas:la-granja-de-san-vicente'

test('la 800 lleva de León a Ponferrada por Astorga y el lazo de Brañuelas en los dos sentidos', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Astorga, kilómetro 41,8/ })).toBeVisible()
  await expect(esquema.getByRole('button', { name: /^Tramo Brañuelas – La Granja, 11,6 km, vía única/ })).toBeVisible()
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(13)
  await expect(esquema).toContainText('Ponferrada')

  await page.goto('/tramo/' + lazo)
  await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
  await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
  for (const [desde, hasta] of [['leon', 'ponferrada'], ['ponferrada', 'leon']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toHaveCount(2)
    await expect(recorridos).toContainText(['128,4 km', '128,4 km'])
    await expect(recorridos).toContainText(['Por Quintana-Raneros', 'Por Quintana-Raneros y la alta velocidad'])
  }
})

test('los trenes que pasan por Quintana siguen hasta Ponferrada sin duplicar las ramas de Galicia @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se necesita el horario de la API')
  const segmentos = [
    'enlace-quintana-raneros:bif-leon:quintana-raneros',
    linea + ':quintana-raneros:villavante',
    lazo,
    linea + ':la-granja-de-san-vicente:torre-del-bierzo',
    linea + ':san-miguel-de-las-duenas:ponferrada',
  ]
  for (const id of segmentos) {
    const consulta = await request.get('/api/segments/' + id + '/services?date=2026-12-18')
    expect(consulta.ok()).toBeTruthy()
    const { passes } = await consulta.json() as SegmentServicesOut
    expect(passes.filter(p => p.km_increasing).map(p => p.service.train_number).sort()).toEqual([
      '00622', '04179', '12601', '12603', '12613', '37179', '37722',
    ])
    expect(passes.filter(p => !p.km_increasing).map(p => p.service.train_number).sort()).toEqual([
      '00621', '04088', '12600', '12604', '37088', '37621',
    ])
  }
})
