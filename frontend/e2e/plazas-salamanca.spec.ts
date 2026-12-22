import { expect, test } from '@playwright/test'
import type { ClosureResult, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { trenesDirectos } from '../src/app/recorridos.ts'

const accesos = [
  ['madrid-avila-valladolid:viana:valladolid-campo-grande', '37431', '37432'],
  ['valladolid-burgos:valladolid-campo-grande:valladolid-universidad', '37631', '37632'],
  ['burgos-miranda-vitoria:aguja-haro-miranda:miranda-de-ebro', '37631', '37632'],
  ['burgos-miranda-vitoria:miranda-de-ebro:manzanos', undefined, undefined],
] as const
const numeros = ['00631', '00632', '37431', '37432', '37631', '37632']

test('los Intercity de Salamanca cambian de billete regional en Valladolid en ambos sentidos', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const date of ['2026-12-19', '2026-12-21', '2026-12-25', '2027-01-01', '2027-01-24']) {
    for (const [segment_id, ida, vuelta] of accesos) {
      const r = await request.get('/api/segments/' + segment_id + '/services', { params: { date } })
      expect(r.ok()).toBe(true)
      const tramo = await r.json() as SegmentServicesOut
      const c = await request.post('/api/simulations/closure', {
        data: { segment_id, date, start: '00:00', end: '23:59' },
      })
      expect(c.ok()).toBe(true)
      const cierre = await c.json() as ClosureResult
      for (const lista of [tramo.passes, cierre.items]) {
        const servicios = lista.map(p => p.service).filter(s => numeros.includes(s.train_number))
        expect(servicios.map(s => s.train_number).sort()).toEqual(['00631', '00632'])
        expect(servicios.find(s => s.train_number === '00631')?.regional_number).toBe(ida)
        expect(servicios.find(s => s.train_number === '00632')?.regional_number).toBe(vuelta)
      }
    }
  }
})

test('las fichas conservan los dos billetes y el cierre solo muestra el que sirve en cada tramo', { tag: '@api' }, async ({ page, request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el detalle de la circulación se consulta en el servidor')
  const date = '2026-12-21'
  const parada = async (id: string) => {
    const r = await request.get('/api/nodes/' + id + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    return await r.json() as NodeServicesOut
  }
  const [salamanca, valladolid, miranda] = await Promise.all(['salamanca', 'valladolid-campo-grande', 'miranda-de-ebro'].map(parada))
  for (const [ic, primero, segundo] of [['00631', '37431', '37631'], ['00632', '37632', '37432']]) {
    const viaje = valladolid.calls.find(c => c.train_number === ic)
    expect(viaje).toBeDefined()
    const billetes = valladolid.calls.filter(c => c.train_service_id === viaje?.service_id)
    expect(billetes.map(b => b.train_number).sort()).toEqual([primero, segundo].sort())
    const [inicio, fin] = ic === '00631' ? [salamanca, miranda] : [miranda, salamanca]
    const directos = (a: NodeServicesOut, b: NodeServicesOut) => trenesDirectos(a.calls, b.calls).filter(t => t.service_id === viaje?.service_id)
    expect(directos(inicio, valladolid).map(t => t.otraOferta?.train_number)).toEqual([primero])
    expect(directos(valladolid, fin).map(t => t.otraOferta?.train_number)).toEqual([segundo])
    expect(directos(inicio, fin).map(t => [t.train_number, t.otraOferta])).toEqual([[ic, undefined]])
  }
  for (const [segmento, valido, ajeno] of [[accesos[0][0], '37431', '37631'], [accesos[1][0], '37631', '37431']]) {
    await page.goto('/tramo/' + segmento + '/cierre/' + date + '/00:00-23:59')
    const lista = page.getByTestId('sim-resultado')
    await expect(lista).toContainText('también como Regional ' + valido + ' en este tramo')
    await expect(lista).not.toContainText(ajeno)
  }
})
