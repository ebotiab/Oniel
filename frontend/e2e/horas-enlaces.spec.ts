import { expect, test } from '@playwright/test'

import type { ClosureResult, SegmentServicesOut } from '../src/data/types.ts'

const fecha = '2026-12-18'
const desdePamplona = 'castejon-pamplona:castejon-de-ebro:villafranca-de-navarra'
const haciaTudela = 'zaragoza-castejon-logrono:tudela-de-navarra:castejon-de-ebro'
const arcade = 'eje-atlantico:pontevedra:arcade'

test('el 00602 sale de Castejón cuando acaba el tramo de Villafranca', async ({ page }) => {
  for (const [id, entrada] of [[desdePamplona, '12:55'], [haciaTudela, '13:03']]) {
    await page.goto('/tramo/' + id)
    const fila = page.getByTestId('lista-servicios').getByRole('listitem').filter({ hasText: '00602' })
    await expect(fila).toHaveCount(1)
    await expect(fila.locator('.hora')).toHaveText(entrada)
  }
})

test('el cierre conserva el margen del 00602 y la salida publicada del 09223 en Pontevedra @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'La simulación consulta el servidor.')
  for (const [id, numero, entrada, salida, tipo, inicio, fin, efecto] of [
    [desdePamplona, '00602', '12:55', '13:03', 'estimado', '12:56', '12:59', 'indeterminado'],
    [haciaTudela, '00602', '13:03', '13:13', 'estimado', '13:05', '13:11', 'afectado_estimado'],
    [arcade, '09223', '23:28', '23:33', 'publicado', '23:28', '23:29', 'afectado_publicado'],
  ]) {
    const r = await request.get('/api/segments/' + id + '/services?date=' + fecha)
    expect(r.ok()).toBe(true)
    const viajes = await r.json() as SegmentServicesOut
    const pasos = viajes.passes.filter((p) => p.service.train_number === numero)
    expect(pasos).toHaveLength(1)
    expect(pasos[0]).toMatchObject({ enter: entrada, exit: salida, kind: tipo })
    const c = await request.post('/api/simulations/closure', {
      data: { segment_id: id, date: fecha, start: inicio, end: fin },
    })
    expect(c.ok()).toBe(true)
    const simulacion = await c.json() as ClosureResult
    expect(simulacion.items.filter((p) => p.service.train_number === numero).map((p) => p.status)).toEqual([efecto])
  }
})
