import { expect, test } from '@playwright/test'

import type { ClosureResult, SegmentServicesOut } from '../src/data/types.ts'

const linea = 'villalba-segovia'
const primero = linea + ':villalba-de-guadarrama:los-negrales'
const sierra = linea + ':cercedilla:tablada'
const ultimo = linea + ':navas-de-riofrio-la-losa:segovia'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('el primer regional de Segovia sale de Cercedilla y no pasa por Villalba', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const nombre of ['Villalba de Guadarrama', 'Cercedilla', 'Tablada', 'Segovia']) {
    await expect(esquema.getByRole('button', { name: nombre + ', kilómetro' })).toBeVisible()
  }
  await page.goto('/tramo/' + sierra)
  const trenes = page.getByTestId('lista-servicios')
  // El visor usa el lunes de referencia de la cobertura en los dos modos.
  const completos = ['17120', '17127', '17128', '17134', '17135']
  await expect(trenes.locator('li')).toHaveCount(6)
  for (const n of completos) await expect(trenes).toContainText(n)
  const temprano = trenes.locator('li').filter({ hasText: '17121' })
  for (const texto of ['06:48', 'Cercedilla', 'Segovia']) await expect(temprano).toContainText(texto)
  await page.goto('/tramo/' + primero)
  await expect(trenes.locator('li')).toHaveCount(5)
  await expect(temprano).toHaveCount(0)
  for (const n of completos) await expect(trenes).toContainText(n)
})

test('la convencional de Segovia por Tablada se distingue de la alta velocidad por Guiomar', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  for (const [de, a] of [['villalba-de-guadarrama', 'segovia'], ['segovia', 'villalba-de-guadarrama']]) {
    await page.goto('/recorridos/' + de + '/' + a)
    const ruta = page.getByTestId('recorrido').first()
    await expect(ruta).toContainText('62,7 km')
    await expect(ruta).toContainText('Cercedilla')
    await expect(ruta).not.toContainText('Guiomar')
  }
})

test('la API separa los dos servicios cortos de Cercedilla y los regionales completos de Segovia @api', async ({ request }) => {
  test.skip(estatico, 'Necesita la API local.')
  const servicio = async (id: string, date = fecha) => {
    const respuesta = await request.get('/api/segments/' + id + '/services?date=' + date)
    expect(respuesta.ok()).toBe(true)
    return (await respuesta.json() as SegmentServicesOut).passes
  }
  const casos = [
    [fecha, 8, '17121'],
    ['2026-12-21', 6, '17121'],
    ['2026-12-19', 10, '17136'],
    ['2026-12-25', 12, '17136'],
    ['2026-12-28', 6, '17121'],
    ['2027-01-06', 8, null],
  ] as const
  for (const [dia, total, corto] of casos) {
    const final = await servicio(ultimo, dia)
    const paso = await servicio(sierra, dia)
    const inicio = await servicio(primero, dia)
    expect(final).toHaveLength(total)
    expect(paso).toHaveLength(total)
    if (dia === '2026-12-25') {
      expect(final.map(p => p.service.train_number)).toEqual(expect.arrayContaining(['17132', '17136']))
      expect(inicio.map(p => p.service.train_number)).toContain('17132')
      expect(inicio.map(p => p.service.train_number)).not.toContain('17136')
    }
    expect(inicio).toHaveLength(corto ? total - 1 : total)
    for (const p of final) {
      expect(p.service).toMatchObject({ operator_id: 'renfe', product: 'Regional', resolution: 'completa' })
      expect(paso.filter(q => q.service.id === p.service.id)).toHaveLength(1)
      expect(inicio.filter(q => q.service.id === p.service.id)).toHaveLength(p.service.train_number === corto ? 0 : 1)
    }
  }
  const corte = await request.post('/api/simulations/closure', {
    data: { segment_id: sierra, date: fecha, start: '06:40', end: '07:00' },
  })
  expect(corte.ok()).toBe(true)
  const resultado = await corte.json() as ClosureResult
  expect(resultado.items.filter(p => p.status !== 'no_afectado').map(p => p.service.train_number)).toEqual(['17121'])
})
