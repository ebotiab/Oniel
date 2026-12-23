import { expect, test } from '@playwright/test'
import type { SegmentServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'

/** El campo del buscador: en escritorio está a la vista; en el móvil lo despliega la lupa. */
async function abrirBuscador(page: import('@playwright/test').Page) {
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  return page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
}

test.describe('La línea de alta velocidad Albacete – Alicante', () => {
  test('el buscador lleva a Alicante y su ficha dice a dónde se llega sin cambiar de tren', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    const campo = await abrirBuscador(page)
    await campo.fill('alicante')
    const primero = page.getByRole('option').first()
    await expect(primero).toContainText('Alicante/Alacant-Terminal')
    await expect(primero).toContainText('Estación')
    await campo.press('Enter')
    await expect(page).toHaveURL(/\/nodo\/alicante-terminal$/)
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Alicante/Alacant-Terminal' })).toBeVisible()
    await expect(ficha).toContainText('La estación de Alicante es una terminal.')
    await expect(ficha).toContainText('Los trenes de València que siguen hacia Elx invierten aquí la marcha.')
    await expect(ficha).toContainText('Alicante – El Reguerón por Elx')
    await expect(ficha).toContainText('Albacete-Los Llanos')
    await expect(ficha).toContainText('Madrid-Chamartín')
  })

  test('la línea tiene su ficha, con las dos bifurcaciones y sus estaciones en el esquema', async ({ page }) => {
    await page.goto('/linea/lav-albacete-alicante')
    await expect(page.getByRole('heading', { name: 'Línea de alta velocidad Albacete – Alicante' })).toBeVisible()
    await expect(page.locator('body')).toContainText('El ramal por el que la alta velocidad llega a Albacete y a Alicante')
    const esquema = page.getByTestId('esquema')
    await expect(esquema).toContainText('Bif. Albacete')
    await expect(esquema).toContainText('Albacete-Los Llanos')
    await expect(esquema).toContainText('Villena Alta Velocidad')
    await expect(esquema).toContainText('Bif. Murcia')
    await expect(esquema).toContainText('Alicante/Alacant-Terminal')
  })

  test('al sur de Albacete la ficha dice que la protección del tren no está publicada', async ({ page }) => {
    await page.goto('/tramo/lav-albacete-alicante:albacete-los-llanos:chinchilla-av')
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toBeVisible()
    // El lunes 21 no pasa Iryo por aquí. El contraste con la API conserva los dos del viernes 18.
    await expect(page.getByTestId('tramo-operadores')).toHaveText('Renfe Viajeros 34 · Ouigo España 8')
    await expect(page.getByTestId('tramo-operadores-no-oficiales')).toHaveCount(0)
    await expect(ficha.getByTestId('horario-parcial')).toHaveCount(0)
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('Sin dato publicado')
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('De control automático')
  })

  test('el comparador enseña los dos caminos de Madrid a Albacete', async ({ page }) => {
    await page.goto('/recorridos/madrid-puerta-de-atocha/albacete-los-llanos')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.first()).toBeVisible()
    // el convencional es más corto; el de alta velocidad, por Cuenca, más rápido
    await expect(recorridos.nth(0)).toContainText('Por Alcázar de San Juan')
    await expect(recorridos.nth(0)).toContainText('277,6 km · 1 h 46 min sin paradas')
    await expect(recorridos.nth(1).locator('.recorrido-titulo')).toHaveText('Por Cuenca')
    await expect(recorridos.nth(1)).toContainText('313,8 km · 1 h 6 min sin paradas')
    await expect(recorridos.nth(1)).toContainText('Pasa por Cuenca.')
  })

  test('el comparador encuentra Madrid – Alicante por Cuenca y Albacete', async ({ page }) => {
    await page.goto('/recorridos/madrid-puerta-de-atocha/alicante-terminal')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.first()).toBeVisible()
    // el primero, más corto, junta la línea convencional hasta Albacete con la alta velocidad
    // desde allí; la alta velocidad por Cuenca también aparece entre los visibles
    const porCuenca = recorridos.filter({ hasText: 'Villena Alta Velocidad' }).filter({ hasText: 'Por Cuenca' })
    await expect(porCuenca.locator('.recorrido-titulo')).toContainText('Por Cuenca')
    await expect(porCuenca).toContainText('478,7 km · 1 h 42 min sin paradas')
    await expect(porCuenca).toContainText('Pasa por Cuenca, Albacete y Villena Alta Velocidad.')
    await expect(porCuenca).toContainText('Recorre tres líneas')
  })
})

