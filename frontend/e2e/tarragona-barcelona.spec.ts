import { expect, test } from '@playwright/test'
import { trenesDirectos } from '../src/app/recorridos.ts'
import type { NodeServicesOut, SegmentServicesOut, ServiceHistoryOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'

/** El campo del buscador: en escritorio está a la vista; en el móvil lo despliega la lupa. */
async function abrirBuscador(page: import('@playwright/test').Page) {
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  return page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
}

const LINEA = 'tarragona-barcelona'
const enObras = cobertura.reference_date !== null && cobertura.reference_date >= '2026-12-15' && cobertura.reference_date <= '2026-12-21'

test.describe('La línea Tarragona – Vilanova i la Geltrú – Barcelona', () => {
  test('la línea tiene su ficha, con Tarragona, Sant Vicenç y Barcelona-Sants en el esquema', async ({ page }) => {
    await page.goto(`/linea/${LINEA}`)
    await expect(page.getByRole('heading', { name: 'Línea convencional Tarragona – Vilanova i la Geltrú – Barcelona' })).toBeVisible()
    await expect(page.locator('body')).toContainText('Une Tarragona con Barcelona por la costa')
    const esquema = page.getByTestId('esquema')
    for (const estacion of ['Bif. La Feredat', 'Tarragona', 'Sant Vicenç de Calders', 'Vilanova i la Geltrú', 'Barcelona-Sants']) {
      await expect(esquema).toContainText(estacion)
    }
  })

  for (const [texto, nombre, id] of [
    ['tarragona', 'Tarragona', 'tarragona'],
    ['vilanova', 'Vilanova i la Geltrú', 'vilanova-i-la-geltru'],
  ]) {
    test(`el buscador lleva a ${nombre}`, async ({ page }) => {
      await page.goto('/')
      await expect(page.getByTestId('vista-red')).toBeVisible()
      const campo = await abrirBuscador(page)
      await campo.fill(texto)
      const opcion = page.getByRole('option').filter({ hasText: new RegExp(`^${nombre}`) }).filter({ hasText: 'Estación' }).first()
      await expect(opcion).toBeVisible()
      await opcion.click()
      await expect(page).toHaveURL(new RegExp(`/nodo/${id}$`))
      const ficha = page.getByTestId('detalle-nodo')
      await expect(ficha.getByRole('heading', { name: nombre, exact: true })).toBeVisible()
      const ampliar = page.getByRole('button', { name: 'Ampliar el panel' })
      if (await ampliar.isVisible()) await ampliar.click()
      const destinos = ficha.getByTestId('destinos-directos')
      if (enObras && texto === 'vilanova') {
        await expect(destinos).toContainText('Ningún tren con viajeros sale de aquí')
        await expect(destinos).not.toContainText('Barcelona-Sants')
        await expect(destinos).not.toContainText('Tortosa')
      } else {
        // En Tarragona quedan los directos a Barcelona por Vilafranca.
        await expect(destinos.getByTestId('lista-destinos')).toBeVisible()
        const todos = destinos.getByTestId('destinos-ver-todos')
        if (await todos.isVisible()) await todos.click()
        await expect(destinos).toContainText('Barcelona-Sants')
        await expect(destinos).toContainText('Tortosa')
      }
    })
  }

  test('de La Feredat ya no sale una conexión a trazos hacia la costa: sale esta línea', async ({ page }) => {
    await page.goto('/nodo/bif-la-feredat')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Bifurcación La Feredat' })).toBeVisible()
    await expect(ficha).not.toContainText('Línea convencional por Tarragona y la costa')
    await expect(ficha).toContainText('Tarragona – Vilanova i la Geltrú – Barcelona')
  })

  test('desde Sant Vicenç de Calders se ven las líneas de Vilafranca y de Valls', async ({ page }) => {
    await page.goto('/nodo/sant-vicenc-de-calders')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Sant Vicenç de Calders' })).toBeVisible()
    await expect(ficha).toContainText('Lleida – Sant Vicenç de Calders por Valls')
    await expect(ficha).toContainText('Vilafranca del Penedès')
  })

  test('el enlace de La Feredat es de vía única; el resto, de vía doble con ASFA', async ({ page }) => {
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    await page.goto(`/tramo/${LINEA}:bif-la-feredat:bif-vila-seca`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    if (await asa.isVisible()) await asa.click()
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
    await page.goto(`/tramo/${LINEA}:sant-vicenc-de-calders:vilanova-i-la-geltru`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    if (await asa.isVisible()) await asa.click()
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía doble')
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
  })

  test('el comparador da València – Barcelona por la costa hasta Sants', async ({ page }) => {
    await page.goto('/recorridos/valencia-estacio-del-nord/barcelona-sants')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.first()).toBeVisible()
    await expect(recorridos.first()).toContainText('346,0 km')
    await expect(recorridos.first()).toContainText('Recorre dos líneas')
    await expect(recorridos.first()).toContainText('Vilanova i la Geltrú')
    await expect(recorridos.first().getByTestId('recorrido-trenes')).toContainText(
      enObras ? /^(Ningún tren directo en el horario del|Sin tren directo en los horarios disponibles el) / : /\d+ (tren directo|trenes directos) en el horario del /,
    )

    await page.goto('/recorridos/tarragona/barcelona-sants')
    await expect(recorridos.first()).toContainText('84,4 km')
    await expect(recorridos.first().getByTestId('recorrido-trenes')).toContainText(
      enObras ? /^(Ningún tren directo en el horario del|Sin tren directo en los horarios disponibles el) / : /\d+ (tren directo|trenes directos) en el horario del /,
    )
  })
})

test('en las obras no se asignan los trenes de Vilafranca a la vía de Vilanova', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el contraste de cinco fechas necesita la API')
  const numeros = ['15032', '15035', '17050', '17056', '17501', '17505', '18093', '18096']
  for (const date of ['2026-12-11', '2026-12-15', '2026-12-18', '2026-12-19', '2026-12-20', '2026-12-21', '2026-12-22']) {
    const params = { date }
    const respuesta = await request.get('/api/nodes/vilanova-i-la-geltru/services', { params })
    expect(respuesta.ok()).toBe(true)
    const estacion = await respuesta.json() as NodeServicesOut
    const tramo = await request.get('/api/segments/tarragona-barcelona:sant-vicenc-de-calders:vilanova-i-la-geltru/services', { params })
    expect(tramo.ok()).toBe(true)
    const costa = await tramo.json() as SegmentServicesOut
    expect(estacion.date).toBe(date)
    expect(costa.date).toBe(date)
    if (date === '2026-12-11') {
      expect(estacion.calls).toHaveLength(44)
      for (const destino of ['Barcelona-Sants', 'Tortosa']) {
        expect(estacion.destinations?.some((d) => d.name === destino)).toBe(true)
      }
    }
    if (date >= '2026-12-15' && date <= '2026-12-21') {
      expect(estacion.calls).toEqual([])
      expect(estacion.destinations).toEqual([])
      expect(costa.passes).toEqual([])
      const desvio = await request.get('/api/segments/sant-vicenc-vilafranca:martorell-central:castellbisbal/services', { params })
      expect(desvio.ok()).toBe(true)
      const interior = await desvio.json() as SegmentServicesOut
      expect(interior.passes.map((p) => p.service.train_number).sort()).toEqual(numeros)
      const consulta = await request.get('/api/nodes/sant-vicenc-de-calders/services', { params })
      expect(consulta.ok()).toBe(true)
      const nudo = await consulta.json() as NodeServicesOut
      const directos = nudo.calls.filter((c) => c.origin_name?.includes('França') || c.destination_name?.includes('França'))
      expect(directos.map((c) => c.train_number).sort()).toEqual(numeros)
    } else {
      expect(estacion.calls.length).toBeGreaterThan(0)
      expect(costa.passes.length).toBeGreaterThan(0)
    }
  }
})

test("dos paradas del mismo tren en L'Aldea figuran con sus horas y cuentan un tren", async ({ page }) => {
  await page.goto('/nodo/l-aldea-amposta-tortosa')
  const ficha = page.getByTestId('detalle-nodo')
  const horarios = ficha.locator('.lista-servicios > li')
  await expect(horarios.first()).toBeVisible()
  const numeros = await horarios.locator('strong').allTextContents()
  const n = new Set(numeros).size
  await expect(ficha.getByRole('heading', { name: /Trenes que paran aquí/ })).toContainText(`· ${n} el`)
  if (cobertura.reference_date === '2026-12-18' || cobertura.reference_date === '2026-12-21' || cobertura.reference_date === '2026-12-28') {
    // El 01371 para el viernes 18. El lunes 28 el 18093 vuelve a parar en los dos sentidos.
    const viernes = cobertura.reference_date === '2026-12-18'
    await expect(horarios).toHaveCount(viernes ? 37 : 36)
    const doble18093 = cobertura.reference_date === '2026-12-28'
    expect(n).toBe(viernes ? 34 : doble18093 ? 32 : 33)
    const paradas18093 = horarios.filter({ hasText: '18093' })
    if (doble18093) {
      await expect(paradas18093).toHaveCount(2)
      await expect(paradas18093.first()).toContainText('11:56')
      await expect(paradas18093.last()).toContainText('12:32')
    }
    await expect(horarios.filter({ hasText: '01371' })).toHaveCount(viernes ? 1 : 0)
    for (const [tren, ida, vuelta] of [['18054', '06:43', '07:19'], ['18055', '21:53', '22:37'], ['18096', '20:26', '21:14']]) {
      const paradas = horarios.filter({ hasText: tren })
      await expect(paradas).toHaveCount(2)
      await expect(paradas.first()).toContainText(ida)
      await expect(paradas.last()).toContainText(vuelta)
    }
  }
  if (cobertura.reference_date === '2027-01-15') {
    await expect(horarios).toHaveCount(34)
    expect(n).toBe(34)
    await expect(horarios.filter({ hasText: '18096' })).toContainText('21:14')
  }
})

test('la R16 vuelve a parar en el empalme y ofrece una sola salida a cada destino', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el contraste de calendarios y permisos requiere la API')
  const id = 'l-aldea-amposta-tortosa'
  const sur = 'ulldecona-alcanar-la-senia'
  const estacion = async (node: string, date: string) => {
    const respuesta = await request.get(`/api/nodes/${node}/services`, { params: { date } })
    expect(respuesta.ok()).toBe(true)
    return await respuesta.json() as NodeServicesOut
  }
  for (const [date, trenes, paradas] of [
    ['2026-12-15', 29, 29], ['2026-12-18', 34, 37],
    ['2026-12-22', 32, 36], ['2027-01-14', 32, 36], ['2027-01-15', 34, 38], ['2027-01-16', 31, 35],
  ] as const) {
    const nudo = await estacion(id, date)
    expect(nudo.calls).toHaveLength(paradas)
    expect(new Set(nudo.calls.map((c) => c.service_id)).size).toBe(trenes)
    expect(nudo.calls.filter((c) => ['18084', '18189'].includes(c.train_number))).toEqual([])
    if (date !== '2026-12-18') continue
    for (const [node, tren, hora] of [[sur, '18055', '22:37'], ['tarragona', '18054', '07:19']]) {
      const destino = await estacion(node, date)
      const directos = trenesDirectos(nudo.calls, destino.calls)
      const datos = nudo.destinations?.find((d) => d.node_id === node)
      expect(directos).toHaveLength(datos?.trains ?? -1)
      expect(directos[0]?.departure).toBe(datos?.first_departure)
      expect(directos.at(-1)?.departure).toBe(datos?.last_departure)
      expect(directos.filter((t) => t.train_number === tren).map((t) => t.departure)).toEqual([hora])
      if (node === sur) {
        expect(directos.some((t) => t.train_number === '18093')).toBe(false)
        expect(directos.some((t) => t.train_number === '14022')).toBe(true)
        const vuelta = trenesDirectos(destino.calls, nudo.calls)
        expect(vuelta.filter((t) => t.train_number === '18054').map((t) => t.arrival)).toEqual(['06:42'])
      }
    }
  }
  const resp = await request.get(`/api/nodes/${id}/history`)
  expect(resp.ok()).toBe(true)
  const historico = await resp.json() as ServiceHistoryOut
  const actual = historico.points.find((p) => p.dataset_id === 'renfe-gtfs-av-ld-md-2026-12-16')
  expect(actual).toMatchObject({ date: '2026-12-18', trains: 34 })
})

