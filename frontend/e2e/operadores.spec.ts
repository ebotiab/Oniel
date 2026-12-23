import { expect, test } from '@playwright/test'
import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'

test.describe('Trenes por operador', () => {
  test('un tramo de la convencional dice que todos sus trenes son de Renfe', async ({ page }) => {
    await page.goto('/tramo/convencional-madrid-alcazar-cordoba:alcazar-de-san-juan:cinco-casas')
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click() // en móvil, la hoja empieza plegada
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('tramo-operadores')).toHaveText('Solo Renfe Viajeros')
    await expect(page.getByTestId('tramo-operadores-sin-horarios')).toHaveCount(0)
    // con un solo operador la lista no se parte ni lleva cabeceras
    await expect(page.getByTestId('trenes-renfe').locator('li').first()).toBeVisible()
    await expect(page.getByTestId('lista-servicios').getByRole('heading')).toHaveCount(0)
  })

  test('un tramo de la alta velocidad dice de quién son sus trenes y cuáles salen de una fuente no oficial', async ({ page }, testInfo) => {
    await page.goto('/tramo/lav-madrid-sevilla:ciudad-real:puertollano')
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    // Los trenes del día de referencia, del operador que más tiene al que menos.
    await expect(page.getByTestId('tramo-operadores')).toHaveText('Renfe Viajeros 88 · Iryo 28 · Ouigo España 8')
    // Iryo no publica sus horarios: sus trenes salen de una compilación no oficial y el panel lo dice
    await expect(page.getByTestId('tramo-operadores-no-oficiales')).toHaveText('Los trenes de Iryo salen de una compilación no oficial de sus horarios, que no publica el operador.')
    await expect(page.getByTestId('tramo-operadores-sin-horarios')).toHaveCount(0)
    // la lista va agrupada por operador, cada grupo con su nombre y su cifra
    const lista = page.getByTestId('lista-servicios')
    await expect(lista.getByRole('heading')).toHaveText(['Renfe Viajeros · 88', 'Iryo · 28', 'Ouigo España · 8'])
    await expect(page.getByTestId('trenes-renfe').locator('li')).toHaveCount(88)
    await expect(page.getByTestId('trenes-ouigo').locator('li')).toHaveCount(8)
    await expect(page.getByTestId('detalle-tramo').getByTestId('horario-parcial')).toHaveCount(0)
    await expect(page.getByTestId('trenes-iryo').locator('li')).toHaveCount(28)
    // sus trenes llevan el nombre de las estaciones que usa el resto, no el del fichero
    await expect(page.getByTestId('trenes-iryo').locator('li').first()).toContainText(/Iryo 06\d{3}/)
    await expect(page.getByTestId('trenes-iryo')).toContainText('Madrid-Puerta de Atocha')
    await expect(page.getByTestId('trenes-iryo')).not.toContainText('Madrid Atocha')
    // la barra del esquema lleva el total de todos los operadores
    await page.getByRole('button', { name: '← Toda la línea' }).click()
    if (testInfo.project.name !== 'movil') await expect(page.getByTestId('esquema-tramo-7')).toContainText('124')
  })

  test('la nota del esquema dice de quién son los trenes de las barras', async ({ page }, testInfo) => {
    test.skip(testInfo.project.name === 'movil', 'el esquema compacto del móvil no lleva la nota')
    await page.goto('/linea/lav-madrid-sevilla')
    await expect(page.getByTestId('nota-esquema')).toContainText('según los horarios de Iryo, Ouigo España y Renfe Viajeros; los de Iryo, de una compilación no oficial.')
    await page.goto('/linea/manzanares-ciudad-real')
    await expect(page.getByTestId('nota-esquema')).toContainText('según los horarios de Renfe Viajeros. ')
  })

  test('la cobertura enumera los operadores con su fuente y la validez de sus horarios', async ({ page }) => {
    await page.goto('/cobertura')
    const operadores = page.getByTestId('cobertura-operadores')
    // el estado, en una frase; debajo, la ficha de la fuente: quién la publica, la licencia y el día de la descarga
    const renfe = operadores.getByTestId('operador-renfe')
    await expect(renfe).toContainText('Horarios cargados con lagunas. El calendario va del 23 de diciembre de 2026 al 29 de septiembre de 2027.')
    const lagunas = renfe.getByTestId('lagunas-calendario')
    await expect(lagunas.getByRole('listitem')).toHaveText([
      'Horario parcial del 25 de enero de 2027 al 30 de abril de 2027. El fichero solo recoge entre 1 y 2 números de tren por día.',
      'Horario no disponible del 1 de mayo de 2027 al 28 de septiembre de 2027.',
      'Horario parcial el 29 de septiembre de 2027. El fichero solo recoge 4 números de tren por día.',
    ])
    await expect(renfe).toContainText('Renfe Viajeros (data.renfe.com)')
    await expect(renfe.getByRole('link', { name: 'CC BY 4.0' })).toBeVisible()
    await expect(renfe).toContainText(/Descargado\s*el \d+ de \S+ de 2026/)
    const ouigo = operadores.getByTestId('operador-ouigo')
    await expect(ouigo).toContainText('Horarios cargados, válidos del 15 de diciembre de 2026 al 8 de agosto de 2027.')
    await expect(ouigo).not.toContainText('No publica')
    await expect(page.getByTestId('pagina-cobertura').getByTestId('horario-parcial')).toHaveCount(0)
    await expect(ouigo).toContainText('Punto de Acceso Nacional')
    const cp = operadores.getByTestId('operador-cp')
    // La edición del 22 mantiene disponibles las consultas de fechas anteriores.
    await expect(cp).toContainText('Horarios cargados, válidos del 22 de diciembre de 2026 al 11 de diciembre de 2027.')
    await expect(cp).toContainText(/Descargado\s*el 22 de diciembre de 2026/)
    await expect(cp).toContainText('Comboios de Portugal')
    const fgc = operadores.getByTestId('operador-fgc')
    await expect(fgc).toContainText('Horarios cargados, válidos del 10 de diciembre de 2026 al 31 de diciembre de 2027.')
    await expect(fgc.getByRole('link', { name: 'CC BY 4.0' })).toBeVisible()
    const sncf = operadores.getByTestId('operador-sncf')
    await expect(sncf).toContainText('SNCF Voyageurs')
    await expect(sncf).toContainText('Horarios cargados, válidos del 22 de diciembre de 2026 al 31 de mayo de 2027.')
    await expect(sncf.getByRole('link', { name: 'ODbL 1.0' })).toBeVisible()
    await expect(sncf.getByRole('link', { name: /Horarios de SNCF/ })).toHaveAttribute('href', 'https://transport.data.gouv.fr/datasets/horaires-sncf')
    // los de Iryo salen de una compilación no oficial: lo dice el estado, y la ficha, quién la compila y con qué licencia
    const iryo = operadores.getByTestId('operador-iryo')
    await expect(iryo).toContainText('Horarios cargados de una compilación no oficial, que no publica el operador, válidos del 5 de noviembre de 2026 al 11 de diciembre de 2027.')
    await expect(iryo).toContainText('compilación no oficial y sin vínculo con Iryo')
    await expect(iryo.getByRole('link', { name: /CC BY 4\.0, solo sobre el trabajo de compilación/ })).toBeVisible()
    await expect(page.getByText('Los horarios son los que publica cada operador. Los trenes de Iryo salen de una compilación no oficial de sus horarios, que no publica el operador.', { exact: false })).toBeVisible()
    // primero los que tienen horarios de una fuente oficial
    await expect(operadores.locator('> div').last()).toHaveAttribute('data-testid', 'operador-iryo')
    // el administrador de la infraestructura no es un operador de trenes
    await expect(operadores).not.toContainText('Adif')
  })
})

