import { expect, test } from '@playwright/test'

const linea = 'conv-ourense-santiago'

test('el esquema del interior distingue las cuatro paradas y la referencia de Vedra', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(7)
  for (const nombre of ['A Friela-Maside', 'O Carballiño', 'O Irixo', 'Lalín', 'Coto da Torre', 'A Grandeira']) {
    await expect(esquema).toContainText(nombre)
  }
  const referencia = esquema.getByTestId('esquema-nodo-vedra-rivadulla')
  await expect(referencia).toBeVisible()
  await expect(referencia).toHaveAccessibleName(/Vedra-Rivadulla/)
})

test('el comparador cuenta solo una vez los dos accesos por la misma línea', async ({ page }) => {
  for (const [a, b] of [['ourense', 'santiago'], ['santiago', 'ourense']]) {
    await page.goto('/recorridos/' + a + '/' + b)
    const rutas = page.getByTestId('recorrido')
    await expect(rutas).toHaveCount(2)
    await expect(rutas.first()).toContainText('88,0 km')
    await expect(rutas.nth(1)).toContainText('129,5 km')
    await expect(rutas.nth(1)).toContainText('Recorre dos líneas')
  }
})

test('el Regional de Santiago conserva su número al compartir los dos extremos de la línea @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Los trenes directos se consultan en la API.')
  for (const [a, b, numero, corto] of [['ourense', 'santiago', '12960', '12962'], ['santiago', 'ourense', '12967', '12961']] as const) {
    await page.goto('/recorridos/' + a + '/' + b)
    const rutas = page.getByTestId('recorrido')
    await expect(rutas.nth(1)).toContainText(numero)
    await expect(rutas.nth(1)).not.toContainText(corto)
    await expect(rutas.first()).not.toContainText(numero)
  }
})

test('solo los dos regionales que siguen más allá de O Carballiño alcanzan Lalín @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Hace falta consultar el calendario.')
  for (const date of ['2026-12-18', '2026-12-19', '2026-12-25', '2027-01-24']) {
    for (const [tramo, cortos] of [['a-friela-maside:o-carballino', true], ['o-irixo:lalin', false]] as const) {
      const resp = await request.get('/api/segments/' + linea + ':' + tramo + '/services', { params: { date } })
      expect(resp.ok()).toBe(true)
      const { passes } = await resp.json() as { passes: { service: { train_number: string } }[] }
      const esperados = cortos ? ['12960', '12961', '12962', '12963', '12967', '12968'] : ['12960', '12967']
      expect(passes.map(p => p.service.train_number).sort()).toEqual(esperados)
    }
  }
})
