import { expect, test } from '@playwright/test'

import { formatKm, formatLength } from '../src/app/state.ts'

const corto = 'pamplona-altsasu:altsasu-pueblo:bif-km-231-5'

test('La longitud se distingue del kilómetro de la línea y de su recuento entero', () => {
  for (const [km, texto] of [[0.034, '34 m'], [0.035, '35 m'], [0.146, '146 m'], [0.499, '499 m']] as const) {
    expect(formatLength(km)).toBe(texto)
    expect(formatLength(km, 'lista')).toBe(texto)
  }
  expect(formatLength(0.5)).toBe('0,5 km')
  expect(formatLength(0.5, 'lista')).toBe('1 km')
  expect(formatKm(0)).toBe('0,0')
  expect(formatKm(0.035)).toBe('0,035')
  expect(formatLength(1.045)).toBe('1,0 km')
  expect(formatLength(5.42, 'lista')).toBe('5 km')
  expect(formatKm(6772.1)).toBe('6.772,1')
})

test('Los 34 metros de Altsasu se pueden leer en el esquema, la ficha y el cierre', async ({ page }) => {
  await page.goto('/linea/pamplona-altsasu')
  const tramo = page.getByTestId('esquema').getByRole('button', { name: /Altsasu-Pueblo.*34 m/ })
  await expect(tramo).toBeVisible()
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  await tramo.getByText('34 m', { exact: true }).click()
  await expect(page).toHaveURL(new RegExp('/tramo/' + corto + '$'))
  const ficha = page.getByTestId('detalle-tramo')
  await expect(ficha.getByText('34 m', { exact: true })).toBeVisible()
  await ficha.getByTestId('mas-detalle').locator('summary').click()
  await expect(ficha.getByTestId('tramo-pk')).toHaveText('del 50,416 al 50,45')
  await page.goto(`/tramo/${corto}/cierre`)
  await expect(page.getByTestId('panel-simulacion')).toContainText('Cierre hipotético · 34 m')
  expect(await page.locator('html').evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true)
})

test('Los tres tramos cortos a la entrada de Salamanca se pueden pulsar por separado', async ({ page }) => {
  await page.goto('/linea/avila-salamanca')
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toBeVisible()
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  for (const metros of [180, 87, 481]) {
    const boton = esquema.getByRole('button', { name: new RegExp(', ' + metros + ' m') })
    await boton.getByText(metros + ' m', { exact: true }).click({ trial: true })
  }
  await esquema.getByText('87 m', { exact: true }).click()
  await expect(page.getByTestId('detalle-tramo').getByText('87 m', { exact: true })).toBeVisible()
})