test('los tramos conservan sus recuentos del 18 de diciembre y los del 15 de enero', { tag: '@api' }, async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El contraste por fecha necesita la API.')
  const tramos = [
    ['lav-albacete-alicante:albacete-los-llanos:chinchilla-av', 34, 2, 8, 31, 0, 8],
    ['lav-madrid-valencia:madrid-chamartin:paso-bajo-atocha', 56, 16, 18, 53, 16, 18],
    ['lav-madrid-valencia:horcajada:cuenca-fernando-zobel', 68, 16, 18, 65, 16, 18],
    ['baipas-zaragoza:bif-moncasi:bif-canal-imperial', 19, 11, 4, 15, 11, 4],
    ['lav-madrid-barcelona:bif-moncasi:bif-cambiador-zaragoza', 50, 19, 10, 44, 19, 10],
    ['lav-madrid-barcelona:calatayud:bif-plasencia-de-jalon', 81, 30, 14, 71, 30, 14],
    // El fichero del 19 deja de ofrecer otros diez trenes el 15 de enero
    // entre Madrid y Andalucía. En ambas fechas se cuentan los AVE 02082 y 02193 una
    // sola vez, aunque se vendan también como enlaces con el autobús a Algeciras.
    ['lav-madrid-sevilla:adamuz:cordoba', 66, 28, 8, 67, 28, 8],
    ['lav-madrid-sevilla:bif-yeles:bif-la-sagra', 118, 28, 8, 119, 28, 8],
    ['lav-madrid-sevilla:cordoba:bif-malaga', 88, 28, 8, 89, 28, 8],
  ] as const
  for (const [id, renfeDic, iryoDic, ouigoDic, renfeEne, iryoEne, ouigoEne] of tramos) {
    for (const [date, renfe, iryo, ouigo] of [['2026-12-18', renfeDic, iryoDic, ouigoDic], ['2027-01-15', renfeEne, iryoEne, ouigoEne]] as const) {
      const respuesta = await request.get('/api/segments/' + id + '/services', { params: { date } })
      expect(respuesta.ok()).toBe(true)
      const datos = await respuesta.json() as SegmentServicesOut
      expect(datos.date).toBe(date)
      const operadores = datos.passes.map((p) => p.service.operator_id)
      expect(operadores.filter((o) => o === 'renfe')).toHaveLength(renfe)
      expect(operadores.filter((o) => o === 'iryo')).toHaveLength(iryo)
      expect(operadores.filter((o) => o === 'ouigo')).toHaveLength(ouigo)
      expect(operadores).toHaveLength(renfe + iryo + ouigo)
      if (id.startsWith('lav-madrid-sevilla:')) {
        const numeros = datos.passes.map((p) => p.service.train_number)
        expect(numeros.filter((n) => n === '02082' || n === '02193').sort()).toEqual(['02082', '02193'])
        expect(numeros).not.toContain('09331')
        expect(numeros).not.toContain('09366')
      }
    }
  }
  // El viernes de enero circulan Renfe y Ouigo al sur de Albacete.
  await page.route('**/api/coverage', (route) => route.fulfill({ json: { ...cobertura, reference_date: '2027-01-15' } }))
  await Promise.all([page.waitForResponse('**/api/lines'), page.waitForResponse('**/api/coverage'), page.goto('/')])
  await expect(page.getByTestId('vista-red')).toBeVisible()
  await page.goto(new URL('#/tramo/' + tramos[0][0], page.url()).href)
  await expect(page.getByTestId('tramo-operadores')).toHaveText('Renfe Viajeros 31 · Ouigo España 8')
  await expect(page.getByTestId('tramo-operadores-no-oficiales')).toHaveCount(0)
})
