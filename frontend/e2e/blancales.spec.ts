import { expect, test } from '@playwright/test'
import { cobertura } from './instantanea.ts'
import { abrirLinea } from './navegar.ts'

const enlace = 'enlace-blancales-yeles'
const tramo = enlace + ':bif-blancales:bif-yeles'

test('los AVE entre Valencia y Sevilla cambian de línea al sur de Madrid', async ({ page }) => {
  await page.goto('/')
  await page.getByTestId('lista-lineas').waitFor({ state: 'attached' })
  const panel = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await panel.isVisible()) await panel.click()
  await abrirLinea(page, enlace)
  await expect(page.getByRole('heading', { name: 'Enlace de Blancales a Yeles' })).toBeVisible()
  await expect(page.getByTestId('esquema-nodo-bif-blancales')).toBeAttached()
  await expect(page.getByTestId('esquema-nodo-bif-yeles')).toBeAttached()
  await page.goto('/tramo/' + tramo)
  await expect(page.getByTestId('detalle-tramo')).toBeVisible()
  if (await panel.isVisible()) await panel.click()
  await expect(page.getByTestId('tramo-tipo')).toHaveText('Alta velocidad')
  await expect(page.getByTestId('detalle-tramo')).toContainText('160 km/h')
  if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
    const pasos = page.getByTestId('trenes-renfe').locator('li')
    await expect(pasos.locator('strong')).toHaveText(['AVE 03982', 'AVE 03981'])
    await expect(pasos.locator('.hora')).toHaveText(['10:54', '19:09'])
  }
})

test('la comparación entre Cuenca y Ciudad Real encuentra el enlace en los dos sentidos', async ({ page }) => {
  const cuenca = 'cuenca-fernando-zobel'
  const ciudadReal = 'ciudad-real'
  for (const par of [[cuenca, ciudadReal], [ciudadReal, cuenca]]) {
    await page.goto('/recorridos/' + par.join('/'))
    const ruta = page.getByTestId('recorrido').first()
    await expect(ruta).toContainText('296,9 km')
    if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
      await expect(ruta.getByTestId('recorrido-trenes')).toContainText('1 tren directo')
    }
    await expect(ruta).not.toContainText('Torrejón de Velasco')
    await expect(ruta).not.toContainText('Atocha')
  }
})
