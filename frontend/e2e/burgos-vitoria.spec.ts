import { expect, test } from '@playwright/test'

import { compararRecorridos } from '../src/app/recorridos.ts'
import { composeNetwork } from '../src/data/network.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { indice } from './instantanea.ts'

test('los trenes por la LAV usan el cambiador de Burgos y los de la 100 pasan al lado', () => {
  const grafo = buildGraph(composeNetwork(indice, {}))
  const madrid = 'madrid-chamartin'
  const miranda = 'miranda-de-ebro'
  for (const [desde, hasta] of [[madrid, miranda], [miranda, madrid]] as const) {
    const rutas = findRoutes(grafo, desde, hasta)
    expect(rutas[0].length_km).toBe(387.2)
    expect(rutas[0].node_ids).toContain('cambiador-burgos')
    expect(rutas[0].time_min).toBeNull()
    // Se puede pasar por Venta de Baños y cambiar de ancho en Villamuriel.
    // La última sección antes de Burgos distingue las dos llegadas.
    const porLa100 = rutas.filter((r) => r.segment_ids.includes('valladolid-burgos:bif-aranda:burgos-rosa-manzano'))
    expect(porLa100.length).toBeGreaterThan(0)
    for (const r of porLa100) {
      expect(r.node_ids).not.toContain('cambiador-burgos')
      expect(r.node_ids).toContain('aguja-cambiador-burgos')
    }
  }
})

test('el comparador nombra la salida por el cambiador aun cuando los kilómetros coinciden', () => {
  const red = composeNetwork(indice, {})
  const grafo = buildGraph(red)
  const burgos = 'burgos-rosa-manzano'
  const miranda = 'miranda-de-ebro'
  for (const [desde, hasta] of [[burgos, miranda], [miranda, burgos]] as const) {
    const { recorridos } = compararRecorridos(grafo, red, desde, hasta, new Map())
    expect(recorridos).toHaveLength(2)
    expect(recorridos.map((r) => r.route.length_km)).toEqual([83.9, 83.9])
    const porCambio = recorridos.find((r) => r.route.node_ids.includes('cambiador-burgos'))
    expect(porCambio?.titulo).toBe('Por el cambiador de Burgos')
    expect(recorridos.find((r) => r !== porCambio)?.titulo).toContain('convencional')
  }
})

test('la ficha distingue los dos accesos del cambiador de Burgos', async ({ page }) => {
  await page.goto('/linea/enlace-cambiador-burgos')
  await expect(page.getByTestId('ficha-linea')).toContainText('0,8 km')
  await expect(page.locator('body')).toContainText('Los trenes que vienen de Valladolid o de Palencia')
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toContainText('Burgos-Rosa Manzano')
  await expect(esquema).toContainText('Cambiador de Burgos')
  await expect(esquema).toContainText('Aguja del cambiador de Burgos')
})

/** El campo del buscador: en escritorio está a la vista; en el móvil lo despliega la lupa. */
async function abrirBuscador(page: import('@playwright/test').Page) {
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  return page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
}

test.describe('La línea Burgos – Miranda de Ebro – Vitoria', () => {
  test('la línea tiene su ficha, con Miranda de Ebro y Vitoria en el esquema', async ({ page }) => {
    await page.goto('/linea/burgos-miranda-vitoria')
    await expect(page.getByRole('heading', { name: 'Línea convencional Burgos – Miranda de Ebro – Vitoria' })).toBeVisible()
    await expect(page.locator('body')).toContainText('Es el camino de los trenes de Madrid al País Vasco')
    const esquema = page.getByTestId('esquema')
    await expect(esquema).toContainText('Burgos-Rosa Manzano')
    await expect(esquema).toContainText('Miranda de Ebro')
    await expect(esquema).toContainText('Vitoria-Gasteiz')
  })

  test('el buscador lleva a Vitoria', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    const campo = await abrirBuscador(page)
    await campo.fill('vitoria')
    const primero = page.getByRole('option').first()
    await expect(primero).toContainText('Vitoria-Gasteiz')
    await expect(primero).toContainText('Estación')
    await campo.press('Enter')
    await expect(page).toHaveURL(/\/nodo\/vitoria-gasteiz$/)
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Vitoria-Gasteiz' })).toBeVisible()
    await expect(ficha).toContainText('Madrid-Chamartín')
  })

  test('los tramos son de vía doble, a 3 kV, con ASFA y bloqueo automático banalizado', async ({ page }) => {
    await page.goto('/tramo/burgos-miranda-vitoria:pancorbo:aguja-haro-miranda')
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía doble')
    await expect(page.getByTestId('tramo-atributo-gauge')).toHaveCount(0)
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(page.getByTestId('mas-detalle')).toContainText('3 kV CC')
  })

  test('el comparador encuentra Madrid – Vitoria por Burgos', async ({ page }) => {
    await page.goto('/recorridos/madrid-chamartin/vitoria-gasteiz')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.first()).toBeVisible()
    await expect(recorridos.first()).toContainText('420,5 km')
    await expect(recorridos.first()).toContainText('Recorre cuatro líneas')
    await expect(recorridos.first().getByTestId('recorrido-trenes')).toContainText(/\d+ trenes directos en el horario del /)
  })
})
