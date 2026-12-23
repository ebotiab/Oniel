import { expect, test } from '@playwright/test'

import type { ClosureResult, NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'

const pio = 'madrid-principe-pio'
const atocha = 'madrid-puerta-de-atocha'
const chamartin = 'madrid-chamartin'
const linea = 'enlace-pasillo-verde'
const primero = linea + ':' + pio + ':paso-piramides'
const central = linea + ':paso-piramides:bif-santa-catalina-pasillo-verde'
const ultimo = linea + ':bif-santa-catalina-pasillo-verde:' + atocha
const fecha = '2026-12-28'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test('el Pasillo Verde une Príncipe Pío y Atocha y solo lleva dos regionales hacia Chamartín', async ({ page, isMobile }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const nombre of ['Madrid-Príncipe Pío', 'Madrid-Puerta de Atocha']) {
    await expect(esquema).toContainText(nombre)
  }
  // En el esquema compacto se conservan los botones de los nodos secundarios sin ponerles rótulo.
  for (const nombre of ['Paso de Pirámides', 'Bif. Santa Catalina']) {
    await expect(esquema.getByRole('button', { name: nombre + ', kilómetro' })).toBeVisible()
    if (!isMobile) await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + primero)
  const trenes = page.getByTestId('lista-servicios')
  await expect(trenes.locator('li')).toHaveCount(2)
  await expect(trenes).toContainText('17106')
  await expect(trenes).toContainText('17100')
  await expect(trenes).toContainText('Ávila')
  await expect(trenes).toContainText('Madrid-Chamartín')
})

test('por el Pasillo Verde se sigue de frente a Chamartín y se invierte para ir a Aranjuez', async ({ page }) => {
  await page.goto('/recorridos/' + pio + '/' + chamartin)
  const primera = page.getByTestId('recorrido').first()
  await expect(primera).toContainText('15,1 km')
  await expect(primera).toContainText('Recoletos')
  await expect(primera).not.toContainText('Invierte la marcha')
  await page.goto('/recorridos/' + pio + '/aranjuez')
  await expect(primera).toContainText('55,3 km')
  await expect(primera).toContainText('Invierte la marcha en Madrid-Puerta de Atocha')
})

test('la instantánea y la API mantienen cada viaje desde Ávila hasta Recoletos y su calendario @api', async ({ request }) => {
  test.skip(estatico, 'Necesita la API local.')
  const numeros = ['17106', '17100']
  const servicio = async (id: string, date = fecha): Promise<SegmentServicesOut> => {
    const res = await request.get('/api/segments/' + id + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    return await res.json() as SegmentServicesOut
  }
  const trasPinar = await servicio('madrid-avila-valladolid:pinar-de-las-rozas:las-matas')
  const parada = await (await request.get('/api/nodes/' + pio + '/services', { params: { date: fecha } })).json() as NodeServicesOut
  const tunel = await servicio('enlace-atocha-chamartin:' + atocha + ':madrid-recoletos')
  for (const id of [primero, central, ultimo]) {
    const previo = await (await request.get('/data/segments/' + id.replaceAll(':', '--') + '.json')).json() as SegmentServicesOut
    const tramo = await servicio(id)
    const viernes = await servicio(id, '2026-12-18')
    expect(viernes.passes.map(p => p.service.train_number)).toEqual(numeros)
    const lunesAnterior = await servicio(id, '2026-12-21')
    expect(lunesAnterior.passes.map(p => p.service.train_number)).toEqual(numeros)
    expect(previo.date).toBe(fecha)
    expect(tramo.passes).toEqual(previo.passes)
    expect(tramo.passes.map(p => p.service.train_number)).toEqual(numeros)
    for (const paso of tramo.passes) {
      expect(paso).toMatchObject({ kind: 'estimado', km_increasing: true, service: { operator_id: 'renfe', product: 'Regional', resolution: 'completa' } })
      expect(parada.calls.filter(c => c.service_id === paso.service.id)).toHaveLength(1)
      for (const otro of [trasPinar, tunel]) {
        expect(otro.passes.filter(p => p.service.id === paso.service.id)).toHaveLength(1)
      }
    }
  }
  expect((await servicio(primero)).passes.map(p => p.enter)).toEqual(['07:44', '08:13'])
  expect((await servicio(ultimo)).passes.map(p => p.exit)).toEqual(['07:56', '08:25'])
  for (const date of ['2026-12-19', '2026-12-25', '2027-01-06']) {
    expect((await servicio(central, date)).passes).toEqual([])
  }
  const corte = await request.post('/api/simulations/closure', {
    data: { segment_id: primero, date: fecha, start: '07:40', end: '08:00' },
  })
  expect(corte.ok()).toBe(true)
  const resultado = await corte.json() as ClosureResult
  expect(resultado.items.filter(p => p.status !== 'no_afectado').map(p => p.service.train_number)).toEqual(['17106'])
  expect(resultado.items.filter(p => p.status === 'no_afectado').map(p => p.service.train_number)).toEqual(['17100'])
})
