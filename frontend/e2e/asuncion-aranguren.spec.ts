import { expect, test } from '@playwright/test'

const linea = 'asuncion-aranguren'
const leon = 'la-asuncion-universidad'
const bilbao = 'bilbao-la-concordia'

test('los dos anchos de Mataporquera y la salida por la línea de La Robla', async ({ page }) => {
  await page.goto('/nodo/mataporquera')
  await expect(page.getByTestId('nodo-linea-palencia-santander')).toBeVisible()
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(50)
  for (const id of [leon, 'cistierna', 'guardo', 'mataporquera', 'balmaseda', 'aranguren-apeadero', 'aranguren']) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeVisible()
  }
  await expect(esquema.getByTestId('esquema-nodo-leon')).toHaveCount(0)
})

test('en ambos sentidos el viaje por Mataporquera y Aranguren llega hasta La Concordia', async ({ page }) => {
  for (const [desde, hasta] of [[leon, bilbao], [bilbao, leon]]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const ruta = page.getByTestId('recorrido').first()
    await expect(ruta).toContainText('332,6 km')
    await expect(ruta.getByTestId('recorrido-inversion')).toHaveCount(0)
  }
})

test('por Colegio pasan dos regionales y solo para el de León @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se contrasta el sentido con el horario de Renfe.')
  await page.clock.setFixedTime(new Date('2026-12-18T12:00:00'))
  await page.goto('/tramo/' + linea + ':ibarra:colegio-zalla')
  const trenes = page.getByTestId('lista-servicios').locator('li')
  await expect(trenes).toHaveCount(2)
  for (const numero of ['71876', '71891']) {
    await expect(trenes.filter({ hasText: numero })).toHaveCount(1)
  }
  await page.goto('/nodo/colegio-zalla')
  const paradas = page.locator('ol.lista-servicios > li')
  await expect(paradas).toHaveCount(1)
  await expect(paradas).toContainText('71876')
})

test('en Navidad la vía métrica en Mataporquera conserva los dos regionales @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El cierre necesita el horario de la fecha elegida.')
  await page.goto('/tramo/' + linea + ':cillamayor:mataporquera/cierre/2026-12-25/00:00-23:59')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado).toContainText('2 trenes afectados de 2')
  await expect(resultado).toContainText('71876')
  await expect(resultado).toContainText('71891')
})
