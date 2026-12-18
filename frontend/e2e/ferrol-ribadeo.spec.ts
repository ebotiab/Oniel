import { expect, test } from '@playwright/test'

const costa = 'ferrol-ribadeo'
const cruce = '/tramo/' + costa + ':o-barqueiro:o-vicedo'

test('Ferrol da acceso a dos anchos y la línea de la costa distingue las dos paradas de Viveiro', async ({ page }) => {
  await page.goto('/nodo/ferrol')
  const lineas = page.getByTestId('nodo-lineas')
  await expect(lineas.getByTestId('nodo-linea-betanzos-ferrol')).toBeVisible()
  await lineas.getByTestId('nodo-linea-' + costa).click()
  await expect(page).toHaveURL('/linea/' + costa)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(51)
  for (const parada of ['ferrol', 'ortigueira', 'viveiro', 'viveiro-apeadero', 'ribadeo']) {
    await expect(esquema.getByTestId('esquema-nodo-' + parada)).toBeVisible()
  }
})

test('el corte anunciado para enero deja visibles la previsión de Adif y el aviso sobre el horario de Renfe', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2027-01-12T12:00:00'))
  await page.goto(cruce)
  const aviso = page.getByTestId('interrupcion')
  await expect(aviso).toContainText('Ortigueira y Ribadeo')
  await expect(aviso).toContainText('11 de enero de 2027')
  await expect(aviso).toContainText('5 de abril de 2027')
  await expect(aviso).toContainText('El horario de Renfe aún incluye trenes')
  await expect(aviso.getByRole('link', { name: /Adif/ })).toHaveAttribute('href', /20261125_adif_2027_rtc#page=78$/)
  // La lista sigue referida al 18 de diciembre. El aviso del servicio se
  // comprueba para la fecha de enero en la simulación con la API.
  await expect(page.getByTestId('nota-horario')).toHaveCount(0)
})

test('los ocho regionales del 18 de diciembre cruzan el Sor y ninguno continúa por la 804 @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Los pasos se consultan en la API.')
  await page.clock.setFixedTime(new Date('2026-12-18T12:00:00'))
  await page.goto(cruce)
  await expect(page.getByTestId('interrupcion')).toHaveCount(0)
  const lista = page.getByTestId('lista-servicios')
  await expect(lista.locator('li')).toHaveCount(8)
  for (const n of ['71800', '71801', '71802', '71803', '71811', '71813', '71830', '71832']) {
    await expect(lista).toContainText(n)
  }
  await page.goto('/nodo/viveiro')
  const destinos = page.getByTestId('lista-destinos')
  await expect(destinos).toContainText('A Cuqueira')
  const mas = page.getByTestId('destinos-ver-todos')
  if (await mas.isVisible()) await mas.click()
  for (const nombre of ['Ferrol', 'Ortigueira', 'Viveiro Apeadero', 'Burela', 'Ribadeo']) await expect(destinos).toContainText(nombre)
  await expect(destinos).not.toContainText(/Pontedeume|Betanzos-Infesta/)
})

test('la simulación del 12 de enero distingue el corte programado y el horario que sigue publicado @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Una simulación fechada se consulta en la API.')
  await page.goto(cruce + '/cierre/2027-01-12/00:00-23:59')
  await expect(page.getByTestId('sim-resultado-interrumpido')).toContainText('Corte programado')
  await expect(page.getByTestId('sim-resultado')).toContainText('71800')
})
