import { expect, test } from '@playwright/test'

import type { ClosureResult, SegmentServicesOut } from '../src/data/types.ts'

const rampa = 'rampa-pajares:busdongo:linares-congostinas'
const variante = 'leon-oviedo-gijon:la-robla-av:campomanes-av'

test('en Pola de Lena se elige entre la rampa por Busdongo y la variante', async ({ page }) => {
  await page.goto('/nodo/pola-de-lena')
  await expect(page.getByTestId('nodo-linea-leon-oviedo-gijon')).toBeVisible()
  await page.getByTestId('nodo-linea-rampa-pajares').click()
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(9)
  for (const id of ['la-robla', 'busdongo', 'linares-congostinas', 'campomanes']) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeVisible()
  }
  await expect(esquema.getByTestId('esquema-nodo-la-robla-av')).toHaveCount(0)
  await page.goto('/recorridos/leon/oviedo')
  const recorridos = page.getByTestId('recorrido')
  await expect(recorridos).toHaveCount(3)
  await expect(recorridos.first()).toContainText('100,9 km')
  await expect(recorridos.nth(1)).toContainText('101,5 km')
  await expect(recorridos.nth(1).locator('.recorrido-titulo')).toHaveText('Por el río Lena')
  await expect(recorridos.nth(2)).toContainText('137,9 km')
  // Desde Busdongo todos pasan por la rampa y se ven los dos desvíos.
  await page.goto('/recorridos/busdongo/oviedo')
  await expect(recorridos).toHaveCount(3)
  await expect(recorridos.first()).toContainText('84,2 km')
  await expect(recorridos.nth(1)).toContainText('84,7 km')
  await expect(recorridos.nth(1).locator('.recorrido-titulo')).toHaveText('Por el río Lena')
  await expect(recorridos.nth(2).locator('.recorrido-titulo')).toHaveText('Por la variante de Olloniego')
  await page.goto('/recorridos/mieres-puente/oviedo')
  await expect(recorridos).toHaveCount(2)
  await expect(recorridos.nth(1).locator('.recorrido-titulo')).toHaveText('Por la variante de Olloniego')
})

test('el domingo vuelve el 12102 y el corte en la rampa deja libre la variante', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario y la simulación se consultan en el servidor')
  for (const [date, regreso] of [['2026-12-20', '12102'], ['2026-12-21', '12100']]) {
    const trenes = [regreso, '12101'].sort()
    const r = await request.get('/api/segments/' + rampa + '/services?date=' + date)
    expect(r.ok()).toBe(true)
    const paso = await r.json() as SegmentServicesOut
    expect(paso.passes.map((p) => p.service.train_number).sort()).toEqual(trenes)
    expect(paso.passes.find((p) => p.km_increasing)?.service.train_number).toBe('12101')
    for (const segment_id of [rampa, variante]) {
      const c = await request.post('/api/simulations/closure', {
        data: { segment_id, date, start: '00:00', end: '23:59' },
      })
      expect(c.ok()).toBe(true)
      const cierre = await c.json() as ClosureResult
      const afectados = cierre.items.map((p) => p.service.train_number).sort()
      if (segment_id === rampa) {
        expect(afectados).toEqual(trenes)
      } else {
        expect(afectados.length).toBeGreaterThan(0)
        expect(afectados.filter((n) => ['12100', '12101', '12102'].includes(n))).toEqual([])
      }
    }
  }
})
