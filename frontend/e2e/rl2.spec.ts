import { expect, test } from '@playwright/test'
import type { SegmentServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'
import { abrirLinea } from './navegar.ts'

const linea = 'lleida-la-pobla'
const acceso = linea + ':lleida-pirineus:limite-adif-fgc'
const ultimo = linea + ':salas-de-pallars:la-pobla-de-segur'

test('la RL2 sale de Lleida-Pirineus y llega por Balaguer a La Pobla de Segur', async ({ page }) => {
  await page.goto('/')
  await page.getByTestId('lista-lineas').waitFor({ state: 'attached' })
  const panel = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await panel.isVisible()) await panel.click()
  await abrirLinea(page, linea)
  await expect(page).toHaveURL(new RegExp('/linea/' + linea + '$'))
  const esquema = page.getByTestId('esquema')
  for (const parada of ['lleida-pirineus', 'balaguer', 'tremp', 'la-pobla-de-segur']) {
    await expect(esquema.getByTestId('esquema-nodo-' + parada)).toBeAttached()
  }
  await page.goto('/tramo/' + acceso)
  await expect(page.getByTestId('detalle-tramo')).toBeVisible()
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('Telefónico')
  if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
    const trenes = page.getByTestId('lista-servicios').locator('li')
    await expect(trenes).toHaveCount(10)
    await expect(trenes.filter({ hasText: 'RL2 de las 04:59' })).toHaveCount(1)
    await expect(trenes.filter({ hasText: 'RL1' })).toHaveCount(0)
  }
  await page.goto('/nodo/ager')
  await expect(page.getByText(/Parada facultativa de la RL2/).first()).toBeAttached()
})

test('FGC distingue el horario no disponible, las fiestas y los sábados de verano', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const tramo of [acceso, ultimo]) {
    for (const [date, numero] of [
      ['2026-12-09', 0],
      ['2026-12-11', 10],
      ['2026-12-18', 10],
      ['2026-12-19', 4],
      ['2026-12-20', 6],
      ['2026-12-25', 6],
      ['2027-07-03', 4],
    ] as const) {
      const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
      expect(res.ok()).toBe(true)
      const dia = await res.json() as SegmentServicesOut
      expect(dia.missing_operator_ids ?? []).toEqual(numero ? [] : ['fgc'])
      expect(dia.passes).toHaveLength(numero)
      if (!numero) continue
      expect(dia.passes.filter((p) => p.km_increasing)).toHaveLength(numero / 2)
      expect(new Set(dia.passes.map((p) => p.service.operator_id))).toEqual(new Set(['fgc']))
      expect(dia.passes.every((p) => p.service.product === 'Regional')).toBe(true)
      const rotulos = new Set(dia.passes.map((p) => p.service.train_number))
      expect(rotulos.size).toBe(numero)
      expect(rotulos.has('RL2 de las 17:14')).toBe(date === '2027-07-03')
    }
  }
})
