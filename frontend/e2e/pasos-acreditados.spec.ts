import { expect, test } from '@playwright/test'

const enlace = 'enlace-conxo:bif-conxo:bif-rio-sar'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('El cierre de Conxo cuenta los dos trenes y distingue un horario parcial @api', async ({ page }) => {
  test.skip(estatico, 'La simulación necesita la API.')
  const panel = page.getByTestId('sim-resultado')
  const aviso = panel.getByTestId('sim-pasos-acreditados')
  const horario = panel.getByTestId('horario-parcial')

  for (const fecha of ['2026-12-11', '2027-01-15']) {
    await page.goto(`/tramo/${enlace}/cierre/${fecha}/13:30-19:00`)
    await expect(panel).toContainText('2 trenes afectados de 2')
    await expect(panel).toContainText('AVE 04384')
    await expect(panel).toContainText('AVE 04515')
    await expect(aviso).toHaveCount(0)
    await expect(horario).toHaveCount(0)
  }

  await page.goto(`/tramo/${enlace}/cierre/2026-12-14/13:30-19:00`)
  await expect(horario).toContainText('Horario parcial de Renfe Viajeros')
  await expect(aviso).toHaveCount(0)
  await expect(panel).not.toContainText('0 trenes afectados')
})
