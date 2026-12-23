import { expect, test } from '@playwright/test'
import type { SegmentServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'
import { abrirLinea } from './navegar.ts'

const linea = 'badajoz-elvas'
const tramo = linea + ':badajoz:frontera-badajoz-elvas'

test('el Raiano enlaza Badajoz con Entroncamento por la frontera de Elvas', async ({ page }) => {
  await page.goto('/')
  await page.getByTestId('lista-lineas').waitFor({ state: 'attached' })
  const panel = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await panel.isVisible()) await panel.click()
  await abrirLinea(page, linea)
  await expect(page).toHaveURL(new RegExp('/linea/' + linea + '$'))
  await expect(page.locator('body')).toContainText('CP suprime el 481 y el 482 el 25 de diciembre de 2026.')
  await expect(page.locator('body')).toContainText('Desde el 22 de diciembre se estima el paso de los cuatro trenes')
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByTestId('esquema-nodo-badajoz')).toBeAttached()
  await expect(esquema.getByTestId('esquema-nodo-frontera-badajoz-elvas')).toBeAttached()
  await page.goto('/tramo/' + tramo)
  await expect(page.getByTestId('detalle-tramo')).toBeVisible()
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('Telefónico')
  if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
    const trenes = page.getByTestId('trenes-cp').locator('li')
    await expect(trenes).toHaveCount(4)
    await expect(trenes.filter({ hasText: 'Entroncamento' })).toHaveCount(4)
    // El paso del 481 solo figura en el horario del 19 al 21. El del 485 se estima.
    await expect(trenes.locator('.hora')).toHaveText(['12:50', '14:09', '17:26', '19:41'])
    await page.goto('/nodo/badajoz')
    const paradas = page.getByTestId('detalle-nodo').locator('ol.lista-servicios li').filter({ hasText: 'Entroncamento' })
    await expect(paradas.locator('.hora')).toHaveText(['12:55', '14:09', '17:31', '19:41'])
    await expect(paradas.locator('strong')).toHaveText(['Regional 481', 'Regional 482', 'Regional 485', 'Regional 486'])
  }
})

test('el paso de los trenes 481 y 482 consta del 19 al 21 y el 25 se aplican las supresiones de CP', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  for (const date of ['2026-12-12', '2026-12-13', '2026-12-18', '2026-12-19', '2026-12-20', '2026-12-21', '2026-12-22', '2026-12-24', '2026-12-25', '2026-12-26', '2027-07-03', '2027-12-11']) {
    const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    const dia = await res.json() as SegmentServicesOut
    if (date === '2026-12-12') {
      expect(dia.passes).toHaveLength(0)
      expect(dia.missing_operator_ids).toEqual(['cp'])
      continue
    }
    expect(dia.missing_operator_ids ?? []).toEqual([])
    const navidad = date === '2026-12-25'
    expect(dia.partial_operator_ids ?? []).toEqual([])
    expect(dia.passes.every(p => p.service.operator_id === 'cp')).toBe(true)
    const publicados = date >= '2026-12-19' && date < '2026-12-22'
    expect(dia.passes.filter(p => p.kind === 'publicado').map(p => [p.service.train_number, p.enter, p.exit])).toEqual(
      publicados ? [['481', '12:50', '12:55'], ['482', '14:09', '14:14']] : [],
    )
    expect(dia.passes.filter(p => p.kind === 'estimado').map(p => p.service.train_number)).toEqual(
      publicados || navidad ? ['485', '486'] : ['481', '482', '485', '486'],
    )
    const horas = [
      ['481', false, '12:55'],
      ['482', true, '14:09'],
      ['485', false, '17:31'],
      ['486', true, '19:41'],
    ]
    expect(dia.passes.map((p) => [p.service.train_number, p.km_increasing, p.km_increasing ? p.enter : p.exit])).toEqual(
      navidad ? horas.slice(2) : horas,
    )
  }
})

test('la simulación de Navidad muestra el 485 y el 486 sin marcar el horario como parcial', { tag: '@api' }, async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  await page.goto('/tramo/' + tramo + '/cierre/2026-12-25/11:00-21:00')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado).toBeVisible()
  await expect(resultado.getByTestId('horario-parcial')).toHaveCount(0)
  await expect(resultado).toContainText('Regional 485')
  await expect(resultado).toContainText('Regional 486')
  await expect(resultado).not.toContainText('Regional 481')
  await expect(resultado).not.toContainText('Regional 482')
})
