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
const GRISEN = 'enlace-grisen:grisen:cabanas-de-ebro'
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

  test('las líneas de Casetas y el acceso de Plasencia de Jalón están trazados, sin conexiones a trazos', () => {
    const ids = red.connections.map((c) => c.id)
    expect(ids).not.toContain('convencional-zaragoza-norte')
    const de = (nodo: string) => red.connections.filter((c) => c.node_id === nodo).map((c) => c.id)
    expect(de('casetas')).toEqual([])
    expect(de('pamplona')).toEqual([])
    expect(de('cambiador-plasencia-de-jalon')).toEqual([])
    expect(de('aguja-plasencia-de-jalon')).toEqual([])
    expect(de('cabanas-de-ebro')).toEqual([])
  })

  test('el comparador lleva a Pamplona y a Logroño por el enlace de Grisén y conserva los demás caminos', () => {
    const [porGrisen, porCasetas] = findRoutes(grafo, ATOCHA, 'pamplona')
    expect(porGrisen.length_km).toBe(441)
    expect(porGrisen.line_ids).toEqual([LAV, 'guadalajara-casetas', EBRO, NAVARRA])
    expect(porGrisen.segment_ids).toContain(GRISEN)
    expect(porGrisen.node_ids).not.toContain('casetas')
    expect(porGrisen.node_ids).not.toContain('zaragoza-delicias')
    expect(porGrisen.reverse_node_ids).toEqual([])
    const enlace = nodosDe('enlace-cambiador-plasencia-de-jalon').map((n) => n.id)
    expect(enlace).toEqual([
      'bif-plasencia-de-jalon',
      'union-plasencia-de-jalon',
      'cambiador-plasencia-de-jalon',
      'aguja-plasencia-de-jalon',
    ])
    const inicio = porGrisen.node_ids.indexOf('calatayud')
    expect(porGrisen.node_ids.slice(inicio, inicio + 7)).toEqual(['calatayud', ...enlace, 'grisen', 'cabanas-de-ebro'])
    const [vuelta] = findRoutes(grafo, 'pamplona', ATOCHA)
    expect(vuelta.segment_ids).toEqual([...porGrisen.segment_ids].reverse())
    // Por Casetas se llega también, pero el tren tiene que invertir la marcha.
    expect(porCasetas.length_km).toBe(462.6)
    expect(porCasetas.segment_ids).not.toContain(GRISEN)
    expect(porCasetas.reverse_node_ids).toEqual(['casetas'])
    // No se pasa de Recoletos a la alta velocidad en Chamartín.
    const aLogrono = findRoutes(grafo, ATOCHA, 'logrono')
    expect(aLogrono.slice(0, 6).map((r) => [r.length_km, r.reverse_node_ids, r.segment_ids.includes(GRISEN)])).toEqual([
      [429.6, [], true],
      [451.2, ['casetas'], false],
      [463.1, [], true],
      [463.9, [], true],
      [484.7, ['casetas'], false],
      [485.5, ['casetas'], false],
    ])
    expect(aLogrono[2].line_ids).toEqual(['enlace-atocha-chamartin', 'madrid-guadalajara', 'guadalajara-casetas', EBRO])
    expect(aLogrono[3].line_ids).toEqual(['enlace-tunel-sol', 'madrid-guadalajara', 'guadalajara-casetas', EBRO])
    const [porPio, porRecoletos, porSolYHaro] = aLogrono.slice(6)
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
    await expect(recorrido).toContainText('441,0 km')
    await expect(page.getByTestId('recorrido').nth(1)).toContainText('462,6 km')
    await expect(page.getByTestId('recorrido').nth(1).getByTestId('recorrido-inversion')).toContainText('Casetas')
    await expect(recorrido).toContainText('Castejón de Ebro')
  })

  test('el enlace de Grisén tiene su ficha, con sus dos estaciones y los trenes que pasan', async ({ page }) => {
    await page.goto('/linea/enlace-grisen')
    await expect(page.getByRole('heading', { name: 'Enlace de Grisén a Cabañas de Ebro' })).toBeVisible()
    for (const [nombre, id] of [['Grisén', 'grisen'], ['Cabañas de Ebro', 'cabanas-de-ebro']]) {
      await page.getByTestId('esquema').getByRole('button', { name: new RegExp(`^${nombre}`) }).click()
      await expect(page).toHaveURL(new RegExp(`/nodo/${id}$`))
      await expect(page.getByTestId('nodo-lineas')).toContainText('Enlace de Grisén a Cabañas de Ebro')
      await page.goto('/linea/enlace-grisen')
    }
    await page.goto(`/tramo/${GRISEN}`)
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toBeVisible()
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await expect(ficha.getByTestId('tramo-vias')).toHaveText('Vía doble')
    await expect(ficha.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
    await expect(ficha.getByTestId('lista-servicios')).toContainText('Intercity')
    await expect(ficha.getByTestId('interrupcion')).toHaveCount(0)
  })
})
