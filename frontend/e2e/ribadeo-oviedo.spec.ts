import { expect, test } from '@playwright/test'

const acceso = 'oviedo-trubia:aguja-trubia:trubia'

test('Pravia enlaza la costa con el Nalón y en Castropol hay dos paradas distintas', async ({ page }) => {
  await page.goto('/nodo/pravia')
  await expect(page.getByTestId('detalle-nodo')).toContainText('Por las agujas del lado de Santianes')
  await expect(page.getByTestId('detalle-nodo')).toContainText('sin invertir la marcha')
  const lineas = page.getByTestId('nodo-lineas')
  await expect(lineas.getByTestId('nodo-linea-pravia-trubia')).toBeVisible()
  await lineas.getByTestId('nodo-linea-ribadeo-pravia').click()
  await expect(page).toHaveURL('/linea/ribadeo-pravia')
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(35)
  for (const parada of ['ribadeo', 'castropol', 'las-campas-de-castropol', 'cudillero', 'pravia']) {
    await expect(esquema.getByTestId('esquema-nodo-' + parada)).toBeVisible()
  }
})

test('el camino por la costa entre Ferrol y Oviedo invierte la marcha en Trubia en ambos sentidos', async ({ page }) => {
  for (const [desde, hasta] of [['ferrol', 'oviedo'], ['oviedo', 'ferrol']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const costa = page.getByTestId('recorrido').first()
    await expect(costa).toContainText('309,3 km')
    await expect(costa.getByTestId('recorrido-inversion')).toHaveCount(1)
    await expect(costa.getByTestId('recorrido-inversion')).toContainText('Trubia')
  }
})

test('cuatro regionales y ocho pasos distintos en el acceso al andén de Trubia @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta la edición del 18 de diciembre en la API.')
  await page.clock.setFixedTime(new Date('2026-12-18T12:00:00'))
  await page.goto('/tramo/' + acceso)
  const trenes = page.getByTestId('lista-servicios').locator('li')
  await expect(trenes).toHaveCount(4)
  for (const [n, llegada, salida] of [
    ['71830', '07:40', '07:45'], ['71832', '14:38', '14:43'],
    ['71811', '15:15', '15:20'], ['71813', '22:39', '22:44'],
  ]) {
    const pasos = trenes.filter({ hasText: n }).getByTestId('intervalo-de-paso')
    await expect(pasos).toHaveCount(2)
    await expect(pasos.first()).toContainText(llegada)
    await expect(pasos.first()).toContainText('Aguja de Trubia → Trubia')
    await expect(pasos.last()).toContainText(salida)
    await expect(pasos.last()).toContainText('Trubia → Aguja de Trubia')
  }
})

test('en Navidad solo dos regionales llegan a Trubia y el cierre cuenta cada tren una vez @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'La simulación fechada se consulta en la API.')
  await page.goto('/tramo/' + acceso + '/cierre/2026-12-25/00:00-23:59')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado).toContainText('2 trenes afectados de 2')
  await expect(resultado).toContainText('71813')
  await expect(resultado).toContainText('71832')
  await expect(resultado).not.toContainText(/71811|71830/)
})
