import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { ClosureResult, NetworkIndexOut, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const linea = 'zaragoza-teruel-sagunt'
const paso = linea + ':teruel:puerto-escandon'
const comun = 'zaragoza-castejon-logrono:zaragoza-delicias:aguja-cim-zaragoza'
const salida = 'valencia-castello-tarragona:valencia-estacio-del-nord:bif-joaquin-sorolla-uic'
const fecha = '2026-12-18'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const numeros = ['18500', '18502', '18504', '18506', '18511', '18515', '18517', '18523']

test('los regionales de Teruel van por carretera y la salida común de Delicias sigue en servicio', async ({ page }) => {
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  await page.goto('/linea/' + linea)
  const esquema = page.getByTestId('esquema')
  for (const nombre of ['Zaragoza-Delicias', 'Cariñena', 'Teruel', 'Segorbe-Ciudad', 'Sagunt']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + paso)
  await expect(page.getByTestId('interrupcion')).toContainText('por carretera')
  await expect(page.getByTestId('nota-horario')).toContainText('17 de febrero de 2025')
  await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)

  // La ficha muestra el día de referencia, tanto en el visor estático como con la API.
  await page.goto('/tramo/' + comun)
  await expect(page.getByTestId('interrupcion')).toHaveCount(0)
  // Desde el día 19 los billetes 37437 y 37438 se cuentan en su Intercity, por el cambiador.
  const convencionales = page.getByTestId('lista-servicios')
  await expect(convencionales.locator('li')).toHaveCount(20)
  await expect(convencionales).not.toContainText(/37437|37438/)
  await page.goto('/tramo/' + salida)
  const servicios = page.getByTestId('lista-servicios')
  await expect(servicios.locator('li')).toHaveCount(46)
  for (const numero of numeros) await expect(servicios).not.toContainText(numero)
})

test('entre València y Teruel se invierte en Sagunt y hacia Les Valls se sigue de frente', async ({ page }) => {
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const destino of ['pucol', 'les-valls']) {
    for (const [from, to] of [['teruel', destino], [destino, 'teruel']]) {
      const [ruta] = findRoutes(grafo, from, to)
      expect(ruta.node_ids).toContain('sagunt')
      expect(ruta.reverse_node_ids).toEqual(destino === 'pucol' ? ['sagunt'] : [])
    }
  }
  await page.clock.setFixedTime(new Date(fecha + 'T09:00:00+01:00'))
  await page.goto('/recorridos/teruel/valencia-estacio-del-nord')
  const recorrido = page.getByTestId('recorrido').first()
  await expect(recorrido).toContainText('Invierte la marcha en Sagunt')
  await expect(recorrido).toContainText('Sin circulación hoy entre Aguja de la CIM de Zaragoza y Sagunt, desde el 17 de febrero de 2025')
})

test('el cierre de un tramo de la 610 conserva la interrupción y no cuenta los autobuses @api', async ({ request }) => {
  test.skip(estatico, 'Consulta la simulación del servidor')
  const r = await request.get('/api/segments/' + paso + '/services?date=' + fecha)
  expect(r.ok()).toBe(true)
  const s = await r.json() as SegmentServicesOut
  expect(s.interruptions?.map((i) => i.id)).toEqual(['teruel-obras-2025-02-17'])
  expect(s.passes).toEqual([])

  // El día 18, los dos números de billete aún figuran por separado en el horario.
  for (const [tramo, total] of [[comun, 24], [salida, 47]] as const) {
    const respuesta = await request.get('/api/segments/' + tramo + '/services', { params: { date: fecha } })
    expect(respuesta.ok()).toBe(true)
    const datos = await respuesta.json() as SegmentServicesOut
    expect(datos.date).toBe(fecha)
    expect(datos.passes).toHaveLength(total)
    const trenes = datos.passes.map((p) => p.service.train_number)
    if (tramo === comun) {
      expect(trenes.filter((n) => n === '37437' || n === '37438').sort()).toEqual(['37437', '37438'])
    } else {
      for (const numero of numeros) expect(trenes).not.toContain(numero)
    }
  }
  const c = await request.post('/api/simulations/closure', {
    data: { segment_id: paso, date: fecha, start: '00:00', end: '23:59' },
  })
  expect(c.ok()).toBe(true)
  const resultado = await c.json() as ClosureResult
  expect(resultado.items).toEqual([])
  expect(resultado.interruptions?.map((i) => i.id)).toEqual(['teruel-obras-2025-02-17'])
})
