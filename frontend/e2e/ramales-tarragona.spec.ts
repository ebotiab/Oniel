import { expect, test } from '@playwright/test'
import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { cobertura, indice } from './instantanea.ts'

const aldea = 'l-aldea-amposta-tortosa'
const tortosa = 'tortosa-l-aldea:tortosa:campredo'
const acceso = 'tortosa-l-aldea:campredo:' + aldea
const salou = 'salou-tarragona:salou-port-aventura:tarragona'

for (const [ramal, cabecera, empalme, paradas] of [
  ['tortosa-l-aldea', 'Tortosa', aldea, ['Tortosa', 'Campredó', "L'Aldea"]],
  ['salou-tarragona', 'Salou-Port Aventura', 'tarragona', ['Salou-Port Aventura', 'Tarragona']],
] as const) {
  test('el esquema de ' + cabecera + ' llega a su estación de enlace', async ({ page }) => {
    await page.goto('/linea/' + ramal)
    const esquema = page.getByTestId('esquema')
    for (const parada of paradas) await expect(esquema).toContainText(parada)
    await page.goto('/nodo/' + empalme)
    await expect(page.getByTestId('detalle-nodo')).toContainText(cabecera)
  })
}

test('la búsqueda sin tilde lleva al apeadero de Campredó', async ({ page }) => {
  await page.goto('/')
  const abrir = page.getByTestId('buscador-abrir')
  await expect(page.getByTestId('vista-red')).toBeVisible()
  if (await abrir.isVisible()) await abrir.click()
  await page.getByRole('combobox', { name: 'Buscar una estación o una línea' }).fill('campredo')
  await page.getByRole('option').filter({ hasText: 'Campredó' }).first().click()
  await expect(page).toHaveURL(/\/nodo\/campredo$/)
  const ficha = page.getByTestId('detalle-nodo')
  await expect(ficha.getByRole('heading', { name: 'Campredó', exact: true })).toBeVisible()
  await expect(ficha).toContainText('Tortosa')
})

test('dos pasos por Campredó y un solo tren a Vinaròs', async ({ page }) => {
  await page.goto('/tramo/' + acceso)
  const ficha = page.getByTestId('detalle-tramo')
  await expect(ficha).toBeVisible()
  await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
  if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
    const lista = page.getByTestId('lista-servicios').locator('li')
    const doble18093 = cobertura.reference_date === '2026-12-28' || cobertura.reference_date === '2027-01-15'
    await expect(lista).toHaveCount(doble18093 ? 28 : 29)
    for (const tren of doble18093 ? ['18054', '18055', '18093', '18096'] : ['18054', '18055', '18096']) {
      const fila = lista.filter({ hasText: tren })
      await expect(fila).toHaveCount(1)
      const pasos = fila.getByTestId('intervalo-de-paso')
      await expect(pasos).toHaveCount(2)
      const etiquetas = await pasos.locator('.suave').allTextContents()
      expect(etiquetas[0].split(' → ')).toEqual(etiquetas[1].split(' → ').reverse())
    }
  }
})

test('en Salou circulan los regionales de la R17', async ({ page }) => {
  await page.goto('/tramo/' + salou)
  await expect(page.getByTestId('detalle-tramo')).toBeVisible()
  const lista = page.getByTestId('lista-servicios').locator('li')
  await expect(lista.first()).toBeVisible()
  if (['2026-12-18', '2026-12-21', '2026-12-28', '2027-01-15'].some(dia => dia === cobertura.reference_date)) {
    await expect(lista).toHaveCount(6)
    await expect(lista.filter({ hasText: /152(?:1\d|2[0-5])/ })).toHaveCount(0)
  }
})

test('los trenes de ambos ramales antes y después del plan de obras', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el calendario se contrasta con la API')
  const consultar = async (id: string, date: string) => {
    const res = await request.get('/api/segments/' + id + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    return await res.json() as SegmentServicesOut
  }
  for (const [date, trenes, dobles] of [
    ['2026-12-18', 29, ['18054', '18055', '18096']],
    ['2026-12-19', 28, ['18054', '18055', '18096']],
    ['2026-12-20', 28, ['18054', '18055', '18096']],
    ['2026-12-23', 28, ['18054', '18055', '18093', '18096']],
    ['2027-01-15', 28, ['18054', '18055', '18093', '18096']],
  ] as const) {
    const r17 = await consultar(salou, date)
    expect(r17.passes).toHaveLength(6)
    expect(r17.passes.every((p) => !/^152(?:1\d|2[0-5])$/.test(p.service.train_number))).toBe(true)
    expect(new Set(r17.passes.map((p) => p.km_increasing))).toEqual(new Set([true, false]))
    for (const id of [tortosa, acceso]) {
      const datos = await consultar(id, date)
      expect(Object.values(datos.counts).reduce((a, b) => a + b)).toBe(trenes)
      expect(new Set(datos.passes.map((p) => p.service.id)).size).toBe(trenes)
      const vuelven = datos.passes.filter((p) => p.later_passes?.length)
      expect(vuelven.map((p) => p.service.train_number).sort()).toEqual(dobles)
      for (const paso of vuelven) {
        expect(paso.km_increasing).toBe(false)
        expect(paso.later_passes?.map((q) => q.km_increasing)).toEqual([true])
      }
    }
  }
})

