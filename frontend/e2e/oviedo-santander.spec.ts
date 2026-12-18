import { expect, test } from '@playwright/test'

const linea = 'oviedo-llanes-santander'

test('la línea de Llanes enlaza en Santander y usa Torrelavega-Centro', async ({ page }) => {
  await page.goto('/nodo/santander')
  await page.getByTestId('nodo-linea-' + linea).click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(53)
  for (const id of ['oviedo', 'el-berron', 'llanes', 'unquera', 'torrelavega-centro', 'santander']) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeVisible()
  }
  await expect(esquema.getByTestId('esquema-nodo-torrelavega')).toHaveCount(0)
})

test('el camino de Oviedo a Santander pasa por Llanes en ambos sentidos', async ({ page }) => {
  for (const [desde, hasta] of [['oviedo', 'santander'], ['santander', 'oviedo']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const costa = page.getByTestId('recorrido').first()
    await expect(costa).toContainText('215,1 km')
    await expect(costa.getByTestId('recorrido-inversion')).toHaveCount(0)
  }
})

test('en La Corredoria circulan ocho regionales y solo paran cuatro @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se contrasta el horario del viernes con la API.')
  await page.clock.setFixedTime(new Date('2026-12-18T12:00:00'))
  await page.goto('/tramo/' + linea + ':oviedo:la-corredoria')
  const trenes = page.getByTestId('lista-servicios').locator('li')
  await expect(trenes).toHaveCount(8)
  await page.goto('/nodo/la-corredoria')
  const destinos = page.getByTestId('lista-destinos')
  const paradas = page.locator('ol.lista-servicios > li')
  await expect(paradas).toHaveCount(4)
  for (const numero of ['71820', '71821', '71822', '71823']) {
    await expect(paradas.filter({ hasText: numero })).toHaveCount(1)
  }
  await expect(destinos).toBeVisible()
  if (await page.getByTestId('destinos-ver-todos').isVisible()) {
    await page.getByTestId('destinos-ver-todos').click()
  }
  // En sentido Oviedo la parada es solo de bajada.
  await expect(destinos).not.toContainText('Oviedo')
  await expect(destinos).toContainText('Arriondas')
  await expect(destinos).toContainText('Llanes')
  await expect(destinos).not.toContainText('Santander')
})

test('un cierre entre Asturias y Cantabria en Navidad afecta solo a los dos pasantes @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'La simulación depende del día.')
  await page.goto('/tramo/' + linea + ':colombres:unquera/cierre/2026-12-25/00:00-23:59')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado).toContainText('2 trenes afectados de 2')
  await expect(resultado).toContainText('71833')
  await expect(resultado).toContainText('71852')
  await expect(resultado).not.toContainText(/71823|71831|71850/)
})
