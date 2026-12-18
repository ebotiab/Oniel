import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import { indice } from './instantanea.ts'

test('el índice ligero conserva el código y el PK con los dos formatos de la API', () => {
  const nodos = indice.nodes.map((n) => ({
    ...n,
    adif_code: n.adif_code ?? null,
    reference_pk_km: n.reference_pk_km ?? null,
  }))
  const red = composeNetwork(indice, {})
  const previa = composeNetwork({ ...indice, nodes: nodos }, {})
  expect(red.nodes).toEqual(previa.nodes)
  expect(red.nodes.some((n) => n.reference_pk_km === 0)).toBe(true)
  expect(red.nodes.some((n) => n.adif_code === null)).toBe(true)
  expect(red.nodes.some((n) => n.reference_pk_km === null)).toBe(true)
})

test('la instantánea mantiene máximas, longitudes y fuentes coherentes en toda la red', () => {
  const features = indice.segment_features.features.map((f) => ({ id: String(f.id), ...f.properties }))
  for (const line of indice.lines) {
    const segments = features.filter((s) => s.line_id === line.id || line.shared_segment_ids?.includes(s.id))
    expect(segments, line.id).toHaveLength(line.segment_count)
    const speeds = segments.flatMap((s) => s.max_speed_kmh === null ? [] : [s.max_speed_kmh])
    expect(line.max_speed_kmh, line.id).toBe(speeds.length ? Math.max(...speeds) : null)
    // Cada tramo se redondea a metros al exportarlo.
    expect(Math.abs(line.length_km - segments.reduce((sum, s) => sum + s.length_km, 0)), line.id).toBeLessThan(segments.length * 0.001)
    for (const segment of segments) {
      expect(segment.attributes?.tracks.source_id, segment.id).toBeTruthy()
      expect(segment.attributes?.tracks.checked_on, segment.id).toMatch(/^\d{4}-\d{2}-\d{2}$/)
      const power = segment.attributes?.electrification?.value ?? line.electrification
      // La vía de SNCF hasta Portbou conserva la tensión francesa al cruzar la frontera.
      if (line.id === 'portbou-estandar') expect(power, segment.id).toBe('1,5 kV CC')
      else if (line.gauge_mm === 1000) expect(['Sin electrificar', '1,5 kV CC'], segment.id).toContain(power)
      else if (power !== null) expect(['Sin electrificar', '3 kV CC', '25 kV 50 Hz'], segment.id).toContain(power)
    }
  }
})

test('la catenaria de vía métrica empieza en Cudillero y continúa hasta Oviedo', () => {
  const costa = indice.segment_features.features.filter((f) => f.properties.line_id === 'ribadeo-pravia')
  expect(costa).toHaveLength(35)
  expect(costa[30]?.id).toBe('ribadeo-pravia:cudillero:el-pito-pinera')
  for (const [i, tramo] of costa.entries()) {
    expect(tramo.properties.attributes?.electrification?.value, String(tramo.id))
      .toBe(i < 30 ? 'Sin electrificar' : '1,5 kV CC')
  }
  for (const id of ['pravia-trubia', 'oviedo-trubia']) {
    expect(indice.lines.find((l) => l.id === id)?.electrification, id).toBe('1,5 kV CC')
  }
  expect(indice.lines.find((l) => l.id === 'ferrol-ribadeo')?.electrification).toBe('Sin electrificar')
})

for (const caso of [
  { line: 'lav-madrid-barcelona', segment: 'guadalajara-yebes:las-inviernas', speed: 300, power: '25 kV 50 Hz' },
  { line: 'burgos-miranda-vitoria', segment: 'aguja-cambiador-burgos:briviesca', speed: 160, power: '3 kV CC' },
]) {
  test(`${caso.line}: cabecera y tramo corregido con fuente oficial`, async ({ page }) => {
    await page.goto(`/linea/${caso.line}`)
    await expect(page.getByTestId('ficha-linea')).toContainText(`hasta ${caso.speed} km/h`)
    await page.goto(`/tramo/${caso.line}:${caso.segment}`)
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toContainText(`${caso.speed} km/h`)
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía doble')
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(page.getByTestId('tramo-atributo-electrification')).toHaveText(caso.power)
    const sources = page.getByTestId('atributos-fuente')
    await expect(sources).toContainText(/velocidad máxima/i)
    await expect(sources).toContainText('Vías')
    await expect(sources).toContainText('adif-declaracion-red-2026-mapas')
    await expect(sources).toContainText('25 de noviembre de 2026')
  })
}