test('el viernes 11 de diciembre conserva los trenes de la edición anterior de Ouigo en la API y en la ficha', { tag: '@api' }, async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el histórico por fecha necesita la API')
  const tramo = 'lav-madrid-sevilla:ciudad-real:puertollano'
  const respuesta = await request.get(`/api/segments/${tramo}/services`, { params: { date: '2026-12-11' } })
  expect(respuesta.ok()).toBe(true)
  const dia = await respuesta.json() as SegmentServicesOut
  expect(dia.date).toBe('2026-12-11')
  expect(dia.missing_operator_ids ?? []).toEqual([])
  expect(dia.passes).toHaveLength(130)
  // Los billetes de Algeciras comparten el tramo con estos dos AVE.
  const oferta = dia.passes.map((p) => p.service.train_number)
  expect(oferta.filter((n) => ['02082', '02193', '09331', '09366'].includes(n)).sort()).toEqual(['02082', '02193'])
  const ouigo = dia.passes.filter((p) => p.service.operator_id === 'ouigo')
  expect(ouigo).toHaveLength(12)
  expect(ouigo[0]?.service.train_number).toBe('6476')
  // Solo cambia el día elegido al arrancar. La ficha solicita el horario real de ese día.
  await page.route('**/api/coverage', (route) => route.fulfill({ json: { ...cobertura, reference_date: dia.date } }))
  await Promise.all([page.waitForResponse('**/api/lines'), page.waitForResponse('**/api/coverage'), page.goto('/')])
  await expect(page.getByTestId('vista-red')).toBeVisible()
  const peticion = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return decodeURIComponent(url.pathname) === `/api/segments/${tramo}/services` && url.searchParams.get('date') === dia.date
  })
  await page.goto(new URL('#/tramo/' + tramo, page.url()).href)
  expect(await (await peticion).json()).toEqual(dia)
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  await expect(page.getByTestId('tramo-operadores')).toHaveText('Renfe Viajeros 90 · Iryo 28 · Ouigo España 12')
  await expect(page.getByTestId('lista-servicios').getByRole('heading')).toHaveText(['Renfe Viajeros · 90', 'Iryo · 28', 'Ouigo España · 12'])
  await expect(page.getByTestId('trenes-ouigo').locator('li')).toHaveCount(12)
  await expect(page.getByTestId('trenes-ouigo').locator('li').first()).toContainText('Ouigo 6476')
  await expect(page.getByTestId('trenes-ouigo')).toContainText('Madrid-Puerta de Atocha → Málaga-María Zambrano')
})

