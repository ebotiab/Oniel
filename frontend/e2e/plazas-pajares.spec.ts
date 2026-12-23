import { expect, test } from '@playwright/test'
import type { ClosureResult, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { trenesDirectos } from '../src/app/recorridos.ts'

const tramo = 'leon-oviedo-gijon:la-robla-av:campomanes-av'

test('la oferta regional no duplica el paso por Pajares', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const [date, count, pareja] of [
    ['2026-12-19', 8, ['04071', '37071']],
    ['2026-12-21', 12, ['04121', '37121']],
    ['2026-12-25', 9, ['04221', '37321']],
    ['2026-12-26', 8, ['04071', '37071']],
    ['2027-01-01', 9, ['04221', '37321']],
    ['2027-01-24', 10, ['04121', '37121']],
  ] as const) {
    const r = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    const paso = await r.json() as SegmentServicesOut
    const trenes = paso.passes.map((p) => p.service.train_number).sort()
    expect(trenes).toHaveLength(count)
    expect(trenes.some((n) => n.startsWith('37'))).toBe(false)
    const ofertas = date === '2027-01-01' ? [pareja.join('/')] : [pareja.join('/'), '04190/37190']
    expect(trenes).toContain('04190')
    expect(paso.passes.filter((p) => p.service.regional_number).map(({ service: s }) => s.train_number + '/' + s.regional_number).sort()).toEqual(ofertas.sort())
    const c = await request.post('/api/simulations/closure', {
      data: { segment_id: tramo, date, start: '00:00', end: '23:59' },
    })
    expect(c.ok()).toBe(true)
    const cierre = await c.json() as ClosureResult
    expect(cierre.items.map((p) => p.service.train_number).sort()).toEqual(trenes)
    expect(cierre.items.find((p) => p.service.train_number === pareja[0])?.service.regional_number).toBe(pareja[1])
    expect(cierre.items.filter((p) => p.service.regional_number).map(({ service: s }) => s.train_number + '/' + s.regional_number).sort()).toEqual(ofertas.sort())
  }
})

test('el billete regional permite subir en Mieres para ir a Oviedo y acaba allí', { tag: '@api' }, async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el horario de Navidad se consulta en el servidor')
  const date = '2026-12-25'
  const parada = async (id: string) => {
    const r = await request.get('/api/nodes/' + id + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    return await r.json() as NodeServicesOut
  }
  const [leon, mieres, oviedo, aviles] = await Promise.all(['leon', 'mieres-puente', 'oviedo', 'aviles'].map(parada))
  const tren = mieres.calls.find((c) => c.train_number === '04221')
  const billete = mieres.calls.find((c) => c.train_number === '37321')
  expect(tren?.boards).toBe(false)
  expect(billete?.boards).toBe(true)
  expect(billete?.train_service_id).toBe(tren?.service_id)
  expect(billete?.physical_number).toBe('04221')
  const directos = (a: NodeServicesOut, b: NodeServicesOut) =>
    trenesDirectos(a.calls, b.calls).filter((t) => t.service_id === tren?.service_id)
  expect(directos(leon, oviedo)).toHaveLength(1)
  expect(directos(mieres, oviedo).map((t) => t.train_number)).toEqual(['37321'])
  expect(directos(mieres, aviles)).toEqual([])
  expect(mieres.destinations?.some((d) => d.node_id === 'oviedo')).toBe(true)
  expect(mieres.destinations?.some((d) => d.node_id === 'aviles')).toBe(false)
  expect(directos(leon, aviles)).toHaveLength(1)
  await page.goto('/tramo/' + tramo + '/cierre/' + date + '/00:00-23:59')
  await expect(page.getByTestId('sim-resultado')).toContainText('también como Regional 37321 en este tramo')
})

test('el 04190 mantiene el paso cuando el billete 37190 no se ofrece del 1 al 3 de enero', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const [date, count, ofertas] of [
    ['2027-01-01', 9, ['37321']],
    ['2027-01-02', 8, ['37071']],
    ['2027-01-03', 11, []],
    ['2027-01-04', 12, ['37121', '37190']],
  ] as const) {
    const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    const { passes } = await res.json() as SegmentServicesOut
    expect(passes).toHaveLength(count)
    const ids = passes.map(p => p.service.train_number)
    expect(ids.filter(n => n === '04190')).toHaveLength(1)
    expect(ids.some(n => n.startsWith('37'))).toBe(false)
    expect(passes.flatMap(p => p.service.regional_number ?? []).sort()).toEqual(ofertas)
  }
})
