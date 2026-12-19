import { expect, test } from '@playwright/test'
import type { ClosureResult, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { trenesDirectos } from '../src/app/recorridos.ts'

const tramo = 'lav-plasencia-badajoz:bif-san-nicolas:badajoz'

test('en la entrada a Badajoz se cuenta una sola vez cada Intercity con billetes regionales', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const [date, count, regionales] of [
    ['2026-12-19', 11, ['37390', '37392', '37397', '37399']],
    ['2026-12-21', 18, ['37390', '37391', '37392', '37393', '37394', '37395']],
    ['2026-12-25', 9, ['37392', '37394', '37395', '37399']],
    ['2027-01-24', 11, ['37392', '37394', '37395', '37399']],
  ] as const) {
    const r = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    const paso = await r.json() as SegmentServicesOut
    const trenes = paso.passes.map((p) => p.service.train_number).sort()
    expect(trenes).toHaveLength(count)
    expect(trenes.some((n) => n.startsWith('3739'))).toBe(false)
    expect(paso.passes.map((p) => p.service.regional_number).filter((n): n is string => typeof n === 'string').sort()).toEqual(regionales)
    const c = await request.post('/api/simulations/closure', {
      data: { segment_id: tramo, date, start: '00:00', end: '23:59' },
    })
    expect(c.ok()).toBe(true)
    const cierre = await c.json() as ClosureResult
    expect(cierre.items.map((p) => p.service.train_number).sort()).toEqual(trenes)
    expect(cierre.items.map((p) => p.service.regional_number).filter((n): n is string => typeof n === 'string').sort()).toEqual(regionales)
  }
})

test('Montijo distingue los dos Intercity que paran de los que pasan de largo', { tag: '@api' }, async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el detalle de billetes se consulta en el servidor')
  const parada = async (id: string) => {
    const r = await request.get('/api/nodes/' + id + '/services', { params: { date: '2026-12-21' } })
    expect(r.ok()).toBe(true)
    return await r.json() as NodeServicesOut
  }
  const [montijo, badajoz, caceres] = await Promise.all(['montijo', 'badajoz', 'caceres'].map(parada))
  expect(montijo.calls.map((c) => c.train_number).filter((n) => n.startsWith('00')).sort()).toEqual(['00190', '00295'])
  for (const [n, r, a, b] of [
    ['00190', '37390', caceres, badajoz],
    ['00295', '37395', badajoz, caceres],
  ] as const) {
    const tren = montijo.calls.find((c) => c.train_number === n)
    const billete = montijo.calls.find((c) => c.train_number === r)
    expect(billete?.physical_number).toBe(n)
    expect(billete?.train_service_id).toBe(tren?.service_id)
    expect(trenesDirectos(a.calls, b.calls).filter((t) => t.service_id === tren?.service_id)).toHaveLength(1)
  }
  await page.goto('/tramo/' + tramo + '/cierre/2026-12-21/00:00-23:59')
  const lista = page.getByTestId('sim-resultado')
  for (const [n, r] of [['00190', '37390'], ['00295', '37395']]) {
    await expect(lista).toContainText(n)
    await expect(lista).toContainText('también como Regional ' + r + ' en este tramo')
  }
})
