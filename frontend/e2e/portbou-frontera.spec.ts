import { expect, test } from '@playwright/test'
import type { SegmentServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'

const accesos = [
  ['iberico', 'ibérico', 'Automático de vía única', 'renfe', 12],
  ['estandar', 'estándar', 'Automático luminoso (BAL)', 'sncf', 14],
] as const

for (const [id, ancho, bloqueo, operador, cuenta] of accesos) {
  const linea = 'portbou-' + id
  const tramo = linea + ':portbou:frontera-' + linea
  test('el esquema de Portbou en ancho ' + ancho + ' termina en la frontera', async ({ page }) => {
    await page.goto('/linea/' + linea)
    const esquema = page.getByTestId('esquema')
    await expect(esquema).toContainText('Portbou')
    await expect(esquema.locator('[data-trazo="via-unica"]')).toHaveCount(1)
    await expect(esquema.locator('[data-trazo="alta-velocidad"]')).toHaveCount(0)
    await expect(esquema).toContainText('Frontera de Portbou en ancho ' + ancho)
    await page.goto('/tramo/' + tramo)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await expect(page.getByTestId('tramo-tipo')).toHaveText('Línea convencional, vía única')
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText(bloqueo)
    await expect(page.getByTestId('tramo-atributo-electrification')).toHaveText(ancho === 'estándar' ? '1,5 kV CC' : '3 kV CC')
    if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
      const lista = page.getByTestId('lista-servicios').locator('li')
      const cambio = cobertura.reference_date === '2026-12-18' && operador === 'sncf'
      await expect(lista).toHaveCount(cambio ? 13 : cuenta)
      await expect(lista.filter({ hasText: operador === 'renfe' ? '15900' : '86964' })).toHaveCount(1)
      await expect(lista.filter({ hasText: operador === 'renfe' ? '86964' : '15900' })).toHaveCount(0)
      await expect(lista.filter({ hasText: /459960|459973|459989/ })).toHaveCount(0)
      for (const numero of ['86960', '86989']) {
        await expect(lista.filter({ hasText: numero })).toHaveCount(operador === 'sncf' && (numero === '86960' || !cambio) ? 1 : 0)
      }
    }
  })

  test('las idas y vueltas de Portbou en ancho ' + ancho, { tag: '@api' }, async ({ request }) => {
    test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
    for (const [date, regionales, ter] of [
      ['2026-12-11', 12, 14],
      ['2026-12-17', 12, 14],
      ['2026-12-18', 12, 13],
      ['2026-12-19', 10, 15],
      ['2026-12-20', 9, 9],
      ['2027-01-15', 12, 14],
    ] as const) {
      const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
      expect(res.ok()).toBe(true)
      const datos = await res.json() as SegmentServicesOut
      const trenes = operador === 'renfe' ? regionales : ter
      expect(datos.passes).toHaveLength(trenes)
      expect(Object.values(datos.counts).reduce((a, b) => a + b)).toBe(trenes)
      expect(new Set(datos.passes.map((p) => p.km_increasing))).toEqual(new Set([true, false]))
      expect(new Set(datos.passes.map((p) => p.service.operator_id))).toEqual(new Set([operador]))
      const numeros = new Set(datos.passes.map((p) => p.service.train_number))
      expect(numeros.size).toBe(trenes)
      for (const bus of ['459960', '459973', '459989']) expect(numeros.has(bus)).toBe(false)
      if (operador === 'sncf' && (date === '2026-12-17' || date === '2027-01-15')) {
        expect(numeros.has('86960')).toBe(true)
        expect(numeros.has('86989')).toBe(true)
      }
      if (operador === 'sncf' && date === '2026-12-18') {
        expect([...numeros].sort()).toEqual([
          '86960', '86964', '86967', '86969', '86979', '86981', '86983',
          '86985', '86987', '86990', '86992', '86994', '86996',
        ])
      }
      if (operador === 'sncf' && date === '2026-12-20') {
        expect([...numeros].sort()).toEqual([
          '86966', '86971', '86977', '86978', '86979', '86985', '86992', '86994', '86998',
        ])
      }
      expect(datos.passes.every((p) => p.service.product === (operador === 'renfe' ? 'Regional' : 'TER'))).toBe(true)
    }
    if (operador === 'sncf') {
      for (const [date, ter] of [
        ['2026-12-22', [
          '86960', '86964', '86967', '86969', '86979', '86981',
          '86983', '86987', '86989', '86990', '86992', '86996',
        ]],
        ['2026-12-23', []],
      ] as const) {
        const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
        expect(res.ok()).toBe(true)
        const datos = await res.json() as SegmentServicesOut
        expect(datos.passes.map((p) => p.service.train_number).sort()).toEqual(ter)
        expect(datos.passes.every((p) => p.service.operator_id === 'sncf' && p.service.product === 'TER')).toBe(true)
        expect(datos.missing_operator_ids ?? []).toEqual(date === '2026-12-23' ? ['sncf'] : [])
        expect(datos.partial_operator_ids ?? []).not.toContain('sncf')
      }
    }
  })
}

test('Cerbère aparece una sola vez entre los destinos de Portbou', async ({ page }) => {
  await page.goto('/nodo/portbou')
  const lista = page.getByTestId('lista-destinos')
  await expect(lista).toBeAttached()
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  const abrir = page.getByTestId('destinos-ver-todos')
  if (await abrir.isVisible()) await abrir.click()
  const destino = lista.locator('li').filter({ hasText: 'Cerbère' })
  if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
    await expect(destino).toHaveCount(1)
    await expect(destino).toContainText('12 trenes')
    await expect(destino).toContainText('Regional')
    await expect(destino).toContainText('TER')
  }
})

test('las dos vías de Portbou son convencionales y la del Pertús es de alta velocidad', async ({ page }) => {
  await page.goto('/cobertura')
  const lineas = page.getByTestId('cobertura-lineas')
  const convencional = lineas.getByRole('region', { name: 'Línea convencional' })
  for (const [id, ancho] of accesos) {
    await expect(convencional.getByTestId('cobertura-linea-portbou-' + id)).toHaveText('Portbou a la frontera en ancho ' + ancho)
  }
  const alta = lineas.getByRole('region', { name: 'Alta velocidad' })
  for (const linea of ['llers-frontera-pertus', 'lav-plasencia-badajoz', 'eje-atlantico']) {
    await expect(alta.getByTestId('cobertura-linea-' + linea)).toBeVisible()
  }
})

test('el 23 de diciembre falta el horario del TER de Portbou tras la anulación', { tag: '@api' }, async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el cierre por fecha necesita la API')
  await page.goto('/tramo/portbou-estandar:portbou:frontera-portbou-estandar/cierre/2026-12-23/13:30-14:00')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado.getByTestId('horario-parcial')).toContainText('Horario no disponible para SNCF Voyageurs')
  await expect(resultado).toContainText('no permiten determinar cuántos trenes')
  await expect(resultado).not.toContainText('0 trenes afectados')
  await expect(resultado).not.toContainText('86983')
})
