import { expect, test } from '@playwright/test'

const linea = 'ciudad-real-puertollano-merida'
const alcudia = linea + ':almadenejos-almaden:guadalmez-los-pedroches'
const cabeza = linea + ':cabeza-del-buey:almorchon'
const serena = linea + ':villanueva-de-la-serena:don-benito'

test('la 520 une Ciudad Real y Mérida por el valle de Alcudia y las Vegas Altas', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(22)
  for (const nombre of ['Brazatortas-Veredas', 'Cabeza del Buey', 'Villanueva de la Serena', 'Don Benito', 'Guareña']) {
    await expect(esquema).toContainText(nombre)
  }
  for (const punto of ['ciudad-real', 'puertollano', 'merida']) {
    await expect(esquema.getByTestId('esquema-nodo-' + punto)).toBeVisible()
  }
})

test('entre Ciudad Real y Puertollano se pueden comparar la vía ibérica y la de alta velocidad', async ({ page }) => {
  for (const [de, a] of [['ciudad-real', 'puertollano'], ['puertollano', 'ciudad-real']]) {
    await page.goto('/recorridos/' + de + '/' + a)
    const rutas = page.getByTestId('recorrido')
    await expect(rutas).toHaveCount(2)
    await expect(rutas.nth(0)).toContainText('Por la alta velocidad')
    await expect(rutas.nth(0)).toContainText('39,0 km')
    await expect(rutas.nth(1)).toContainText('Por la línea convencional')
    await expect(rutas.nth(1)).toContainText('39,4 km')
  }
})

test('los regionales cortos se suman en Cabeza del Buey y Villanueva de la Serena @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta el detalle de los pasos.')
  for (const [tramo, cantidad] of [[alcudia, 4], [cabeza, 6], [serena, 8]] as const) {
    await page.goto('/tramo/' + tramo)
    const lista = page.getByTestId('lista-servicios')
    await expect(lista.locator('li')).toHaveCount(cantidad)
    for (const tren of ['18330', '18331', '18770', '18777']) await expect(lista).toContainText(tren)
    if (tramo === alcudia) await expect(lista).not.toContainText(/17803|17806/)
    else await expect(lista).toContainText('17803')
    if (tramo === serena) await expect(lista).toContainText('17810')
    else await expect(lista).not.toContainText(/17801|17810/)
  }
})

test('el 17812 y el 17806 se alternan y se conservan las excepciones de Navidad @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El desglose por fecha necesita la API.')
  const largos = ['18330', '18331', '18770', '18777']
  for (const [date, intermedios, cortos] of [
    ['2026-12-18', ['17803', '17806'], ['17801', '17810']],
    ['2026-12-19', ['17803', '17812'], ['17801']],
    ['2026-12-25', ['17803'], []],
    ['2027-01-06', ['17803', '17812'], ['17810']],
    ['2027-01-24', ['17803', '17812'], ['17810']],
  ] as const) {
    for (const tramo of [alcudia, cabeza, serena]) {
      const respuesta = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
      expect(respuesta.ok()).toBe(true)
      const { passes } = await respuesta.json() as { passes: { service: { train_number: string }, km_increasing: boolean }[] }
      const esperados = [...largos, ...(tramo === alcudia ? [] : intermedios), ...(tramo === serena ? cortos : [])]
      expect(passes.map(p => p.service.train_number).sort()).toEqual(esperados.sort())
      for (const paso of passes) {
        expect(paso.km_increasing).toBe(['18330', '18770', '17806', '17810', '17812'].includes(paso.service.train_number))
      }
    }
  }
})
