import { expect, test } from '@playwright/test'

import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'

const arco = 'variante-olloniego:padrun-sur:padrun-norte'
const directo = 'leon-oviedo-gijon:padrun-sur:padrun-norte'
const comprobados = ['04060', '04170']

test('las dos vías de El Padrún tienen un esquema propio y se pueden distinguir', async ({ page, request }) => {
  const indice = await request.get('/data/index.json')
  expect(indice.ok()).toBe(true)
  const red = await indice.json() as NetworkIndexOut
  const vias = red.segment_features.features.filter((f) => f.id === arco || f.id === directo)
  expect(vias).toHaveLength(2)
  for (const { id, properties: tramo } of vias) {
    expect(tramo.tracks).toBe(1)
    expect(tramo.max_speed_kmh).toBe(130)
    expect(tramo.km_to - tramo.km_from).toBeCloseTo(id === arco ? 3.929 : 3.107, 3)
  }
  await page.goto('/linea/variante-olloniego')
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(1)
  await expect(esquema.getByTestId('esquema-nodo-padrun-sur')).toBeVisible()
  await expect(esquema.getByTestId('esquema-nodo-padrun-norte')).toBeVisible()
  await expect(esquema.getByTestId('esquema-nodo-olloniego')).toHaveCount(0)
  await page.goto('/linea/leon-oviedo-gijon')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(15)
  await expect(esquema.getByTestId('esquema-nodo-padrun-sur')).toBeVisible()
  await expect(esquema.getByTestId('esquema-nodo-padrun-norte')).toBeVisible()
})

test('catorce pasos por Olloniego en ocho fechas, sin repetirlos en la 130 @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario y la simulación se consultan en el servidor')
  // Números del tramo y subconjunto documentado en el archivo diario de Renfe.
  const jornadas: [string, string[], string[]][] = [
    ['2026-12-15', ['04060'], ['04060']],
    ['2026-12-16', ['04110', '04140'], ['04110', '04140']],
    ['2026-12-17', ['04060'], ['04060']],
    ['2026-12-18', comprobados, []],
    ['2026-12-19', ['04110'], []],
    ['2026-12-20', ['04140', '04170'], ['04170']],
    ['2026-12-21', ['04080', '04140', '04170'], ['04080', '04140', '04170']],
    ['2026-12-22', ['04060', '04110'], ['04060', '04110']],
    ['2026-12-23', [], []],
  ]
  for (const [date, numeros, archivo] of jornadas) {
    for (const segment_id of [arco, directo]) {
      const r = await request.get('/api/segments/' + segment_id + '/services?date=' + date)
      expect(r.ok()).toBe(true)
      const tramo = await r.json() as SegmentServicesOut
      const trenes = tramo.passes.map((p) => p.service.train_number).sort()
      if (segment_id === arco) {
        expect(trenes).toEqual(numeros)
        for (const paso of tramo.passes) {
          expect(paso.km_increasing).toBe(false)
          expect(paso.service.itinerary).toEqual({
            line_id: 'variante-olloniego',
            source_id: archivo.includes(paso.service.train_number)
              ? 'renfe-asturias-' + date
              : 'renfe-132-' + date.slice(-2) + '-' + paso.service.train_number,
          })
        }
      } else {
        expect(trenes.length).toBeGreaterThan(0)
        expect(trenes.filter((n) => numeros.includes(n))).toEqual([])
      }
      const c = await request.post('/api/simulations/closure', {
        data: { segment_id, date, start: '00:00', end: '23:59' },
      })
      expect(c.ok()).toBe(true)
      const cierre = await c.json() as ClosureResult
      expect(cierre.items.map((p) => p.service.train_number).sort()).toEqual(trenes)
      if (segment_id === arco) expect(cierre.items.map((p) => p.service.itinerary?.line_id)).toEqual(trenes.map(() => 'variante-olloniego'))
    }
  }
})