test('la edición de Renfe del 18 respeta los días anteriores y el cambio de oferta en Andalucía', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'las fechas del relevo se consultan en la API')
  const tramo = 'lav-madrid-sevilla:ciudad-real:puertollano'
  for (const [fecha, total, primero, segundo] of [
    ['2026-12-16', 83, true, false],
    ['2026-12-17', 87, false, true],
    ['2026-12-18', 88, false, true],
    ['2026-12-21', 87, false, true],
    ['2026-12-22', 85, false, true],
    ['2026-12-23', 86, false, true],
    ['2027-01-15', 89, false, true],
  ] as const) {
    const respuesta = await request.get('/api/segments/' + tramo + '/services', { params: { date: fecha } })
    expect(respuesta.ok()).toBe(true)
    const datos = await respuesta.json() as SegmentServicesOut
    expect(datos.date).toBe(fecha)
    expect(datos.missing_operator_ids ?? []).toEqual([])
    expect(datos.partial_operator_ids ?? []).toEqual([])
    const trenes = datos.passes.filter((p) => p.service.operator_id === 'renfe').map((p) => p.service.train_number)
    expect(trenes).toHaveLength(total)
    expect(new Set(trenes).size).toBe(total)
    expect(trenes.filter((n) => n.startsWith('08'))).toHaveLength(fecha === '2026-12-16' ? 0 : 22)
    expect(trenes.includes('02063')).toBe(primero)
    expect(trenes.includes('02077')).toBe(segundo)
    expect(trenes).toContain('03940')
    // El enlace con el autobús de Algeciras no duplica el tren a Antequera.
    expect(trenes).toEqual(expect.arrayContaining(['02082', '02193']))
    expect(trenes).not.toContain('09331')
    expect(trenes).not.toContain('09366')
  }
})

test('el día del transbordo la API devuelve solo la parte en tren y conserva ambos sentidos de Irún', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el detalle por fecha necesita la API')
  const params = { date: '2026-12-16' }
  const paradas = async (id: string) => {
    const respuesta = await request.get('/api/services/' + encodeURIComponent(id), { params })
    expect(respuesta.ok()).toBe(true)
    const detalle = await respuesta.json() as { stops: { stop_id: string }[] }
    return detalle.stops.map((s) => s.stop_id)
  }
  expect(await paradas('1704112026-12-15')).toEqual('37200 94004 94002 50100 50002 60400 60301 60300 60203 60200 18000 17000'.split(' '))
  expect(await paradas('1817012026-12-15')).toEqual('17000 18000 60200 60300 60400 50002 50100 94002 94004 37200'.split(' '))
  const cartagena = '61307 61304 61303 61200 62002 62103 60911 60905 60902 64100 65000'.split(' ')
  const irun = '71801 04104 78400 04040 81202 81200 80108 80100 11300 11400 11511 11600'.split(' ')
  for (const [ida, vuelta, previstas, ramas] of [['01460', '01463', cartagena, 3], ['00530', '00533', irun, 2]] as const) {
    const viaje = (numero: string) => Array.from({ length: ramas }, (_, i) => numero + (i + 1) + params.date).join('+')
    expect(await paradas(viaje(ida))).toEqual(previstas)
    expect(await paradas(viaje(vuelta))).toEqual([...previstas].reverse())
  }
})

test('en Mérida la API y el visor cuentan una vez cada tren entre Madrid y Zafra', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'el cotejo con el horario de Mérida necesita la API')
  const publicado = await (await request.get('/data/nodes/merida.json')).json() as NodeServicesOut
  expect(publicado.date).toBe('2026-12-28')
  for (const date of ['2026-12-16', '2026-12-18', '2026-12-21', publicado.date, '2027-01-15']) {
    const respuesta = await request.get('/api/nodes/merida/services', { params: { date } })
    expect(respuesta.ok()).toBe(true)
    const dia = await respuesta.json() as NodeServicesOut
    expect(dia.date).toBe(date)
    if (date === publicado.date) expect(dia.calls).toEqual(publicado.calls)
    const conexion = dia.calls.filter((c) => ['17902', '17907', '35807', '35902'].includes(c.train_number))
    expect(conexion.map((c) => [c.train_number, c.origin_name, c.destination_name])).toEqual([
      ['17907', 'Zafra', 'Madrid-Puerta de Atocha'],
      ['17902', 'Madrid-Puerta de Atocha', 'Zafra'],
    ])
  }
})
