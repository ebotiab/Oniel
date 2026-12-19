import { expect, test } from '@playwright/test'

const linea = 'caceres-valencia-de-alcantara'
const viajes = [
  ['caceres', 'valencia-de-alcantara', '17028'],
  ['valencia-de-alcantara', 'caceres', '17029'],
] as const

test('la línea de Valencia de Alcántara tiene dos paradas intermedias y un cambio de electrificación', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(4)
  for (const nombre of ['Cáceres', 'Arroyo de Malpartida', 'San Vicente de Alcántara', 'Valencia de Alcántara']) {
    await expect(esquema).toContainText(nombre)
  }
  await expect(esquema.getByTestId('esquema-nodo-fin-catenaria-caceres')).toHaveAccessibleName(/kilómetro 0,7$/)
})

test('el recorrido entre Cáceres y Valencia de Alcántara es directo en ambos sentidos', async ({ page }) => {
  for (const [a, b] of viajes) {
    await page.goto('/recorridos/' + a + '/' + b)
    const ruta = page.getByTestId('recorrido')
    await expect(ruta).toHaveCount(1)
    await expect(ruta).toContainText('87,5 km')
  }
})

test('los dos regionales se pueden consultar en el comparador @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El detalle de los trenes necesita la API.')
  for (const [a, b] of viajes) {
    await page.goto('/recorridos/' + a + '/' + b)
    await expect(page.getByTestId('recorrido-trenes')).toContainText('Ningún tren directo en el horario del 21 dic.')
  }
  // Selecciona el viernes en el comparador. Los horarios se consultan en la API real.
  await page.route(/\/(api\/coverage|data\/coverage\.json)(\?|$)/, async route => {
    const response = await route.fetch()
    const coverage = await response.json()
    await route.fulfill({ response, json: { ...coverage, reference_date: '2026-12-18' } })
  })
  for (const [a, b, tren] of viajes) {
    await page.goto('/recorridos/' + a + '/' + b)
    const datos = page.getByTestId('recorrido-trenes')
    await expect(datos).toContainText('1 tren directo')
    await expect(datos).toContainText('1 h 29 min')
    await page.goto('/tramo/' + linea + ':san-vicente-de-alcantara:valencia-de-alcantara')
    await expect(page.getByTestId('lista-servicios')).toContainText(tren)
  }
})

test('los dos trenes circulan en Navidad y Año Nuevo y descansan el sábado @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Hace falta consultar el calendario.')
  for (const [date, circulan] of [
    ['2026-12-18', true],
    ['2026-12-19', false],
    ['2026-12-21', false],
    ['2026-12-25', true],
    ['2027-01-01', true],
    ['2027-01-06', true],
    ['2027-01-24', true],
  ] as const) {
    const tramo = linea + ':arroyo-de-malpartida:san-vicente-de-alcantara'
    const r = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    const { passes } = await r.json() as { passes: { service: { train_number: string } }[] }
    expect(passes.map(p => p.service.train_number).sort()).toEqual(circulan ? ['17028', '17029'] : [])
  }
})
