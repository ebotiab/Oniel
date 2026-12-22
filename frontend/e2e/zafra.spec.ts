import { expect, test } from '@playwright/test'

const linea = 'merida-zafra-los-rosales'
const viajes = [
  ['merida', 'los-rosales', '18773'],
  ['los-rosales', 'merida', '18779'],
] as const

test('la 516 sale de Mérida y llega a la aguja después del andén de Los Rosales', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(17)
  for (const nombre of ['Mérida', 'Zafra Feria', 'Zafra', 'Llerena', 'Guadalcanal', 'Los Rosales']) {
    await expect(esquema).toContainText(nombre)
  }
  await expect(esquema.getByTestId('esquema-nodo-fin-catenaria-merida')).toHaveAccessibleName(/kilómetro 0,493$/)
})

test('el recorrido termina en el andén de Los Rosales en ambos sentidos', async ({ page }) => {
  for (const [a, b] of viajes) {
    await page.goto('/recorridos/' + a + '/' + b)
    const ruta = page.getByTestId('recorrido')
    await expect(ruta).toHaveCount(1)
    await expect(ruta).toContainText('204,4 km')
  }
})

test('los regionales a Sevilla figuran en el comparador sin los enlaces por carretera @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El detalle de los trenes necesita la API.')
  await page.goto('/tramo/' + linea + ':zafra:bif-zafra')
  const lunes = page.getByTestId('lista-servicios')
  await expect(lunes.locator('li')).toHaveCount(2)
  await expect(lunes).toContainText('18773')
  await expect(lunes).toContainText('18779')
  await expect(lunes).not.toContainText(/13086|13089|17902|17907|35807|35902/)
  // Selecciona el viernes en el comparador. Los horarios se consultan en la API real.
  await page.route(/\/(api\/coverage|data\/coverage\.json)(\?|$)/, async route => {
    const response = await route.fetch()
    const coverage = await response.json()
    await route.fulfill({ response, json: { ...coverage, reference_date: '2026-12-18' } })
  })
  for (const [a, b, tren] of viajes) {
    await page.goto('/recorridos/' + a + '/' + b)
    await expect(page.getByTestId('recorrido-trenes')).toContainText('1 tren directo')
    await page.goto('/tramo/' + linea + ':zafra:bif-zafra')
    const lista = page.getByTestId('lista-servicios')
    await expect(lista).toContainText(tren)
    await expect(lista).not.toContainText(/17902|17907|35807|35902/)
    await expect(lista.locator('li')).toHaveCount(4)
    await expect(lista).toContainText('13086')
    await expect(lista).toContainText('13089')
  }
})

test('solo los regionales que cruzan la Sierra Norte continúan al sur de Zafra @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Hace falta consultar el calendario.')
  for (const [date, ida, cortos] of [
    ['2026-12-15', '18773', ['17815', '17823']],
    ['2026-12-18', '18773', ['17815', '17823']],
    ['2026-12-19', '18775', ['17817']],
    ['2026-12-24', '18773', ['17815']],
    ['2026-12-25', '18775', []],
    ['2027-01-01', '18775', []],
    ['2027-01-06', '18775', ['17817', '17823']],
    ['2027-01-24', '18775', ['17823']],
  ] as const) {
    for (const lado of ['zafra-feria:zafra', 'zafra:bif-zafra']) {
      const r = await request.get('/api/segments/' + linea + ':' + lado + '/services', { params: { date } })
      expect(r.ok()).toBe(true)
      const { passes } = await r.json() as { passes: { service: { train_number: string } }[] }
      const regionales: string[] = [ida, '18779']
      if (date === '2026-12-15') regionales.push('18775')
      if (lado === 'zafra-feria:zafra') regionales.push('17902', '17907', ...cortos)
      else if (date === '2026-12-15') regionales.push('13086', '13087', '13089')
      else if (['2026-12-18', '2026-12-25', '2027-01-01'].includes(date)) regionales.push('13086', '13089')
      else if (['2026-12-19', '2027-01-24'].includes(date)) regionales.push('13086', '13087')
      expect(passes.map(p => p.service.train_number).sort()).toEqual(regionales.sort())
    }
  }
})

test('la ficha de Zafra distingue el enlace de Madrid de los trenes a Sevilla', async ({ page }) => {
  await page.goto('/nodo/zafra')
  const ficha = page.getByText('El regional de Madrid termina aquí.', { exact: false }).first()
  await expect(ficha).toBeAttached()
  await expect(ficha).toContainText('enlace por carretera')
  await expect(ficha).toContainText('en tren por Llerena y Los Rosales')
})