test('la R16 y la R17 solo admiten el viaje en tren en Sant Vicenç durante el plan', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Las fechas del plan requieren la API.')
  const salidas: Record<string, string> = {
    '18121': '06:49', '18123': '08:19', '18125': '12:19', '18127': '14:19', '18129': '15:49',
    '18131': '17:19', '18133': '18:49', '18055': '20:19', '18135': '21:49',
    '15061': '09:19', '15063': '11:19', '15065': '13:19',
  }
  const llegadas: Record<string, string> = {
    '18120': '07:22', '18054': '08:49', '18122': '10:49', '18124': '12:49', '18126': '14:49',
    '18128': '16:49', '18130': '18:19', '18132': '19:49', '18134': '21:19',
    '15060': '11:49', '15062': '13:49', '15064': '22:19',
  }
  const numeros = [...Object.keys(salidas), ...Object.keys(llegadas)].sort()
  for (let dia = 15; dia <= 22; dia++) {
    const date = '2026-12-' + dia
    const res = await request.get('/api/nodes/sant-vicenc-de-calders/services', { params: { date } })
    expect(res.ok()).toBe(true)
    const nodo = await res.json() as NodeServicesOut
    const llamadas = nodo.calls.filter((c) => numeros.includes(c.train_number))
    expect(llamadas.map((c) => c.train_number).sort()).toEqual(numeros)
    for (const c of llamadas) {
      const n = c.train_number
      if (dia === 22) {
        expect([c.boards, c.alights]).toEqual([true, true])
        expect([c.origin_name, c.destination_name]).toContain('Barcelona-Estació de França')
      } else if (n in salidas) {
        expect([c.boards, c.alights, c.arrival, c.departure]).toEqual([true, false, null, salidas[n]])
        expect(c.origin_name).toBe('Sant Vicenç de Calders')
      } else {
        expect([c.boards, c.alights, c.arrival, c.departure]).toEqual([false, true, llegadas[n], null])
        expect(c.destination_name).toBe('Sant Vicenç de Calders')
      }
    }
  }
})

test('los cierres durante las obras usan la hora del tren en Sant Vicenç', { tag: '@api' }, async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'La simulación requiere la API.')
  const tramo = 'tarragona-barcelona:torredembarra:sant-vicenc-de-calders'
  for (const [fecha, horas, numero, hora] of [
    ['2026-12-15', '06:45-06:58', '18121', '06:49'],
    ['2026-12-21', '07:15-07:25', '18120', '07:22'],
  ] as const) {
    await page.goto('/tramo/' + tramo + '/cierre/' + fecha + '/' + horas)
    const tren = page.getByTestId('sim-resultado').locator('li').filter({ hasText: numero })
    await expect(tren).toHaveCount(1)
    await expect(tren).toContainText(hora)
  }
})

test('la R16 respeta las excepciones del 24 y 25 sin repetirlas el 31 y el 1', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'El calendario requiere la API.')
  for (const [date, count, omitted] of [
    ['2026-12-23', 28, null],
    ['2026-12-24', 26, '18135'],
    ['2026-12-25', 26, '18120'],
    ['2026-12-26', 27, null],
    ['2026-12-31', 27, null],
    ['2027-01-01', 27, null],
  ] as const) {
    for (const id of [tortosa, acceso]) {
      const res = await request.get('/api/segments/' + id + '/services', { params: { date } })
      expect(res.ok()).toBe(true)
      const data = await res.json() as SegmentServicesOut
      const trains = data.passes.map(p => p.service.train_number)
      expect(Object.values(data.counts).reduce((a, b) => a + b)).toBe(count)
      expect(new Set(trains).size).toBe(count)
      for (const number of ['18120', '18121', '18134', '18135', '35869', '35968']) {
        expect(trains.filter(n => n === number)).toHaveLength(number === omitted ? 0 : 1)
      }
    }
  }
})

test('el ramal de Tortosa se une al corredor en el mismo punto de L’Aldea', () => {
  const contorno = (id: string) => {
    const tramo = indice.segment_features.features.find(f => f.id === id)
    if (tramo?.geometry.type !== 'LineString') throw new Error(id)
    return tramo.geometry.coordinates
  }
  const estacion = contorno(acceso).at(-1)
  expect(estacion).toEqual([0.614278, 40.753716])
  const costa = 'valencia-castello-tarragona:'
  expect(contorno(costa + 'ulldecona-alcanar-la-senia:' + aldea).at(-1)).toEqual(estacion)
  expect(contorno(costa + aldea + ':camarles-deltebre')[0]).toEqual(estacion)
})
