import { expect, test } from '@playwright/test'

const linea = 'zafra-huelva'
const norte = linea + ':bif-zafra:fregenal-de-la-sierra'
const sur = linea + ':gibraleon:aguja-huelva'

test('el esquema de la 512 empieza y termina en las agujas comunes', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(12)
  for (const nombre of ['Fregenal de la Sierra', 'Jabugo-Galaroza', 'Calañas', 'Gibraleón']) {
    await expect(esquema).toContainText(nombre)
  }
  await expect(esquema.getByTestId('esquema-nodo-bif-zafra')).toHaveAccessibleName(/Bif\. de Zafra/)
  await expect(esquema.getByTestId('esquema-nodo-aguja-huelva')).toHaveAccessibleName(/Aguja de Huelva-Mercancías/)
})

test('los dos sentidos incluyen el acceso desde Zafra y la entrada a Huelva', async ({ page }) => {
  for (const [de, a] of [['zafra', 'huelva'], ['huelva', 'zafra']]) {
    await page.goto('/recorridos/' + de + '/' + a)
    const ruta = page.getByTestId('recorrido')
    await expect(ruta).toHaveCount(2)
    await expect(ruta.first()).toContainText('185,5 km')
    await expect(ruta.first().getByTestId('recorrido-inversion')).toHaveCount(0)
    await expect(ruta.last()).toContainText('290,7 km')
    await expect(ruta.last().getByTestId('recorrido-inversion')).toContainText('Sevilla-Santa Justa')
  }
})

test('el lunes los dos regionales de Jabugo terminan antes de Zafra @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se consulta el detalle de los pasos.')
  const lista = page.getByTestId('lista-servicios')
  for (const tramo of [norte, sur]) {
    await page.goto('/tramo/' + tramo)
    await expect(page.getByTestId('detalle-tramo')).toContainText(tramo === norte ? 'Fregenal' : 'Gibraleón')
    await expect(lista.locator('li')).toHaveCount(tramo === norte ? 0 : 2)
    if (tramo === sur) {
      await expect(lista).toContainText('13089')
      await expect(lista).toContainText('13084')
      await expect(lista).not.toContainText('13086')
    }
  }
})

test('el 13089 cambia de término y se respetan las excepciones de Navidad y Año Nuevo @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El desglose por fecha necesita la API.')
  for (const [date, largos, cortos] of [
    ['2026-12-18', ['13086', '13089'], ['13084']],
    ['2026-12-19', ['13086', '13087'], ['13089']],
    ['2026-12-20', ['13086', '13087'], ['13084', '13089']],
    ['2026-12-21', [], ['13084', '13089']],
    ['2026-12-25', ['13086', '13089'], []],
    ['2027-01-01', ['13086', '13089'], []],
    ['2027-01-24', ['13086', '13087'], ['13084', '13089']],
  ] as const) {
    for (const tramo of [norte, sur]) {
      const respuesta = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
      expect(respuesta.ok()).toBe(true)
      const { passes } = await respuesta.json() as { passes: { service: { train_number: string } }[] }
      const esperados = tramo === norte ? [...largos] : [...largos, ...cortos]
      expect(passes.map(p => p.service.train_number).sort()).toEqual(esperados.sort())
    }
  }
})
