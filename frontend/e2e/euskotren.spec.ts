import { expect, test } from '@playwright/test'
import type { SegmentServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'

const linea = 'bilbao-pasaia'
const matiko = linea + ':bilbao-matiko:uribarri-bilbao'
const pasaia = linea + ':altza-donostia:pasaia-euskotren'

test('la E1 llega a Pasaia por la pasante de Donostia', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toBeVisible()
  for (const id of ['bilbao-matiko', 'bilbao-zazpikaleak', 'altzola-elgoibar', 'arroa-zestoa', 'kontxa-zentroa-donostia', 'pasaia-euskotren']) {
    await expect(esquema.getByTestId('esquema-nodo-' + id)).toBeAttached()
  }
})

for (const [extremo, tramo, n] of [['Matiko', matiko, 63], ['Pasaia', pasaia, 32]] as const) {
  test('la E1 muestra el horario parcial y los trenes de ' + extremo, async ({ page }) => {
    await page.goto('/tramo/' + tramo)
    const panel = page.getByTestId('detalle-tramo')
    await expect(panel).toBeVisible()
    const ampliar = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await ampliar.isVisible()) await ampliar.click()
    await expect(panel).toContainText('1,5 kV CC')
    if (cobertura.reference_date === '2026-12-21' || cobertura.reference_date === '2026-12-28') {
      await expect(panel.getByTestId('horario-parcial')).toContainText('Horario parcial de Euskotren')
      const trenes = panel.getByTestId('lista-servicios').locator('li')
      await expect(trenes).toHaveCount(n)
      await expect(trenes.filter({ hasText: 'E1 de las 05:55' })).toHaveCount(1)
      const aviso = panel.getByTestId('tramo-operadores-no-oficiales')
      if (cobertura.reference_date === '2026-12-21') await expect(aviso).toContainText('compilación no oficial')
      else await expect(aviso).toHaveCount(0)
    }
  })
}

test('la ficha de Euskotren identifica ambas fuentes, las omisiones de Arroa y los días sin horario', async ({ page }) => {
  await page.goto('/cobertura')
  const ficha = page.getByTestId('operador-euskotren')
  await expect(ficha).toContainText('Horarios cargados con lagunas.')
  await expect(ficha).toContainText('Open Data Euskadi')
  await expect(ficha).toContainText('2 de enero')
  await expect(ficha.getByRole('link', { name: /Horarios regionales de Euskotren/ })).toHaveAttribute('href', 'https://opendata.euskadi.eus/transport/moveuskadi/euskotren/gtfs_euskotren.zip')
  await expect(ficha).toContainText('Arroa')
  await expect(ficha).toContainText('Transitous')
  await expect(ficha).toContainText('24 de los 40 días')
  await expect(ficha).toContainText('El 6 de enero es festivo')
  await expect(ficha).toContainText('pendiente de confirmación')
  await expect(ficha.getByRole('link', { name: 'CC BY 4.0' })).toHaveAttribute('href', 'https://creativecommons.org/licenses/by/4.0/')
  await expect(ficha.getByTestId('lagunas-calendario').locator('li')).toHaveText([
    'Horario no disponible el 8 de enero de 2027.',
    'Horario no disponible del 11 de enero de 2027 al 15 de enero de 2027.',
    'Horario no disponible del 18 de enero de 2027 al 22 de enero de 2027.',
    'Horario no disponible del 25 de enero de 2027 al 29 de enero de 2027.',
  ])
})

test('el calendario de la E1 separa oferta parcial, festivos y ausencia de horario', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const [date, bilbao, gipuzkoa] of [
    ['2026-12-18', 0, 0],
    ['2026-12-19', 31, 30],
    ['2026-12-20', 39, 30],
    ['2026-12-21', 63, 32],
    ['2026-12-22', 63, 32],
    ['2026-12-23', 63, 32],
    ['2026-12-25', 13, 12],
    ['2027-01-04', 63, 32],
    ['2027-01-05', 63, 32],
    ['2027-01-06', 63, 32],
    ['2027-01-07', 63, 32],
    ['2027-01-08', 0, 0],
    ['2027-01-15', 0, 0],
    ['2027-01-21', 0, 0],
    ['2027-01-24', 36, 30],
    ['2027-01-25', 0, 0],
    ['2027-01-29', 0, 0],
    ['2027-01-31', 36, 30],
  ] as const) {
    for (const [tramo, n] of [[matiko, bilbao], [pasaia, gipuzkoa]] as const) {
      const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
      expect(res.ok()).toBe(true)
      const dia = await res.json() as SegmentServicesOut
      expect(dia.missing_operator_ids ?? []).toEqual(n ? [] : ['euskotren'])
      expect(dia.partial_operator_ids ?? []).toEqual(n ? ['euskotren'] : [])
      expect(dia.passes).toHaveLength(n)
      if (!n) continue
      expect(new Set(dia.passes.map((p) => p.service.operator_id))).toEqual(new Set(['euskotren']))
      expect(dia.passes.every((p) => p.service.product === 'Regional')).toBe(true)
      expect(new Set(dia.passes.map((p) => p.service.train_number)).size).toBe(n)
    }
  }
})

test('los trenes cortos de Durango terminan en su cabecera y conservan la oferta parcial', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  const tramos = [
    'euba-amorebieta:durango', 'durango:trana-abadino', 'cambio-eibar-oeste:eibar',
    'eibar:azitain-eibar', 'cambio-azitain-este:elgoibar', 'elgoibar:toletxegain-elgoibar',
  ]
  for (const [date, hora,indices] of [
    ['2026-12-20', '07:19', [1, 2,3, 4]],
    ['2026-12-21', '06:09', [1, 2,3, 4]],
    ['2026-12-23', '20:41', [0, 1,2]],
    ['2026-12-24', '20:41', [1, 2]],
    ['2026-12-25', '20:41', []],
    ['2026-12-31', '20:41', [1, 2]],
    ['2027-01-24', '07:19', [1, 2,3, 4]],
    ['2027-01-31', '07:19', [1, 2,3, 4]],
  ] as const) {
    for (const [i, t] of tramos.entries()) {
      const res = await request.get('/api/segments/' + linea + ':' + t + '/services', { params: { date } })
      expect(res.ok()).toBe(true)
      const dia = await res.json() as SegmentServicesOut
      expect(dia.partial_operator_ids).toEqual(['euskotren'])
      const tren = dia.passes.filter((p) => p.service.train_number === 'E1 de las ' + hora)
      expect(tren, date + ' ' + hora + ' ' + t).toHaveLength(indices.some((j) => j === i) ? 1 : 0)
    }
  }
})
