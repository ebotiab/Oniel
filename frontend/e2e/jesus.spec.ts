import { expect, test } from '@playwright/test'

import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'

const cuenca = 'cuenca-fernando-zobel'
const castello = 'castello-de-la-plana'
const estacion = 'valencia-joaquin-sorolla'
const acceso = 'lav-madrid-valencia:bif-jesus:valencia-joaquin-sorolla'
const viaNord = 'valencia-castello-tarragona:valencia-estacio-del-nord:bif-joaquin-sorolla-uic'
const viaCosta = 'valencia-castello-tarragona:bif-joaquin-sorolla-uic:valencia-la-font-de-sant-lluis'
const alterna = 'enlace-jesus-joaquin-sorolla:bif-jesus:cambio-tension-jesus'
const continua = 'enlace-jesus-joaquin-sorolla:cambio-tension-jesus:bif-joaquin-sorolla-uic'
const numeros = ['05871', '05890', '05951', '05990']

test('El AVE de Cuenca a Castelló entra y sale de Joaquín Sorolla en ambos sentidos', async ({ page }) => {
  for (const [origen, destino] of [
    [cuenca, castello],
    [castello, cuenca],
  ] as const) {
    await page.goto(`/recorridos/${origen}/${destino}`)
    const ruta = page.getByTestId('recorrido').first()
    await expect(ruta).toContainText('274,9 km')
    await expect(ruta.getByTestId('recorrido-inversion')).toContainText('Joaquín Sorolla')
    await expect(ruta.getByTestId('recorrido-trenes')).toContainText('2 trenes directos')
    await expect(ruta).toContainText('Enlace de Jesús a Joaquín Sorolla UIC')
    await expect(page.getByTestId('recorrido').nth(1).getByTestId('recorrido-trenes')).toContainText(/Ningún tren directo|Sin tren directo/)
    await expect(page.getByTestId('recorridos-trenes-fuera')).toHaveCount(0)
  }
})

test('El enlace de Jesús mantiene la vía única al cambiar de tensión', async ({ page }) => {
  for (const [tramo, tension] of [[alterna, '25 kV 50 Hz'], [continua, '3 kV CC']] as const) {
    await page.goto('/tramo/' + tramo)
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toContainText('60 km/h')
    await expect(ficha.getByTestId('tramo-vias')).toHaveText('Vía única')
    const pasos = ficha.getByTestId('trenes-renfe').locator('li')
    await expect(pasos).toHaveCount(4)
    for (const n of numeros) await expect(pasos.filter({ hasText: n })).toHaveCount(1)
    const detalle = ficha.getByTestId('mas-detalle')
    if (!await detalle.evaluate(el => el.hasAttribute('open'))) await detalle.locator('summary').click()
    await expect(ficha.getByTestId('tramo-atributo-electrification')).toHaveText(tension)
  }
})

test('Una parada en la terminal, dos pasadas por Jesús y ninguna por la entrada del Nord @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Contrasta los días de las distintas ediciones de Renfe.')
  for (const [date, total] of [['2026-12-11', 66], ['2026-12-18', 56], ['2027-01-15', 58]] as const) {
    const params = { date }
    const segmento = async (id: string) => {
      const r = await request.get(`/api/segments/${id}/services`, { params })
      expect(r.ok()).toBeTruthy()
      return (await r.json() as SegmentServicesOut).passes
    }
    const [entrada, salida, terminal, nord, costa] = await Promise.all([
      segmento(alterna), segmento(continua), segmento(acceso), segmento(viaNord), segmento(viaCosta),
    ])
    const r = await request.get(`/api/nodes/${estacion}/services`, { params })
    expect(r.ok()).toBeTruthy()
    const paradas = (await r.json() as NodeServicesOut).calls
    expect(terminal).toHaveLength(total)
    for (const parte of [entrada, salida, terminal.filter(p => p.later_passes?.length)]) {
      expect(parte.map(p => p.service.train_number).sort()).toEqual(numeros)
    }
    for (const p of entrada) {
      const id = p.service.id
      const extremo = salida.find(q => q.service.id === id)!
      const anden = terminal.find(q => q.service.id === id)!
      const regreso = anden.later_passes![0]!
      const font = costa.find(q => q.service.id === id)!
      expect(anden.later_passes).toHaveLength(1)
      expect([anden.km_increasing, regreso.km_increasing]).toEqual([true, false])
      expect([p.km_increasing, extremo.km_increasing, font.km_increasing]).toEqual(Array(3).fill(['05890', '05990'].includes(p.service.train_number)))
      expect([p.kind, extremo.kind]).toEqual(['estimado', 'estimado'])
      expect(nord.some(q => q.service.id === id)).toBe(false)
      const parada = paradas.filter(q => q.service_id === id)
      expect(parada).toHaveLength(1)
      expect([anden.exit, regreso.enter]).toEqual([parada[0]!.arrival, parada[0]!.departure])
      const orden = p.km_increasing ? [regreso, p, extremo, font] : [font, extremo, p, anden]
      for (const [i, paso] of orden.slice(1).entries()) expect(paso.enter).toBe(orden[i]!.exit)
    }
  }
})
