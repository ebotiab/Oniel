import { expect, test } from '@playwright/test'

const linea = 'santander-bilbao-concordia'

test('las dos salidas métricas y la de Palencia comparten ficha de Santander', async ({ page }) => {
  await page.goto('/nodo/santander')
  for (const id of ['oviedo-llanes-santander', 'palencia-santander', linea]) {
    await expect(page.getByTestId('nodo-linea-' + id)).toBeVisible()
  }
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(38)
  for (const id of ['santander', 'orejo', 'marron', 'karrantza', 'aranguren', 'bilbao-la-concordia']) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeVisible()
  }
  await expect(esquema.getByTestId('esquema-nodo-bilbao-abando')).toHaveCount(0)
})

test('se llega a La Concordia desde Santander por Aranguren en ambos sentidos', async ({ page }) => {
  for (const [desde, hasta] of [['bilbao-la-concordia', 'santander'], ['santander', 'bilbao-la-concordia']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const ruta = page.getByTestId('recorrido').first()
    await expect(ruta).toContainText('118,2 km')
    await expect(ruta.getByTestId('recorrido-inversion')).toHaveCount(0)
  }
})

test('en Güeñes pasa la línea de León y solo se detiene un regional @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se contrastan las paradas con los pasos de trenes.')
  await page.clock.setFixedTime(new Date('2026-12-18T12:00:00'))
  await page.goto('/tramo/' + linea + ':aranguren:guenes')
  const trenes = page.getByTestId('lista-servicios').locator('li')
  await expect(trenes).toHaveCount(8)
  for (const numero of ['71876', '71891']) {
    await expect(trenes.filter({ hasText: numero })).toHaveCount(1)
  }
  await page.goto('/nodo/guenes')
  const paradas = page.locator('ol.lista-servicios > li')
  await expect(paradas).toHaveCount(1)
  await expect(paradas).toContainText('71876')
})

test('en Nochebuena los dos regionales cortos no atraviesan el valle del Asón @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El cierre necesita el horario de la fecha elegida.')
  await page.goto('/tramo/' + linea + ':marron:udalla/cierre/2026-12-24/00:00-23:59')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado).toContainText('4 trenes afectados de 4')
  for (const numero of ['71851', '71853', '71870', '71872']) {
    await expect(resultado).toContainText(numero)
  }
  await expect(resultado).not.toContainText(/71855|71874|71876|71891/)
})
