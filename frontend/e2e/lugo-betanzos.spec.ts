import { expect, test } from '@playwright/test'

const lugo = 'monforte-lugo-coruna'

test('de Monforte de Lemos a A Coruña y a Santiago por el interior de Galicia', async ({ page }) => {
  await page.goto('/linea/' + lugo)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(29)
  // En pantallas estrechas la etiqueta de este punto se repliega. Se mantiene su botón en la vía.
  await expect(esquema.getByRole('button', { name: /^Oural, kilómetro 25,3/ })).toBeVisible()
  await expect(esquema.getByRole('button', { name: /^Tramo Oural – Sarria, 9,8 km/ })).toBeVisible()
  for (const nombre of ['Monforte de Lemos', 'Sarria', 'Lugo', 'Betanzos-Infesta', 'A Coruña']) {
    await expect(esquema).toContainText(nombre)
  }
  for (const [origen, destino] of [['lugo', 'santiago'], ['santiago', 'lugo']]) {
    await page.goto('/recorridos/' + origen + '/' + destino)
    const primero = page.getByTestId('recorrido').first()
    await expect(primero).toContainText('179,2 km')
    await expect(primero).toContainText('Invierte la marcha en A Coruña.')
  }
})

test('los regionales de Ferrol pasan sin parar entre Betanzos y A Coruña y no llegan a Guitiriz @api', async ({ page, request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Contraste con el calendario de la API')
  const dia = '2026-12-18'
  const borde = lugo + ':betanzos-infesta:aguja-betanzos'
  for (const [tramo, cantidad] of [['sarria:pedrelo-celtigos', 12], ['guitiriz:teixeiro', 4], ['betanzos-infesta:aguja-betanzos', 14]] as const) {
    const r = await request.get('/api/segments/' + lugo + ':' + tramo + '/services', { params: { date: dia } })
    expect(r.ok()).toBe(true)
    const { passes } = await r.json() as { passes: { service: { train_number: string } }[] }
    const numeros = passes.map(p => p.service.train_number)
    expect(numeros).toHaveLength(cantidad)
    expect(numeros).toEqual(expect.arrayContaining(['12641', '12642', '12644', '12646']))
    for (const n of ['12689', '12692']) expect(numeros.includes(n)).toBe(tramo.startsWith('betanzos'))
  }
  await page.goto('/tramo/' + borde + '/cierre/' + dia + '/00:00-23:59')
  const cierre = page.getByTestId('sim-resultado')
  await expect(cierre).toContainText('12689')
  await expect(cierre).toContainText('12692')
})

test('la línea de Ferrol parte de la aguja y cambia de sentido para ir a A Coruña', async ({ page }) => {
  await page.goto('/linea/betanzos-ferrol')
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(10)
  for (const n of ['Betanzos-Cidade', 'Miño', 'Pontedeume', 'Neda', 'Ferrol']) {
    await expect(esquema).toContainText(n)
  }
  await expect(esquema.getByRole('button', { name: /^Franza, kilómetro/ })).toBeVisible()
  for (const [origen, destino] of [['ferrol', 'a-coruna'], ['a-coruna', 'ferrol']]) {
    await page.goto('/recorridos/' + origen + '/' + destino)
    const primero = page.getByTestId('recorrido').first()
    await expect(primero).toContainText('68,6 km')
    await expect(primero).toContainText('Invierte la marcha en Betanzos-Infesta.')
  }
})

test('el 12692 sigue hacia Ferrol después de medianoche sin duplicar el servicio @api', async ({ page }) => {
  await page.goto('/nodo/ferrol')
  const destinos = page.getByTestId('lista-destinos')
  await expect(destinos).toContainText('A Coruña')
  await expect(destinos).toContainText('Betanzos-Cidade')
  await expect(destinos).not.toContainText('Franza')
  await expect(destinos).not.toContainText('Lugo')
  await page.goto('/tramo/betanzos-ferrol:neda:ferrol/cierre/2026-12-19/00:05-00:14')
  const cierre = page.getByTestId('sim-resultado')
  if (process.env.ONIEL_E2E_STATIC) {
    const panel = page.getByTestId('panel-simulacion')
    await expect(panel.getByRole('alert')).toContainText('La simulación necesita el servidor de Oniel')
    await expect(cierre).toHaveCount(0)
    return
  }
  await expect(cierre).toContainText('12692')
  await expect(cierre).not.toContainText('12689')
})
