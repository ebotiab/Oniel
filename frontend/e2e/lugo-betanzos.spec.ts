import { expect, test } from '@playwright/test'

const lugo = 'monforte-lugo-coruna'

test('de Monforte de Lemos a A Coruña y a Santiago por el interior de Galicia', async ({ page }) => {
  await page.goto('/linea/' + lugo)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(28)
  // En pantallas estrechas la etiqueta de este punto se repliega. Se mantiene su botón en la vía.
  await expect(esquema.getByRole('button', { name: /^Oural, kilómetro 25,3/ })).toBeVisible()
  await expect(esquema.getByRole('button', { name: /^Tramo Oural – Sarria, 9,8 km/ })).toBeVisible()
  for (const nombre of ['Monforte de Lemos', 'Sarria', 'Lugo', 'Betanzos-Infesta', 'A Coruña']) {
    await expect(esquema).toContainText(nombre)
  }
  for (const [origen, destino] of [['lugo', 'santiago'], ['santiago', 'lugo']]) {
    await page.goto('/recorridos/' + origen + '/' + destino)
    const primero = page.getByTestId('recorrido').first()
    await expect(primero).toContainText('179,1 km')
    await expect(primero).toContainText('Invierte la marcha en A Coruña.')
  }
})

test('los regionales de Ferrol pasan sin parar entre Betanzos y A Coruña y no llegan a Guitiriz @api', async ({ page, request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Contraste con el calendario de la API')
  const dia = '2026-12-18'
  const borde = lugo + ':betanzos-infesta:cecebre'
  for (const [tramo, cantidad] of [['sarria:pedrelo-celtigos', 12], ['guitiriz:teixeiro', 4], ['betanzos-infesta:cecebre', 14]] as const) {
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
