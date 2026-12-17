import { expect, test } from '@playwright/test'
import type { SegmentServicesOut } from '../src/data/types.ts'

const urda = 'lav-madrid-sevilla:urda:ciudad-real'
const corte = 'lav-madrid-andalucia-2026-10-28'

test('el día de la vuelta de los Avant el corte de Urda ya figura en el histórico', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-12-17T09:00:00+01:00'))
  await page.goto('/tramo/' + urda)
  await expect(page.getByTestId('lista-servicios').locator('li').first()).toBeVisible()
  await expect(page.getByTestId('interrupcion')).toHaveCount(0)
  await expect(page.getByTestId('nota-horario')).toHaveCount(0)
  await page.getByTestId('mas-detalle').locator('summary').click()
  const anterior = page.getByTestId('interrupcion-anterior')
  await expect(anterior).toHaveCount(1)
  await expect(anterior).toContainText('Bifurcación La Sagra – Córdoba')
  await expect(anterior).toContainText('La circulación se reanudó el 17 de diciembre de 2026.')
  await expect(anterior.locator('.senal.roja')).toHaveCount(0)
  await expect(anterior.locator('a[href$="/renfe-restablece-totalidad-servicios-avant-ciudad-real-puertollano"]')).toHaveCount(1)
})

test('los Avant de Puertollano solo pasan por Urda desde el día 17, con excepciones de Navidad @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Consulta los distintos días en la API.')
  for (const [date, ida, vuelta] of [
    ['2026-12-16', 0, 0], ['2026-12-17', 11, 11], ['2026-12-19', 6, 6], ['2026-12-20', 7, 7],
    ['2026-12-24', 9, 10], ['2026-12-25', 7, 5], ['2027-01-15', 11, 11],
  ] as const) {
    const r = await request.get('/api/segments/' + urda + '/services', { params: { date } })
    expect(r.ok()).toBeTruthy()
    const datos = await r.json() as SegmentServicesOut
    expect((datos.interruptions ?? []).some(i => i.id === corte)).toBe(date === '2026-12-16')
    const pasos = datos.passes.filter(p => p.service.product === 'Avant')
    expect(pasos.filter(p => p.km_increasing)).toHaveLength(ida)
    expect(pasos.filter(p => !p.km_increasing)).toHaveLength(vuelta)
    expect(new Set(pasos.map(p => p.service.train_number)).size).toBe(ida + vuelta)
    if (date === '2026-12-17') {
      expect(pasos.find(p => p.service.train_number === '08061')?.km_increasing).toBe(false)
      expect(pasos.find(p => p.service.train_number === '08260')?.km_increasing).toBe(true)
    }
  }
})
