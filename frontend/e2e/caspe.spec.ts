import { expect, test } from '@playwright/test'
import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'

const linea = 'miraflores-caspe-reus'
const tunel = 'zaragoza-delicias-miraflores'
const portillo = tunel + ':zaragoza-delicias:zaragoza-portillo'
const samper = linea + ':samper:escatron'
const caspe = linea + ':caspe:val-de-pilas'

test('de Delicias a Reus por Caspe se sigue el túnel de Portillo y Goya', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-12-18T10:00:00+01:00'))
  for (const [id, nombre, n] of [
    [tunel, 'Línea convencional Zaragoza-Delicias – Zaragoza-Miraflores', 3],
    [linea, 'Línea convencional Zaragoza-Miraflores – Caspe – Reus', 23],
  ] as const) {
    await page.goto('/linea/' + id)
    await expect(page.getByRole('heading', { name: nombre })).toBeVisible()
    await expect(page.getByTestId('esquema-tramo-' + n)).toBeAttached()
  }
  await page.goto('/tramo/' + caspe)
  const lista = page.getByTestId('lista-servicios')
  await expect(lista.locator('li')).toHaveCount(8)
  for (const tren of ['15308', '15309', '15032', '15035', '17050', '17501', '17056', '17505'])
    await expect(lista).toContainText(tren)
  await page.goto('/recorridos/zaragoza-delicias/reus')
  for (const nombre of ['Zaragoza-Portillo', 'Zaragoza-Goya', 'Caspe', 'Móra la Nova'])
    await expect(page.getByTestId('recorrido').first()).toContainText(nombre)
})

test('los trenes de Móra y Caspe se distinguen del resto en Zaragoza y no se prolongan en enero @api', async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Contrasta los calendarios de cuatro fechas en la API.')
  for (const [date, total] of [['2026-12-18', 42], ['2027-01-06', 41], ['2027-01-07', 34], ['2027-01-15', 36]] as const) {
    const parcial = date >= '2027-01-07'
    const pasos = async (id: string) => {
      const r = await request.get('/api/segments/' + id + '/services', { params: { date } })
      expect(r.ok()).toBeTruthy()
      const tramo = await r.json() as SegmentServicesOut
      expect(tramo.partial_operator_ids ?? []).toEqual(parcial ? ['renfe'] : [])
      return tramo.passes.map(p => p.service.train_number).sort()
    }
    const zaragoza = await pasos(portillo)
    const samperTrenes = await pasos(samper)
    const caspeTrenes = await pasos(caspe)
    expect(zaragoza).toHaveLength(total)
    expect(samperTrenes).toEqual(caspeTrenes.filter(n => zaragoza.includes(n)))
    expect(caspeTrenes.filter(n => !zaragoza.includes(n))).toEqual(['15032', '15035'])
    expect(samperTrenes.filter(n => n.startsWith('17'))).toEqual(
      parcial ? ['17056', '17505'] : ['17050', '17056', '17501', '17505'],
    )
    for (const id of ['fuentes-de-ebro', 'val-de-pilas', 'caspe']) {
      const r = await request.get('/api/nodes/' + id + '/services', { params: { date } })
      expect(r.ok()).toBeTruthy()
      const nodo = await r.json() as NodeServicesOut
      expect(nodo.missing_operator_ids ?? []).toEqual(parcial && id !== 'caspe' ? ['renfe'] : [])
      expect(nodo.partial_operator_ids ?? []).toEqual(parcial && id === 'caspe' ? ['renfe'] : [])
      const esperados = id === 'caspe' ? caspeTrenes : samperTrenes.filter(n => n.startsWith('153'))
      expect(nodo.calls.map(c => c.train_number).sort()).toEqual(esperados)
    }
  }
  await page.goto('/tramo/' + samper + '/cierre/2027-01-07/17:00-18:00')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado).toContainText('17056')
  await expect(resultado.getByTestId('horario-parcial')).toContainText('Renfe Viajeros')
})
