import { expect, test } from '@playwright/test'

const enlace = 'enlace-conxo:bif-conxo:bif-rio-sar'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('El cierre de Conxo distingue los pasos pendientes de un horario parcial @api', async ({ page }) => {
  test.skip(estatico, 'La simulación necesita la API.')
  const panel = page.getByTestId('sim-resultado')
  const aviso = panel.getByTestId('sim-pasos-acreditados')
  const horario = panel.getByTestId('horario-parcial')

  await page.goto(`/tramo/${enlace}/cierre/2027-01-15/13:30-19:00`)
  await expect(aviso).toContainText('No hay pasos acreditados')
  await expect(aviso).toContainText('15/01/2027')
  await expect(aviso).toContainText('no se puede determinar cuántos trenes')
  await expect(horario).toHaveCount(0)
  await expect(panel).not.toContainText('0 trenes afectados')
  await expect(panel.locator('.contadores')).toHaveCount(0)
  await expect(panel).toContainText('Santiago')

  await page.goto(`/tramo/${enlace}/cierre/2026-12-11/13:30-19:00`)
  await expect(aviso).toContainText('solo incluye los trenes cuyo paso por este tramo está acreditado')
  await expect(horario).toHaveCount(0)
  await expect(panel).toContainText('2 trenes afectados de 2')
  await expect(panel).toContainText('AVE 04384')
  await expect(panel).toContainText('AVE 04515')

  await page.goto(`/tramo/${enlace}/cierre/2026-12-14/13:30-19:00`)
  await expect(horario).toContainText('Horario parcial de Renfe Viajeros')
  await expect(aviso).toHaveCount(0)
  await expect(panel).not.toContainText('0 trenes afectados')
})
