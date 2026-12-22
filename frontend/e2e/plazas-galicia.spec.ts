import { expect, test } from '@playwright/test'
import type { ClosureResult, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { trenesDirectos } from '../src/app/recorridos.ts'

const sur = 'lav-ourense-santiago:bif-conxo:santiago'
const norte = 'eje-atlantico:a-coruna:uxes'
const vigo = 'eje-atlantico:santiago:bif-rio-sar'
const billetes = ['34154', '34295', '34314', '34334', '34345', '34364', '34375', '34395', '34404', '34405', '34475']

test('en Santiago la oferta Avant del 04475 termina aunque el tren sigue a Vigo', async ({ page }) => {
  for (const [tramo, total] of [[sur, 11], [norte, 10], [vigo, 0]] as const) {
    await page.goto('/tramo/' + tramo)
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toBeVisible()
    const pasos = ficha.getByTestId('trenes-renfe').locator('li')
    await expect(pasos.first()).toBeVisible()
    await expect(pasos.filter({ hasText: 'también como Avant' })).toHaveCount(total)
    if (tramo === norte) continue
    const vigues = pasos.filter({ hasText: 'AVE 04475' })
    await expect(vigues).toHaveCount(1)
    if (tramo === sur) await expect(vigues).toContainText('también como Avant 34475 en este tramo')
    else await expect(vigues).not.toContainText('34475')
  }
})

test('la oferta de Avant acompaña al AVE o Avlo solo los días documentados', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const [date, activos] of [
    ['2026-12-19', ['34154', '34295', '34475']],
    ['2026-12-21', billetes],
    ['2026-12-24', ['34154', '34295', '34334', '34345', '34364', '34475']],
    ['2026-12-25', ['34314', '34375', '34395', '34405']],
    ['2027-01-24', ['34314', '34375', '34395', '34405']],
    ['2027-01-25', ['34345']],
    ['2027-04-29', ['34345']],
    ['2027-04-30', []],
  ] as const) {
    for (const segment_id of [sur, norte]) {
      const r = await request.get('/api/segments/' + segment_id + '/services', { params: { date } })
      expect(r.ok()).toBe(true)
      const tramo = await r.json() as SegmentServicesOut
      if (date > '2027-01-24') expect(tramo.partial_operator_ids).toContain('renfe')
      const c = await request.post('/api/simulations/closure', {
        data: { segment_id, date, start: '00:00', end: '23:59' },
      })
      expect(c.ok()).toBe(true)
      const cierre = await c.json() as ClosureResult
      for (const lista of [tramo.passes, cierre.items]) {
        const servicios = lista.map(p => p.service)
        expect(servicios.some(s => billetes.includes(s.train_number))).toBe(false)
        const ofertas = servicios.filter(s => s.regional_product === 'Avant')
        expect(ofertas.map(s => s.regional_number).sort((a, b) => (a ?? '').localeCompare(b ?? ''))).toEqual(activos.filter(n => segment_id === sur || n !== '34475'))
        for (const s of ofertas) {
          expect(s.train_number).toBe('0' + s.regional_number?.slice(1))
          expect(servicios.filter(t => t.train_number === s.train_number)).toHaveLength(1)
        }
      }
    }
  }
})

test('se pueden consultar los dos billetes sin duplicar la salida desde Ourense', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'las paradas por tren se consultan en el servidor')
  const parada = async (id: string) => {
    const r = await request.get('/api/nodes/' + id + '/services', { params: { date: '2026-12-21' } })
    expect(r.ok()).toBe(true)
    return await r.json() as NodeServicesOut
  }
  const [ourense, santiago, coruna] = await Promise.all([parada('ourense'), parada('santiago'), parada('a-coruna')])
  for (const [desde, hasta, larga, avant] of [
    [ourense, santiago, '04475', '34475'],
    [ourense, coruna, '04345', '34345'],
    [coruna, ourense, '04154', '34154'],
  ] as const) {
    const tren = desde.calls.find(c => c.train_number === larga)
    expect(tren).toBeDefined()
    for (const ficha of [desde, hasta]) {
      const corto = ficha.calls.find(c => c.train_number === avant)
      expect(corto?.train_service_id).toBe(tren?.service_id)
    }
    const directos = trenesDirectos(desde.calls, hasta.calls).filter(t => t.service_id === tren?.service_id)
    expect(directos.map(t => t.otraOferta?.train_number)).toEqual([avant])
  }
})
