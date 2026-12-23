import { expect, test } from '@playwright/test'

import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'

const arco = 'variante-olloniego:padrun-sur:padrun-norte'
const directo = 'leon-oviedo-gijon:padrun-sur:padrun-norte'
const haciaLeon = ['04060', '04080', '04110', '04140', '04170', '04190']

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

test('hacia León se pasa por Olloniego y hacia Oviedo por la 130, salvo las excepciones fechadas @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario y la simulación se consultan en el servidor')
  // Hacia Oviedo solo toman el arco los trenes que Renfe situó allí ese día.
  const jornadas: [string, string[], string[]][] = [
    ['2026-11-09', [], ['04091']],
    ['2026-11-14', [], ['04121']],
    ['2026-12-05', [], ['04181']],
    ['2026-12-21', haciaLeon, []],
    ['2026-12-28', haciaLeon, []],
  ]
  for (const [date, diarios, excepciones] of jornadas) {
    const porVia: string[][] = []
    for (const segment_id of [arco, directo]) {
      const r = await request.get('/api/segments/' + segment_id + '/services?date=' + date)
      expect(r.ok()).toBe(true)
      const tramo = await r.json() as SegmentServicesOut
      const trenes = tramo.passes.map((p) => p.service.train_number).sort()
      porVia.push(trenes)
      if (segment_id === arco) {
        if (diarios.length) expect(trenes).toEqual([...diarios, ...excepciones].sort())
        const haciaOviedo = tramo.passes.filter((p) => p.km_increasing)
        expect(haciaOviedo.map((p) => p.service.train_number)).toEqual(excepciones)
        for (const p of tramo.passes) {
          expect(p.service.itinerary).toEqual(p.km_increasing
            ? { line_id: 'variante-olloniego', source_id: 'renfe-asturias-valfiguer-20261223' }
            : undefined)
        }
      } else {
        expect(tramo.passes.length).toBeGreaterThan(0)
        // Los demás que van hacia León por la 130 son los regionales.
        expect(tramo.passes.filter((p) => !p.km_increasing).every((p) => p.service.train_number.startsWith('12'))).toBe(true)
      }
      const c = await request.post('/api/simulations/closure', {
        data: { segment_id, date, start: '00:00', end: '23:59' },
      })
      expect(c.ok()).toBe(true)
      const cierre = await c.json() as ClosureResult
      expect(cierre.items.map((p) => p.service.train_number).sort()).toEqual(trenes)
    }
    expect(porVia[0]!.filter((n) => porVia[1]!.includes(n))).toEqual([])
  }
})
