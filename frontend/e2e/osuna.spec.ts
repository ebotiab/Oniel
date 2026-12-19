import { expect, test } from '@playwright/test'

const linea = 'utrera-osuna-bobadilla'
const norte = linea + ':marchena:osuna'
const sur = linea + ':osuna:salida-osuna'
const se = 'sevilla-santa-justa'
const ana = 'antequera-santa-ana'

test('la vía de Marchena y Osuna llega a los andenes de ancho ibérico de Antequera-Santa Ana', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(15)
  for (const nombre of ['Arahal', 'Marchena', 'Osuna', 'Pedrera', 'Fuente de Piedra', 'Antequera-Santa Ana', 'Bobadilla']) {
    await expect(esquema).toContainText(nombre)
  }
  for (const punto of ['bif-utrera', ana, 'bobadilla']) {
    await expect(esquema.getByTestId('esquema-nodo-' + punto)).toBeVisible()
  }
})

test('hasta Antequera-Santa Ana hay vía por Osuna y alta velocidad con inversión en Córdoba', async ({ page }) => {
  for (const [de, a] of [[se, ana], [ana, se]]) {
    await page.goto('/recorridos/' + de + '/' + a)
    const rutas = page.getByTestId('recorrido')
    await expect(rutas).toHaveCount(2)
    await expect(rutas.first()).toContainText('146,7 km')
    await expect(rutas.first().getByTestId('recorrido-inversion')).toHaveCount(0)
    await expect(rutas.last()).toContainText('238,0 km')
    await expect(rutas.last().getByTestId('recorrido-inversion')).toContainText('Córdoba')
  }
})

test('los 13051 y 13052 solo circulan por el lado de Sevilla en Osuna @api', async ({ page, request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta el detalle de los pasos.')
  for (const [tramo, cantidad] of [[norte, 12], [sur, 10]] as const) {
    const viernes = await request.get('/api/segments/' + tramo + '/services?date=2026-12-18')
    expect(viernes.ok()).toBe(true)
    const { passes } = await viernes.json() as { passes: { service: { train_number: string } }[] }
    expect(passes).toHaveLength(tramo === norte ? 14 : 12)
    const cortos = passes.map(p => p.service.train_number).filter(n => ['13051', '13052'].includes(n))
    expect(cortos.sort()).toEqual(tramo === norte ? ['13051', '13052'] : [])
    await page.goto('/tramo/' + tramo)
    const lista = page.getByTestId('lista-servicios')
    await expect(lista.locator('li')).toHaveCount(cantidad)
    for (const tren of ['13900', '13901', '13910', '13911']) await expect(lista).toContainText(tren)
    if (tramo === norte) {
      await expect(lista).toContainText('13051')
      await expect(lista).toContainText('13052')
    } else {
      await expect(lista).not.toContainText(/13051|13052/)
    }
  }
})

test('los regionales de Málaga pasan sin parada por Fuente de Piedra incluso en festivos @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El desglose por fecha necesita la API.')
  for (const [date, cantidad] of [
    ['2026-12-18', 12], ['2026-12-19', 10], ['2026-12-25', 8], ['2027-01-01', 8], ['2027-01-24', 12],
  ] as const) {
    const paso = linea + ':fuente-de-piedra:aguja-antequera-norte'
    const detalle = await request.get('/api/segments/' + paso + '/services', { params: { date } })
    const estacion = await request.get('/api/nodes/fuente-de-piedra/services', { params: { date } })
    expect(detalle.ok()).toBe(true)
    expect(estacion.ok()).toBe(true)
    const { passes } = await detalle.json() as { passes: { service: { train_number: string } }[] }
    const { calls } = await estacion.json() as { calls: unknown[] }
    expect(passes).toHaveLength(cantidad)
    expect(passes.every(p => /^139(0[0-9]|1[01])$/.test(p.service.train_number))).toBe(true)
    expect(calls).toHaveLength(0)
  }
})
