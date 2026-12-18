import { expect, test } from '@playwright/test'

const linea = 'medina-zamora-sanabria'
const tramoComun = 'lav-olmedo-ourense:aguja-zamora:bif-valorio'
const viajes = [
  ['valladolid-campo-grande', 'puebla-de-sanabria', '18322'],
  ['puebla-de-sanabria', 'valladolid-campo-grande', '18321'],
] as const

test('el esquema conserva el tramo de Valorio entre las dos partes de la vía de Sanabria', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(16)
  await expect(esquema.getByRole('button', { name: /^Tramo Aguja de Zamora – Bifurcación Valorio, 2,4 km, vía única/ })).toBeVisible()
  for (const [id, nombre] of [
    ['castronuno', /^Castronuño, kilómetro 38,6$/],
    ['aguja-zamora', /^Aguja de Zamora, kilómetro 89,9$/],
    ['bif-valorio', /^Bif\. Valorio, kilómetro 92,3$/],
  ] as const) {
    const boton = esquema.getByTestId('esquema-nodo-' + id)
    await expect(boton).toBeVisible()
    await expect(boton).toHaveAccessibleName(nombre)
  }
  for (const nombre of ['Nava del Rey', 'Toro', 'Zamora', 'Carbajales de Alba', 'Puebla de Sanabria']) {
    await expect(esquema).toContainText(nombre)
  }
})

test('los regionales de Valladolid y Puebla solo recorren una vez la vía mixta', async ({ page }) => {
  for (const [a, b] of viajes) {
    await page.goto('/recorridos/' + a + '/' + b)
    const ruta = page.getByTestId('recorrido')
    await expect(ruta).toHaveCount(1)
    await expect(ruta).toContainText('238,2 km')
    await expect(ruta).not.toContainText('Sanabria AV')
  }
})

test('el regional directo pasa por Toro y por Valorio en los dos sentidos @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Los trenes directos se consultan en la API.')
  for (const [a, b, tren] of viajes) {
    await page.goto('/recorridos/' + a + '/' + b)
    await expect(page.getByTestId('recorrido').first()).toContainText(tren)
  }
})

test('los regionales comparten la vía de Valorio con la alta velocidad y no circulan las mismas fiestas @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Hace falta consultar el calendario de los dos trenes.')
  for (const [date, esperados] of [
    ['2026-12-18', ['18321', '18322']],
    ['2026-12-24', ['18321']],
    ['2026-12-25', ['18322']],
    ['2026-12-31', ['18321']],
    ['2027-01-01', ['18322']],
    ['2027-01-24', ['18321', '18322']],
  ] as const) {
    for (const tramo of [linea + ':castronuno:toro', tramoComun, linea + ':linarejos-pedroso:puebla-de-sanabria']) {
      const r = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
      expect(r.ok()).toBe(true)
      const { passes } = await r.json() as { passes: { service: { train_number: string } }[] }
      const numeros = passes.map(p => p.service.train_number)
      expect(numeros.filter(n => n === '18321' || n === '18322').sort()).toEqual(esperados)
      if (tramo === tramoComun) expect(numeros.length).toBeGreaterThan(esperados.length)
      else expect(numeros).toHaveLength(esperados.length)
    }
  }
})
