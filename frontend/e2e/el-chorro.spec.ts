import { expect, test } from '@playwright/test'

const linea = 'bobadilla-el-chorro-malaga'
const chorro = 'el-chorro-caminito-del-rey'
const malaga = 'malaga-maria-zambrano'

test('El Chorro y Álora enlazan Bobadilla con la entrada de superficie de Málaga', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(6)
  for (const punto of ['bobadilla', chorro, 'las-mellizas', 'alora', 'enlace-los-prados', 'acceso-malaga-superficie', malaga]) {
    await expect(esquema.getByTestId('esquema-nodo-' + punto)).toBeVisible()
  }
  await page.goto('/nodo/' + malaga)
  const lineas = page.getByTestId('nodo-lineas')
  await expect(lineas.getByTestId('nodo-linea-lav-cordoba-malaga')).toBeVisible()
  await lineas.getByTestId('nodo-linea-' + linea).click()
  await expect(page).toHaveURL('/linea/' + linea)
  await expect(esquema).toContainText('El Chorro-Caminito del Rey')
})

test('en El Chorro pasan doce regionales el viernes 18 y diez el lunes 21 @api', async ({ page, request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El detalle de los pasos se consulta en la API.')
  await page.goto('/tramo/' + linea + ':' + chorro + ':las-mellizas')
  const lista = page.getByTestId('lista-servicios')
  await expect(lista.locator('li')).toHaveCount(10)
  const viernes = await request.get('/api/segments/' + linea + ':' + chorro + ':las-mellizas/services?date=2026-12-18')
  expect(viernes.ok()).toBe(true)
  const { passes } = await viernes.json() as { passes: { service: { train_number: string } }[] }
  expect(passes).toHaveLength(12)
  expect(passes.map(p => p.service.train_number)).toEqual(expect.arrayContaining(['13901', '13910', '13911']))
  for (const tren of ['13901', '13910', '13911']) await expect(lista).toContainText(tren)
  await expect(lista).not.toContainText(/10303|10312|10403|10412|389[0-9]{2}/)
  const date = '2026-12-18'
  for (const [nodo, cantidad] of [[chorro, 9], ['las-mellizas', 4], ['alora', 6]] as const) {
    const respuesta = await request.get('/api/nodes/' + nodo + '/services', { params: { date } })
    expect(respuesta.ok()).toBe(true)
    const { calls } = await respuesta.json() as { calls: { train_number: string }[] }
    expect(calls).toHaveLength(cantidad)
    expect(calls.every(c => /^1390[02-9]$/.test(c.train_number))).toBe(true)
  }
  await page.goto('/nodo/' + chorro)
  const destinos = page.getByTestId('lista-destinos')
  await expect(destinos).toContainText('Málaga-María Zambrano')
  const mas = page.getByTestId('destinos-ver-todos')
  if (await mas.isVisible()) await mas.click()
  for (const sitio of ['Sevilla-Santa Justa', 'Las Mellizas', 'Álora', 'Bobadilla']) await expect(destinos).toContainText(sitio)
})
