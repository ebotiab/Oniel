import { expect, test } from '@playwright/test'
import type { SegmentServicesOut } from '../src/data/types.ts'

const linea = 'pasaia-frontera-bidasoa'
const paso = linea + ':irun-ficoba:frontera-bidasoa-ets'
const dia = '2027-01-02'

test('el esquema termina en el puente del Bidasoa tras nueve paradas nuevas', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toBeVisible()
  for (const id of ['pasaia-euskotren', 'galtzaraborda', 'errenteria-euskotren', 'fanderia', 'oiartzun-euskotren',
    'gaintxurizketa-euskotren', 'bentak-irun', 'belaskoenea-irun', 'irun-colon', 'irun-ficoba', 'frontera-bidasoa-ets']) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeAttached()
  }
  await expect(esquema.getByTestId('esquema-nodo-hendaia')).toHaveCount(0)
})

test('el regional del 2 de enero cruza Pasaia y llega al límite español una sola vez @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Los horarios por fecha necesitan la API.')
  const tramos = [
    'bilbao-pasaia:bilbao-matiko:uribarri-bilbao', 'bilbao-pasaia:altza-donostia:pasaia-euskotren',
    linea + ':pasaia-euskotren:galtzaraborda', linea + ':irun-colon:irun-ficoba', paso,
  ]
  for (const [i, id] of tramos.entries()) {
    const res = await request.get('/api/segments/' + id + '/services', { params: { date: dia } })
    expect(res.ok()).toBe(true)
    const salida = await res.json() as SegmentServicesOut
    const directo = salida.passes.filter((p) => p.service.train_number === 'FCC de las 17:52')
    expect(directo, id).toHaveLength(1)
    expect(directo[0]!.service).toMatchObject({
      operator_id: 'euskotren', product: 'Regional', origin_name: 'Bilbao-Matiko', destination_name: 'Hendaia',
    })
    expect(salida.passes.some((p) => p.service.train_number === 'E1 de las 17:52')).toBe(false)
    if (i >= 2) expect(salida.passes).toHaveLength(1)
  }

  for (const date of ['2026-12-19', '2026-12-28', '2027-01-01', '2027-01-03', '2027-01-25', '2027-01-31']) {
    const res = await request.get('/api/segments/' + paso + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    const ficha = await res.json() as SegmentServicesOut
    expect(ficha.passes, date).toHaveLength(0)
    if (date === '2027-01-25') expect(ficha.missing_operator_ids).toEqual(['euskotren'])
    else expect(ficha.partial_operator_ids).toEqual(['euskotren'])
  }
})

test('el simulador identifica el servicio especial en Ficoba @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'La simulación necesita la API.')
  await page.goto('/tramo/' + paso + '/cierre/' + dia + '/20:30-21:45')
  const panel = page.getByTestId('sim-resultado')
  await expect(panel).toBeVisible()
  await expect(panel).toContainText('FCC de las 17:52')
  await expect(panel.getByTestId('horario-parcial')).toContainText('Horario parcial de Euskotren')
  await expect(panel).not.toContainText('E1 de las 17:52')
})
