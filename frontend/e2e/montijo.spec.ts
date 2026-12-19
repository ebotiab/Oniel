import { expect, test } from '@playwright/test'
import type { ClosureResult, SegmentServicesOut } from '../src/data/types.ts'

const isla = 'enlace-bif-la-isla:bif-la-isla:bif-la-isla-026'
const este = 'enlace-montijo-este:bif-montijo-este-026:bif-montijo-este'
const oeste = 'enlace-montijo-oeste:bif-montijo-oeste:bif-montijo-oeste-026'
const antigua = 'la-isla-san-nicolas:montijo:montijo-el-molino'
const nueva = 'lav-plasencia-badajoz:bif-montijo-este-026:bif-montijo-oeste-026'
const guadiana = 'la-isla-san-nicolas:guadiana:bif-san-nicolas'
const comun = 'lav-plasencia-badajoz:bif-san-nicolas:badajoz'

test('el comparador distingue las dos vías y el paso por los enlaces de Montijo', async ({ page }) => {
  for (const [sentido, por] of [
    ['merida/badajoz', 'Por La Garrovilla y Guadiana'],
    ['badajoz/merida', 'Por Guadiana y La Garrovilla'],
  ] as const) {
    await page.goto('/recorridos/' + sentido)
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.locator('.recorrido-titulo')).toHaveText(['Por la línea nueva de Extremadura', por, 'Por Montijo'])
    for (const r of await recorridos.all()) await expect(r).toContainText('59,1 km')
  }
})

test('entre La Isla y San Nicolás los regionales pueden cambiar de vía a mitad de camino', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  const date = '2026-12-21'
  for (const [tramo, numeros] of [
    [isla, ['00190', '00192', '00293', '00295', '18770']],
    [este, ['00190', '00295', '18770']],
    [oeste, ['00190', '00295', '18330', '18331', '18770']],
    [antigua, ['00190', '00295', '17801', '17803', '17806', '17810', '18330', '18331', '18770', '18777']],
    [nueva, ['00192', '00194', '00291', '00293', '17030', '17032', '17033']],
    [guadiana, ['17801', '17803', '17806', '17810', '18777']],
  ] as const) {
    const r = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    const paso = await r.json() as SegmentServicesOut
    expect(paso.passes.map((p) => p.service.train_number).sort()).toEqual(numeros)
  }
  const r = await request.get('/api/segments/' + comun + '/services', { params: { date } })
  expect(r.ok()).toBe(true)
  const paso = await r.json() as SegmentServicesOut
  const parcial = paso.passes.find((p) => p.service.train_number === '17031')
  expect(parcial?.service.resolution).toBe('parcial')
  expect(parcial?.basis).toContain('no está confirmado')
  expect(paso.passes).toHaveLength(18)
})

test('el cierre de Guadiana incluye el 17812 del sábado y deja libre la 026', { tag: '@api' }, async ({ page, request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el cierre se contrasta con la API')
  const date = '2026-12-19'
  const r = await request.post('/api/simulations/closure', {
    data: { segment_id: guadiana, date, start: '00:00', end: '23:59' },
  })
  expect(r.ok()).toBe(true)
  const cierre = await r.json() as ClosureResult
  expect(cierre.items.map((p) => p.service.train_number).sort()).toEqual(['17801', '17803', '17812', '18777'])
  await page.goto('/tramo/' + guadiana + '/cierre/' + date + '/00:00-23:59')
  const lista = page.getByTestId('sim-resultado')
  await expect(lista).toContainText('17812')
  await expect(lista).not.toContainText('00190')
  await expect(lista).not.toContainText('18770')
})
