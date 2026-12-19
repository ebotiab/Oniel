import { expect, test } from '@playwright/test'

const linea = 'cordoba-sevilla-convencional'
const higueron = linea + ':el-higueron:villarrubia-de-cordoba'
const palma = linea + ':posadas:palma-del-rio'
const lora = linea + ':penaflor:lora-del-rio'
const sur = linea + ':aguja-los-rosales:majarabique-estacion'

test('la 400 pasa por Lora y distingue en Los Rosales el andén de la 516', async ({ page }) => {
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(12)
  for (const nombre of ['Villarrubia de Córdoba', 'Posadas', 'Palma del Río', 'Peñaflor', 'Lora del Río']) {
    await expect(esquema).toContainText(nombre)
  }
  await expect(esquema.getByTestId('esquema-nodo-rosales-400')).toHaveAccessibleName(/Los Rosales, vía de Lora/)
  await expect(esquema.getByTestId('esquema-nodo-los-rosales')).toHaveCount(0)
})

test('la alta velocidad y la convencional por Palma del Río se distinguen en ambos sentidos', async ({ page }) => {
  for (const [de, a] of [['cordoba', 'sevilla-santa-justa'], ['sevilla-santa-justa', 'cordoba']]) {
    await page.goto('/recorridos/' + de + '/' + a)
    const opciones = page.getByTestId('recorrido')
    await expect(opciones).toHaveCount(3)
    const cambio = opciones.filter({ hasText: 'Por el cambiador de Majarabique' })
    const lav = opciones.filter({ hasText: 'Por la alta velocidad' })
    for (const opcion of [cambio, lav]) {
      await expect(opcion).toContainText('126,6 km')
      await expect(opcion).not.toContainText('Palma del Río')
    }
    await expect(cambio).toContainText('3 trenes directos')
    await expect(lav).not.toContainText('Majarabique')
    await expect(opciones.last()).toContainText('129,3 km')
    await expect(opciones.last()).toContainText('Palma del Río')
  }
})

test('a partir de la aguja de Los Rosales se suman los dos regionales de Mérida', async ({ page }) => {
  const lista = page.getByTestId('lista-servicios')
  for (const id of [lora, sur]) {
    await page.goto('/tramo/' + id)
    await expect(lista).toContainText('13015')
    await expect(lista).not.toContainText('38015')
    await expect(lista.locator('li')).toHaveCount(id === lora ? 14 : 16)
    for (const numero of ['18773', '18779']) {
      if (id === lora) await expect(lista).not.toContainText(numero)
      else await expect(lista).toContainText(numero)
    }
  }
})

test('los servicios de Proximidad cambian en festivos y la tarifa de Cádiz no suma otro tren @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El desglose por fecha necesita la API.')
  for (const date of ['2026-12-18', '2026-12-19', '2026-12-25', '2027-01-01', '2027-01-06', '2027-01-24']) {
    const viernes = date === '2026-12-18'
    for (const [tramo, cantidad] of [[higueron, viernes ? 38 : 28], [palma, viernes ? 22 : 18], [lora, viernes ? 14 : 12], [sur, viernes ? 16 : 14]] as const) {
      const respuesta = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
      expect(respuesta.ok()).toBe(true)
      const { passes } = await respuesta.json() as { passes: { service: { train_number: string } }[] }
      const numeros = passes.map(p => p.service.train_number)
      expect(numeros).toHaveLength(cantidad)
      expect(new Set(numeros).size).toBe(cantidad)
      expect(numeros).toContain('13015')
      expect(numeros).not.toContain('38015')
      expect(numeros.includes('13201')).toBe(viernes && [higueron, palma].includes(tramo))
      expect(numeros.includes('13203')).toBe([higueron, palma].includes(tramo))
    }
  }
})
