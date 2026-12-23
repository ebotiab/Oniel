import { expect, test } from '@playwright/test'
import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'

const linea = 'lleida-valls-sant-vicenc'
const lanzaderas = linea + ':juneda:les-borges-blanques'
const interrumpido = linea + ':les-borges-blanques:la-floresta-les-garrigues'
const valls = linea + ':la-plana-picamoixons:valls'
const alcover = 'la-plana-reus:la-plana-picamoixons:alcover'
const acceso = 'reus-bif-vila-seca:reus:bif-vila-seca'

test('el mapa de la R13 mantiene la vía interrumpida y el transbordo en Les Borges', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-12-18T10:00:00+01:00'))
  await page.goto('/linea/' + linea)
  await expect(page.getByRole('heading', { name: 'Línea convencional Lleida – Valls – Sant Vicenç de Calders' })).toBeVisible()
  await expect(page.getByTestId('esquema-tramo-18')).toBeAttached()
  await page.goto('/tramo/' + interrumpido)
  const aviso = page.getByTestId('interrupcion')
  await expect(aviso).toContainText('robo de cable')
  await expect(aviso).toContainText('La Plana-Picamoixons')
  await expect(page.getByTestId('nota-horario')).toHaveCount(1)
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
  await page.goto('/tramo/' + lanzaderas)
  await expect(page.getByTestId('interrupcion')).toHaveCount(0)
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(10)
  await expect(page.getByTestId('lista-servicios')).toContainText('33500')
  await expect(page.getByTestId('lista-servicios')).toContainText('33509')
})

test('los regionales por Valls y por Reus llegan a Sant Vicenç por lados distintos @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Comprueba la fecha del plan de obras en la API.')
  const pasos = async (id: string) => {
    const r = await request.get('/api/segments/' + id + '/services', { params: { date: '2026-12-18' } })
    expect(r.ok()).toBeTruthy()
    return (await r.json() as SegmentServicesOut).passes.map(p => p.service.train_number).sort()
  }
  const r13 = await pasos(valls)
  const r14 = await pasos(alcover)
  const reus = await pasos(acceso)
  expect(r13).toEqual(['15040', '15041', '15042', '15043', '15044', '15045', '15046', '15047'])
  expect(r14).toEqual(['15050', '15051', '15052', '15053', '15054', '15055'])
  expect(reus).toHaveLength(51)
  expect(reus.filter(n => r14.includes(n))).toEqual(r14)
  expect(reus.filter(n => r13.includes(n) || n.startsWith('1520'))).toEqual([])
  expect(await pasos(interrumpido)).toEqual([])
})

test('las fechas sin calendario de la lanzadera se distinguen de un día sin trenes @api', async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Comprueba los días sin calendario en la API.')
  for (const dia of ['2026-12-16', '2026-12-18', '2026-12-24', '2026-12-25', '2026-12-31', '2027-01-01', '2027-01-06', '2027-01-07', '2027-01-14', '2027-01-15', '2027-01-16', '2027-01-17', '2027-01-18', '2027-01-21', '2027-01-22']) {
    const falta = ['2027-01-07', '2027-01-14', '2027-01-18', '2027-01-22'].includes(dia)
    const params = { date: dia }
    const r = await request.get('/api/segments/' + lanzaderas + '/services', { params })
    expect(r.ok()).toBeTruthy()
    const tramo = await r.json() as SegmentServicesOut
    expect(tramo.passes).toHaveLength(falta ? 0 : 10)
    expect(tramo.missing_operator_ids ?? []).toEqual(falta ? ['renfe'] : [])
    const a = await request.get('/api/nodes/les-borges-blanques/services', { params })
    expect(a.ok()).toBeTruthy()
    const nodo = await a.json() as NodeServicesOut
    expect(nodo.missing_operator_ids ?? []).toEqual(falta ? ['renfe'] : [])
    const b = await request.get('/api/nodes/lleida-pirineus/services', { params })
    expect(b.ok()).toBeTruthy()
    const nudo = await b.json() as NodeServicesOut
    // En Lleida falta también parte de la oferta por Monzón desde el 7 de enero.
    expect(nudo.partial_operator_ids ?? []).toEqual(falta || dia >= '2027-01-07' ? ['renfe'] : [])
    expect(nudo.calls.length).toBeGreaterThan(10)
  }
  await page.goto('/tramo/' + lanzaderas + '/cierre/2027-01-14/09:00-10:00')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado.getByTestId('horario-parcial')).toContainText('Renfe Viajeros')
  await expect(resultado).toContainText('no permiten determinar cuántos trenes')
  await expect(resultado).not.toContainText('0 trenes afectados')
  // La ficha consulta el día de referencia de la API. Elegimos uno sin cuadro regional.
  await page.route('**/api/coverage', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ json: { ...await response.json(), reference_date: '2027-01-14' } })
  })
  await page.goto('/tramo/' + lanzaderas)
  const detalle = page.getByTestId('detalle-tramo')
  await expect(detalle.getByTestId('horario-parcial')).toContainText('Horario no disponible para Renfe')
  await expect(detalle.getByTestId('tramo-sin-trenes')).toHaveCount(0)
})
