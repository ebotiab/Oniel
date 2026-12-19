import { readFileSync } from 'node:fs'

import { expect, test, type Page } from '@playwright/test'
import type { LineDetailOut, SegmentServicesOut } from '../src/data/types.ts'
import { alternativas, fraseOtroCamino } from './instantanea.ts'

// Un tren es del día en que sale. Si el margen de estimación cruza la medianoche,
// antes la lista sumaba el paso de hoy y el de la víspera. El AVE 02212 reproduce
// este caso el viernes y el Regional 12692 en la instantánea del lunes.
const LINEA = 'lav-cordoba-malaga'
const TRAMO = `${LINEA}:bif-gobantes:pb-alora`

const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(`../public/data/${ruta}`, import.meta.url), 'utf-8')) as T
const servicios = leer<SegmentServicesOut>(`segments/${TRAMO.replaceAll(':', '--')}.json`)
const linea = leer<LineDetailOut>(`lines/${LINEA}.json`)
const analisis = alternativas.segments.find((s) => s.segment_id === TRAMO)!

/** En el móvil la ficha vive en la hoja inferior: hay que ampliarla para verla entera. */
async function abrirHoja(page: Page) {
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
}

test.describe('Trenes al filo de la medianoche', () => {
  test('la lista, el esquema y el análisis de la instantánea cuentan los mismos trenes en todos los tramos', () => {
    for (const s of alternativas.segments) {
      const tramo = leer<SegmentServicesOut>(`segments/${s.segment_id.replaceAll(':', '--')}.json`)
      const ids = tramo.passes.map((p) => p.service.id)
      expect(new Set(ids).size, s.segment_id).toBe(ids.length)
      expect(s.trains, s.segment_id).toBe(ids.length)
    }
    expect(linea.counts[TRAMO]).toBe(servicios.passes.length)
  })

  test('el margen del último regional a Ferrol cruza la medianoche y el tren figura una sola vez', async ({ page }) => {
    const tramo = 'betanzos-ferrol:cabanas:franza'
    const pasos = leer<SegmentServicesOut>(`segments/${tramo.replaceAll(':', '--')}.json`).passes
    const ultimo = pasos.filter(p => p.service.train_number === '12692')
    expect(ultimo).toHaveLength(1)
    expect(ultimo[0].exit).toBe('23:59')
    expect(ultimo[0].exit_margin_min).toBeGreaterThan(1)
    const total = pasos.length
    expect(leer<LineDetailOut>('lines/betanzos-ferrol.json').counts[tramo]).toBe(total)
    expect(alternativas.segments.find(s => s.segment_id === tramo)?.trains).toBe(total)
    await page.goto('/tramo/' + tramo)
    await abrirHoja(page)
    const lista = page.getByTestId('lista-servicios').locator('li')
    await expect(lista).toHaveCount(total)
    await expect(lista.filter({ hasText: 'Regional 12692' })).toHaveCount(1)
  })

  test('el AVE 02212 del viernes se cuenta una sola vez con margen hasta el sábado @api', async ({ request }) => {
    test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Necesita el horario del 18 de diciembre')
    const respuesta = await request.get('/api/segments/' + TRAMO + '/services?date=2026-12-18')
    expect(respuesta.ok()).toBe(true)
    const pasos = (await respuesta.json() as SegmentServicesOut).passes
    const ultimo = pasos.filter(p => p.service.train_number === '02212')
    expect(ultimo).toHaveLength(1)
    expect(ultimo[0].exit).toBe('23:53')
    expect(ultimo[0].exit_margin_min).toBeGreaterThan(7)
  })

  test('la ficha del tramo enseña cada tren una vez y la misma cifra en el título y en la frase del otro camino', async ({ page }) => {
    const avisos: string[] = []
    page.on('console', (m) => {
      if (m.type() === 'error' || m.type() === 'warning') avisos.push(m.text())
    })
    await page.goto(`/tramo/${TRAMO}`)
    await abrirHoja(page)
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toBeVisible()
    const n = servicios.passes.length
    expect(n).toBe(analisis.trains)
    const ultimo = servicios.passes.find((p) => p.service.train_number === '06208')!
    expect(ultimo.exit).toBe('23:27')
    expect(ultimo.exit_margin_min).toBeGreaterThan(15)
    await expect(ficha.getByRole('heading', { name: /Trenes que lo recorren/ })).toContainText(`· ${n} el `)
    await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(n)
    await expect(page.getByTestId('lista-servicios').locator('li').filter({ hasText: 'Iryo 06208' })).toHaveCount(1)
    // ningún tren para en los dos extremos: todas las horas son calculadas, y la frase lo dice sin ceros
    await expect(page.getByTestId('tramo-hora-de-paso')).toHaveText('Ninguno para en los dos extremos del tramo: la hora a la que pasan está calculada.')
    // Con el acceso por El Chorro, parte de los trenes puede llegar a Málaga por Bobadilla.
    // El total de la frase sigue contando una sola vez cada tren.
    expect(analisis.without_alternative + analisis.with_alternative).toBe(n)
    expect(analisis.without_alternative).toBeGreaterThan(0)
    expect(analisis.with_alternative).toBeGreaterThan(0)
    const porBobadilla = analisis.groups.filter((g) => g.alternative?.line_ids.includes('bobadilla-el-chorro-malaga'))
    expect(porBobadilla.reduce((suma, g) => suma + g.trains, 0)).toBe(analisis.with_alternative)
    await expect(page.getByTestId('tramo-alternativa')).toContainText(fraseOtroCamino(TRAMO))
    // React avisa en la consola cuando dos renglones de una lista llevan la misma clave
    expect(avisos.filter((a) => /same key/i.test(a))).toEqual([])
  })
})
