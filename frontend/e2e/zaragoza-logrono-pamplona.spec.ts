import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'

const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(ruta, import.meta.url), 'utf-8')) as T
const red = composeNetwork(leer<NetworkIndexOut>('../public/data/index.json'), {})
const grafo = buildGraph(red)

const EBRO = 'zaragoza-castejon-logrono'
const NAVARRA = 'castejon-pamplona'
const LAV = 'lav-madrid-barcelona'
const ATOCHA = 'madrid-puerta-de-atocha'
const CASTEJON_ALFARO = `${EBRO}:castejon-de-ebro:alfaro`
const TAFALLA_PAMPLONA = `${NAVARRA}:tafalla:pamplona`

/** El campo del buscador: en escritorio está a la vista; en el móvil lo despliega la lupa. */
async function abrirBuscador(page: import('@playwright/test').Page) {
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  return page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
}

const nodosDe = (linea: string) => red.nodes.filter((n) => n.line_id === linea).sort((a, b) => a.km - b.km)
const lineasDe = (id: string) => red.nodes.filter((n) => n.id === id).map((n) => n.line_id)

test.describe('Líneas convencionales de Zaragoza a Logroño y de Castejón a Pamplona', () => {
  test('la del Ebro sale de Zaragoza-Delicias, la estación de la alta velocidad, y acaba en Logroño', () => {
    const nodos = nodosDe(EBRO)
    expect(nodos).toHaveLength(20)
    expect(nodos[1].id).toBe('aguja-cim-zaragoza')
    expect(nodos[0].id).toBe('zaragoza-delicias')
    expect(nodos.at(-1)?.id).toBe('logrono')
    expect(lineasDe('zaragoza-delicias')).toContain(EBRO)
    expect(lineasDe('zaragoza-delicias')).toContain(LAV)
    expect(lineasDe('logrono')).toEqual([EBRO, 'logrono-miranda'])
  })

  test('la de Pamplona sale de Castejón de Ebro, que comparten las dos', () => {
    const nodos = nodosDe(NAVARRA)
    expect(nodos.map((n) => n.id)).toEqual([
      'castejon-de-ebro',
      'villafranca-de-navarra',
      'marcilla-de-navarra',
      'olite',
      'tafalla',
      'pamplona',
    ])
    expect([...lineasDe('castejon-de-ebro')].sort()).toEqual([NAVARRA, EBRO].sort())
    expect(lineasDe('pamplona')).toEqual([NAVARRA, 'pamplona-altsasu'])
  })

  test('hay dos vías hasta Castejón y una sola de ahí a Logroño y a Pamplona', () => {
    const tramos = red.segments.filter((s) => s.line_id === EBRO)
    expect(tramos).toHaveLength(19)
    const castejon = nodosDe(EBRO).find((n) => n.id === 'castejon-de-ebro')?.km ?? 0
    for (const tramo of tramos) expect(tramo.tracks).toBe(tramo.km_to <= castejon + 0.01 ? 2 : 1)
    const aPamplona = red.segments.filter((s) => s.line_id === NAVARRA)
    expect(aPamplona).toHaveLength(5)
    expect(aPamplona.every((s) => s.tracks === 1)).toBe(true)
  })

  test('las dos líneas de Casetas están trazadas y queda pendiente el acceso de Plasencia de Jalón', () => {
    const ids = red.connections.map((c) => c.id)
    expect(ids).not.toContain('convencional-zaragoza-norte')
    const de = (nodo: string) => red.connections.filter((c) => c.node_id === nodo).map((c) => c.id)
    expect(de('casetas')).toEqual([])
    expect(de('pamplona')).toEqual([])
    expect(de('cambiador-plasencia-de-jalon')).toEqual([])
    expect(de('aguja-plasencia-de-jalon')).toEqual(['convencional-plasencia-de-jalon-tudela'])
  })

  test('el comparador distingue el enlace de Plasencia del acceso por Delicias y los caminos por Haro', () => {
    const [porPlasencia, aPamplona] = findRoutes(grafo, ATOCHA, 'pamplona')
    // Hasta resolver el enlace de Grisén, el camino calculado sigue por Casetas.
    // No se asigna a los Intercity como parte de su itinerario comercial.
    expect(porPlasencia.length_km).toBe(462.6)
    expect(porPlasencia.line_ids).toEqual([LAV, 'guadalajara-casetas', EBRO, NAVARRA])
    expect(porPlasencia.node_ids).toContain('casetas')
    expect(porPlasencia.node_ids).not.toContain('zaragoza-delicias')
    const enlace = nodosDe('enlace-cambiador-plasencia-de-jalon').map((n) => n.id)
    expect(enlace).toEqual([
      'bif-plasencia-de-jalon',
      'union-plasencia-de-jalon',
      'cambiador-plasencia-de-jalon',
      'aguja-plasencia-de-jalon',
    ])
    const inicio = porPlasencia.node_ids.indexOf('calatayud')
    expect(porPlasencia.node_ids.slice(inicio, inicio + 6)).toEqual(['calatayud', ...enlace, 'grisen'])
    const [vuelta] = findRoutes(grafo, 'pamplona', ATOCHA)
    expect(vuelta.segment_ids).toEqual([...porPlasencia.segment_ids].reverse())
    expect(aPamplona.length_km).toBe(483.6)
    expect(aPamplona.reverse_node_ids).toEqual(['zaragoza-delicias'])
    expect(aPamplona.node_ids).toContain('cambiador-zaragoza-delicias')
    expect(aPamplona.line_ids).toEqual([LAV, EBRO, NAVARRA])
    // No se pasa de Recoletos a la alta velocidad en Chamartín.
    const [porElCambio, porZaragoza, porCasetas, porSol, porPio, porRecoletos, porSolYHaro] = findRoutes(grafo, ATOCHA, 'logrono')
    expect(porElCambio.length_km).toBe(451.2)
    expect(porElCambio.node_ids).toContain('cambiador-plasencia-de-jalon')
    expect(porElCambio.node_ids).toContain('casetas')
    expect(porCasetas.length_km).toBe(484.7)
    expect(porCasetas.line_ids).toEqual(['enlace-atocha-chamartin', 'madrid-guadalajara', 'guadalajara-casetas', EBRO])
    expect(porCasetas.node_ids).toContain('casetas')
    expect(porCasetas.node_ids).not.toContain('zaragoza-delicias')
    expect(porCasetas.reverse_node_ids).toEqual([])
    expect(porSol.length_km).toBe(485.5)
    expect(porSol.line_ids).toEqual(['enlace-tunel-sol', 'madrid-guadalajara', 'guadalajara-casetas', EBRO])
    expect(porSol.reverse_node_ids).toEqual([])
    expect(porPio.length_km).toBe(534.2)
    expect(porPio.node_ids).toContain('madrid-principe-pio')
    expect(porRecoletos.length_km).toBe(535.6)
    expect(porRecoletos.node_ids).toContain('pitis')
    expect(porRecoletos.node_ids).toContain('madrid-chamartin')
    expect(porSolYHaro.length_km).toBe(536.4)
    expect(porSolYHaro.node_ids).toContain('paso-nuevos-ministerios-sol')
    for (const r of [porPio, porRecoletos, porSolYHaro]) {
      expect(r.line_ids).toContain('valladolid-burgos')
      expect(r.node_ids).toContain('haro')
      expect(r.reverse_node_ids).toEqual(['miranda-de-ebro'])
    }
    expect(porZaragoza.length_km).toBe(472.1)
    expect(porZaragoza.line_ids).toEqual([LAV, EBRO])
    const [desdeZaragoza] = findRoutes(grafo, 'zaragoza-delicias', 'pamplona')
    expect(desdeZaragoza.length_km).toBe(177.1)
  })

  test('cada línea tiene su ficha, con sus estaciones principales en el esquema', async ({ page }) => {
    await page.goto(`/linea/${EBRO}`)
    await expect(
      page.getByRole('heading', { name: 'Línea convencional Zaragoza – Castejón – Logroño' }),
    ).toBeVisible()
    await expect(page.locator('body')).toContainText('Sigue el valle del Ebro aguas arriba')
    const esquema = page.getByTestId('esquema')
    for (const nombre of ['Zaragoza-Delicias', 'Tudela de Navarra', 'Castejón de Ebro', 'Calahorra', 'Logroño'])
      await expect(esquema).toContainText(nombre)

    await page.goto(`/linea/${NAVARRA}`)
    await expect(page.getByRole('heading', { name: 'Línea convencional Castejón – Pamplona' })).toBeVisible()
    for (const nombre of ['Castejón de Ebro', 'Tafalla', 'Pamplona/Iruña'])
      await expect(page.getByTestId('esquema')).toContainText(nombre)
  })

  test('el buscador lleva a Pamplona y a Logroño', async ({ page }) => {
    for (const [texto, nombre, id] of [
      ['pamplona', 'Pamplona/Iruña', 'pamplona'],
      ['logroño', 'Logroño', 'logrono'],
    ]) {
      await page.goto('/')
      await expect(page.getByTestId('vista-red')).toBeVisible()
      const campo = await abrirBuscador(page)
      await campo.fill(texto)
      const primero = page.getByRole('option').first()
      await expect(primero).toContainText(nombre)
      await expect(primero).toContainText('Estación')
      await campo.press('Enter')
      await expect(page).toHaveURL(new RegExp(`/nodo/${id}$`))
      await expect(page.getByTestId('detalle-nodo').getByRole('heading', { name: nombre })).toBeVisible()
    }
  })

  test('un tramo de vía única dice su vía y su protección', async ({ page }) => {
    for (const tramo of [CASTEJON_ALFARO, TAFALLA_PAMPLONA]) {
      await page.goto(`/tramo/${tramo}`)
      await expect(page.getByTestId('detalle-tramo')).toBeVisible()
      const asa = page.getByRole('button', { name: 'Ampliar el panel' })
      if (await asa.isVisible()) await asa.click()
      await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
      await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
    }
  })

  test('el comparador enseña el recorrido de Madrid a Pamplona', async ({ page }) => {
    await page.goto(`/recorridos/${ATOCHA}/pamplona`)
    const recorrido = page.getByTestId('recorrido').first()
    await expect(recorrido).toBeVisible()
    await expect(recorrido).toContainText('462,6 km')
    await expect(page.getByTestId('recorrido').nth(1)).toContainText('483,6 km')
    await expect(recorrido).toContainText('Castejón de Ebro')
  })
})
