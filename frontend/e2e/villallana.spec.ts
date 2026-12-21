import { expect, test } from '@playwright/test'

import type { ClosureResult, SegmentServicesOut } from '../src/data/types.ts'

const arco = 'villallana-ujo:desvio-villallana:ujo-sur'
const directo = 'leon-oviedo-gijon:desvio-villallana:ujo-sur'
const viernes = ['04060', '04080', '04110', '04140', '04170', '04190']

test('las dos vías de Villallana comparten los extremos y tienen sus propias fichas', async ({ page }) => {
  await page.goto('/linea/villallana-ujo')
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(1)
  await expect(esquema.getByTestId('esquema-nodo-desvio-villallana')).toBeVisible()
  await expect(esquema.getByTestId('esquema-nodo-ujo-sur')).toBeVisible()
  await expect(esquema).toContainText('Entrada de Ujo')
  await page.goto('/linea/leon-oviedo-gijon')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(15)
  await expect(esquema.getByTestId('esquema-nodo-desvio-villallana')).toBeVisible()
  await expect(esquema.getByTestId('esquema-nodo-ujo-sur')).toBeVisible()
})

test('catorce pasos por el río Lena, sin repetirlos por el túnel @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario y la simulación se consultan en el servidor')
  const jornadas: [string, string[]][] = [
    ['2026-12-17', ['04060', '04170', '04190']],
    ['2026-12-18', viernes],
    ['2026-12-19', ['04110', '04140', '04280']],
    ['2026-12-20', ['04110', '04140']],
    ['2026-12-21', []],
  ]
  for (const [date, numeros] of jornadas) {
    for (const segment_id of [arco, directo]) {
      const r = await request.get('/api/segments/' + segment_id + '/services?date=' + date)
      expect(r.ok()).toBe(true)
      const tramo = await r.json() as SegmentServicesOut
      expect(tramo.segment.tracks).toBe(1)
      const trenes = tramo.passes.map((p) => p.service.train_number).sort()
      if (segment_id === arco) {
        expect(trenes).toEqual(numeros)
        for (const paso of tramo.passes) {
          expect(paso.km_increasing).toBe(false)
          expect(paso.service.itinerary).toEqual({
            line_id: 'villallana-ujo', source_id: 'renfe-130-' + date.slice(-2) + '-' + paso.service.train_number,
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
      if (segment_id === arco) expect(cierre.items.map((p) => p.service.itinerary?.line_id)).toEqual(trenes.map(() => 'villallana-ujo'))
    }
  }
})