test('el 18096 sigue desde Vilanova una sola vez y con el minuto de cada horario', { tag: '@api' }, async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'la comparación de fechas requiere la API')
  const origen = 'vilanova-i-la-geltru'
  const destino = 'barcelona-sants'
  const ficha = async (id: string, date: string) => {
    const r = await request.get('/api/nodes/' + id + '/services', { params: { date } })
    expect(r.ok()).toBe(true)
    const datos = await r.json() as NodeServicesOut
    expect(datos.date).toBe(date)
    expect(datos.calls.some((c) => c.train_number === '18098')).toBe(false)
    return datos
  }
  // El GTFS regional del 23 confirma el segundo paso por L'Aldea y la salida de Vilanova hasta el 21 de enero.
  for (const [date, hora, visitas] of [
    ['2026-12-21', null, 2], ['2026-12-22', '23:02', 2], ['2027-01-01', '23:02', 2],
    ['2027-01-14', '23:02', 2], ['2027-01-15', '23:02', 2], ['2027-01-16', '23:02', 2],
    ['2027-01-17', '23:02', 2], ['2027-01-21', '23:02', 2], ['2027-01-22', '23:01', 1], ['2027-01-24', '23:01', 1],
  ] as const) {
    const a = await ficha(origen, date)
    const b = await ficha(destino, date)
    const nudo = await ficha('l-aldea-amposta-tortosa', date)
    const paradas = a.calls.filter((c) => c.train_number === '18096')
    const directos = trenesDirectos(a.calls, b.calls).filter((c) => c.train_number === '18096')
    expect(nudo.calls.filter((c) => c.train_number === '18096')).toHaveLength(visitas)
    expect(paradas.map((c) => [c.arrival, c.departure, c.boards, c.alights])).toEqual(hora ? [['23:01', hora, true, true]] : [])
    expect(directos.map((t) => [t.departure, t.arrival])).toEqual(hora ? [[hora, '23:37']] : [])
  }
  await page.route('**/api/coverage', (r) => r.fulfill({ json: { ...cobertura, reference_date: '2026-12-22' } }))
  await Promise.all([page.waitForResponse('**/api/lines'), page.waitForResponse('**/api/coverage'), page.goto('/')])
  await expect(page.getByTestId('vista-red')).toBeVisible()
  await page.goto(new URL('#/nodo/' + origen, page.url()).href)
  const tren = page.getByTestId('detalle-nodo').locator('.lista-servicios > li').filter({ hasText: '18096' })
  await expect(tren).toHaveCount(1)
  await expect(tren).toContainText('23:02')
  await page.goto(new URL('#/recorridos/' + origen + '/' + destino, page.url()).href)
  await expect(page.getByTestId('recorridos-resumen')).toContainText('Hay 23 trenes directos en este sentido en el horario del 22 dic')
  await expect(page.getByTestId('recorrido-trenes')).toHaveText('23 trenes directos en el horario del 22 dic; el más rápido tarda 35 min.')
  await page.goto('/tramo/tarragona-barcelona:vilanova-i-la-geltru:barcelona-sants/cierre/2026-12-22/22:59-23:18')
  const filas = page.getByTestId('sim-resultado').locator('li')
  const directo = filas.filter({ hasText: '18096' })
  await expect(directo).toHaveCount(1)
  await expect(directo).toContainText('23:02')
  await expect(directo).toContainText('23:37')
  await expect(filas.filter({ hasText: '18098' })).toHaveCount(0)
})

test('el 33573 regional y el 18093 de Renfe salen de Barcelona una sola vez', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'las fechas de ambas ediciones requieren la API')
  const origen = 'barcelona-estacio-de-franca'
  const passeig = 'barcelona-passeig-de-gracia'
  for (const [date, primera, segunda] of [
    ['2026-12-16', '09:13', '09:24'], ['2026-12-17', '09:15', '09:25'],
    ['2026-12-21', '09:15', '09:25'], ['2026-12-22', '09:15', '09:26'],
  ] as const) {
    for (const [node, hora] of [[origen, primera], [passeig, segunda]]) {
      const r = await request.get('/api/nodes/' + node + '/services', { params: { date } })
      expect(r.ok()).toBe(true)
      const datos = await r.json() as NodeServicesOut
      const llamadas = datos.calls.filter((c) => ['18093', '33573'].includes(c.train_number))
      expect(llamadas.map((c) => [c.train_number, c.departure, c.boards, c.alights])).toEqual([['18093', hora, true, false]])
    }
  }
})
