import { expect, test } from '@playwright/test'
import type { ClosureResult, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { trenesDirectos } from '../src/app/recorridos.ts'

const tramo = 'lav-madrid-barcelona:calatayud:bif-plasencia-de-jalon'

test('los dos billetes figuran en un único paso por Plasencia de Jalón', async ({ page }) => {
  await page.goto('/tramo/' + tramo)
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  const ficha = page.getByTestId('detalle-tramo')
  await expect(ficha).toBeVisible()
  await expect(ficha.getByTestId('lista-servicios').locator('li')).toHaveCount(108)
  await expect(ficha.getByTestId('trenes-ouigo').locator('li')).toHaveCount(13)
  await expect(ficha.getByTestId('trenes-iryo').locator('li')).toHaveCount(28)
  const pasos = ficha.getByTestId('trenes-renfe').locator('li')
  await expect(pasos).toHaveCount(67)
  const ida = pasos.filter({ hasText: 'AVE 03063' })
  await expect(ida).toHaveCount(1)
  await expect(ida).toContainText('también como Avant 34963 en este tramo')
  await expect(pasos.filter({ hasText: 'AVE 03142' })).toContainText('también como Avant 34942 en este tramo')
  await expect(pasos.filter({ hasText: 'también como Avant' })).toHaveCount(5)
  await expect(pasos.filter({ hasText: 'Avant 34962' })).toHaveCount(1)
  await expect(pasos.filter({ hasText: 'AVE 03162' })).not.toContainText('también como')
})

test('el Avant 34963 cambia de AVE según el día y conserva su billete en las estaciones', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const [date, ave] of [['2026-12-21', '03063'], ['2027-01-04', '03263']] as const) {
    const parada = async (id: string) => {
      const r = await request.get('/api/nodes/' + id + '/services', { params: { date } })
      expect(r.ok()).toBe(true)
      return await r.json() as NodeServicesOut
    }
    const [calatayud, delicias] = await Promise.all([parada('calatayud'), parada('zaragoza-delicias')])
    for (const ficha of [calatayud, delicias]) {
      const billete = ficha.calls.find((c) => c.train_number === '34963')
      const tren = ficha.calls.find((c) => c.train_number === ave)
      expect(tren).toBeDefined()
      expect(billete?.physical_number).toBe(ave)
      expect(billete?.train_service_id).toBe(tren?.service_id)
      expect(trenesDirectos(calatayud.calls, delicias.calls).filter((t) => t.service_id === tren?.service_id)).toHaveLength(1)
    }
    const r = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    const paso = await r.json() as SegmentServicesOut
    const c = await request.post('/api/simulations/closure', {
      data: { segment_id: tramo, date, start: '00:00', end: '23:59' },
    })
    expect(c.ok()).toBe(true)
    const cierre = await c.json() as ClosureResult
    for (const eventos of [paso.passes, cierre.items]) {
      const vinculados = eventos.map((e) => e.service).filter((s) => s.regional_number === '34963')
      expect(vinculados).toHaveLength(1)
      expect(vinculados[0]?.train_number).toBe(ave)
      expect(vinculados[0]?.regional_product).toBe('Avant')
      expect(eventos.some((e) => e.service.train_number === '34963')).toBe(false)
    }
  }
})
