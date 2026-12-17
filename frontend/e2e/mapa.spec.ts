import { expect, test, type Page } from '@playwright/test'
import type { FeatureCollection } from 'geojson'
import type { GeoJSONSource, Map as MapLibreMap } from 'maplibre-gl'

import { IBERIA_BOUNDS, IBERIA_BOUNDS_MOVIL, SPAIN_BOUNDS } from '../src/map/bounds.ts'
import { indice as instantanea } from './instantanea.ts'
import { abrirLinea } from './navegar.ts'

// El visor expone el mapa en window.__onielMap en desarrollo, que es como lo arranca Playwright.
// Las pruebas se tipan con la configuración de Node, sin DOM, así que dentro del navegador se llega
// a él por globalThis (el código de page.evaluate se serializa: no puede usar funciones de fuera).
type ConMapa = { __onielMap?: MapLibreMap }

async function mapaListo(page: Page) {
  await page.goto('/')
  await expect(page.locator('.maplibregl-canvas')).toBeVisible()
  await page.waitForFunction(() => (globalThis as unknown as ConMapa).__onielMap?.loaded() === true)
}

test.describe('Navegar por el mapa', () => {
  test('la vía se dibuja sin esperar a las teselas del mapa base', async ({ page }) => {
    // Las teselas de OpenFreeMap no llegan nunca: como con una conexión muy lenta.
    await page.route(/tiles\.openfreemap\.org\/.*\.pbf/, () => {})
    await page.goto('/')
    await page.waitForFunction(() => (globalThis as unknown as ConMapa).__onielMap?.getSource('oniel-segments') !== undefined)
    const estado = await page.evaluate(() => {
      const map = (globalThis as unknown as ConMapa).__onielMap!
      return { cargado: map.loaded(), capaDeVia: map.getLayer('oniel-segments') !== undefined }
    })
    expect(estado).toEqual({ cargado: false, capaDeVia: true })
  })

  test('el encuadre inicial abarca toda la red cargada', async ({ page }, testInfo) => {
    await mapaListo(page)
    const indice = (await (await page.request.get('/data/index.json')).json()) as { nodes: { id: string; lon: number; lat: number }[] }
    // la caja del encuadre contiene todos los nodos: si una línea nueva se sale, hay que ensancharla
    const [[oeste, sur], [este, norte]] = SPAIN_BOUNDS
    for (const n of indice.nodes) {
      expect(n.lon, `${n.id}: longitud`).toBeGreaterThan(oeste)
      expect(n.lon, `${n.id}: longitud`).toBeLessThan(este)
      expect(n.lat, `${n.id}: latitud`).toBeGreaterThan(sur)
      expect(n.lat, `${n.id}: latitud`).toBeLessThan(norte)
    }
    // La red entera se ve al abrir en las dos pantallas: en escritorio, a la derecha del panel; en el
    // móvil, entre la cabecera y la hoja plegada. El encuadre es la península entera (`SPAIN_BOUNDS`)
    // y cabe en las dos, de Fisterra al cabo de Creus: en el móvil, desde que tiene su propia caja,
    // más alta, y un zoom mínimo más bajo (`IBERIA_BOUNDS_MOVIL`); se comprueba más abajo.
    const movil = testInfo.project.name === 'movil'
    const lienzo = await page.locator('.maplibregl-canvas').boundingBox()
    const cabecera = await page.locator('.cabecera').boundingBox()
    const panel = await page.getByTestId('vista-red').boundingBox()
    const asa = movil ? await page.getByRole('button', { name: 'Ampliar el panel' }).boundingBox() : null
    const izquierda = movil ? 0 : panel!.x + panel!.width - lienzo!.x
    const abajo = movil ? asa!.y - lienzo!.y : lienzo!.height
    const puntos = await page.evaluate(
      (nodos) =>
        nodos.map((n) => {
          const p = (globalThis as unknown as ConMapa).__onielMap!.project([n.lon, n.lat])
          return { id: n.id, x: p.x, y: p.y }
        }),
      indice.nodes,
    )
    for (const p of puntos) {
      expect(p.x, `${p.id}: ${movil ? 'dentro del lienzo' : 'a la derecha del panel'}`).toBeGreaterThan(izquierda)
      expect(p.x, `${p.id}: dentro del lienzo`).toBeLessThan(lienzo!.width)
      expect(p.y, `${p.id}: bajo la cabecera`).toBeGreaterThan(cabecera!.y + cabecera!.height - lienzo!.y)
      expect(p.y, `${p.id}: ${movil ? 'sobre la hoja' : 'dentro del lienzo'}`).toBeLessThan(abajo)
    }
    // además, las cuatro esquinas de la península caben en ese mismo hueco
    const esquinas = await page.evaluate(
      (caja) =>
        [caja[0], caja[1]].map((c) => {
          const p = (globalThis as unknown as ConMapa).__onielMap!.project(c)
          return { x: p.x, y: p.y }
        }),
      SPAIN_BOUNDS,
    )
    const [suroeste, nordeste] = esquinas
    expect(suroeste.x, `Fisterra: ${movil ? 'dentro del lienzo' : 'a la derecha del panel'}`).toBeGreaterThan(izquierda)
    expect(nordeste.x, 'cabo de Creus: dentro del lienzo').toBeLessThan(lienzo!.width)
    expect(nordeste.y, 'Estaca de Bares: bajo la cabecera').toBeGreaterThan(cabecera!.y + cabecera!.height - lienzo!.y)
    expect(suroeste.y, `Tarifa: ${movil ? 'sobre la hoja' : 'dentro del lienzo'}`).toBeLessThan(abajo)
  })

  test('el mapa no sale de la península ni de sus vecinos', async ({ page }, testInfo) => {
    await mapaListo(page)
    const vistas = await page.evaluate(() => {
      const map = (globalThis as unknown as ConMapa).__onielMap!
      const encuadre = () => map.getBounds().toArray() as [[number, number], [number, number]]
      map.jumpTo({ center: [10, 51], zoom: 5 }) // Alemania
      const alemania = encuadre()
      map.jumpTo({ center: [-100, 40], zoom: 0 }) // Estados Unidos, con el zoom del planeta entero
      const eeuu = encuadre()
      map.jumpTo({ center: [-4, 40], zoom: 0 }) // alejar al máximo sobre España
      const alejado = encuadre()
      return { alemania, eeuu, alejado }
    })
    // el móvil tiene su propia caja, más alta y más estrecha por el oeste
    const [[oeste, sur], [este, norte]] = testInfo.project.name === 'movil' ? IBERIA_BOUNDS_MOVIL : IBERIA_BOUNDS
    const holgura = 1e-6
    for (const [nombre, [[w, s], [e, n]]] of Object.entries(vistas)) {
      expect(w, `${nombre}: borde oeste`).toBeGreaterThanOrEqual(oeste - holgura)
      expect(e, `${nombre}: borde este`).toBeLessThanOrEqual(este + holgura)
      expect(s, `${nombre}: borde sur`).toBeGreaterThanOrEqual(sur - holgura)
      expect(n, `${nombre}: borde norte`).toBeLessThanOrEqual(norte + holgura)
    }
  })

  test('el mapa se queda con el norte arriba aunque se arrastre con el botón derecho', async ({ page }) => {
    await mapaListo(page)
    const caja = await page.locator('.maplibregl-canvas').boundingBox()
    expect(caja).not.toBeNull()
    const x = caja!.x + caja!.width * 0.7
    const y = caja!.y + caja!.height * 0.35
    await page.mouse.move(x, y)
    await page.mouse.down({ button: 'right' })
    await page.mouse.move(x + 160, y + 80, { steps: 12 })
    await page.mouse.up({ button: 'right' })
    const giro = await page.evaluate(() => {
      const map = (globalThis as unknown as ConMapa).__onielMap!
      return { bearing: map.getBearing(), pitch: map.getPitch() }
    })
    expect(giro).toEqual({ bearing: 0, pitch: 0 })
  })

  test('al ensanchar la ventana de móvil a escritorio, el tramo seleccionado se vuelve a encuadrar fuera del panel', async ({ page }) => {
    const avisos: string[] = []
    page.on('console', (m) => {
      if (/cannot fit/i.test(m.text())) avisos.push(m.text())
    })
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto('/tramo/lav-madrid-sevilla:urda:ciudad-real')
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await page.waitForFunction(() => (globalThis as unknown as ConMapa).__onielMap?.loaded() === true)
    await page.setViewportSize({ width: 1280, height: 800 })
    // los dos extremos del tramo (Urda y Ciudad Real) caben en el hueco que deja el panel, de 440 px
    const extremos = () =>
      page.evaluate(() => {
        const map = (globalThis as unknown as ConMapa).__onielMap!
        if (map.isMoving()) return null
        return [map.project([-3.821849, 39.418953]), map.project([-3.913263, 38.985441])].map((p) => ({ x: p.x, y: p.y }))
      })
    await expect
      .poll(async () => {
        const e = await extremos()
        return e !== null && e.every((p) => p.x > 440 && p.x < 1280 && p.y > 0 && p.y < 800)
      })
      .toBe(true)
    // MapLibre no ha descartado el encuadre por medir todavía el lienzo del móvil
    expect(avisos).toEqual([])
  })
})

/** Espera a que el mapa deje de moverse y devuelve su encuadre: [[oeste, sur], [este, norte]]. */
async function encuadre(page: Page) {
  await page.waitForFunction(() => !(globalThis as unknown as ConMapa).__onielMap!.isMoving())
  return page.evaluate(() => (globalThis as unknown as ConMapa).__onielMap!.getBounds().toArray() as [[number, number], [number, number]])
}

/** La vía única ya llega hasta Portbou. La caja se contrasta en píxeles para
 * comprobar que se ajusta al hueco de la pantalla al cambiar de extremos. */
async function encuadraLaViaUnica(page: Page) {
  const puntos = instantanea.segment_features.features.flatMap((f) =>
    f.properties.tracks === 1 && f.geometry.type === 'LineString' ? f.geometry.coordinates : [],
  )
  const longitudes = puntos.map((p) => p[0]!)
  const latitudes = puntos.map((p) => p[1]!)
  const oeste = Math.min(...longitudes)
  const este = Math.max(...longitudes)
  const sur = Math.min(...latitudes)
  const norte = Math.max(...latitudes)
  expect(oeste).toBeLessThan(-6.98)
  expect(este).toBeGreaterThan(3.15)
  expect(sur).toBeLessThan(37.12)
  expect(norte).toBeGreaterThan(42.53)
  await expect.poll(() => page.evaluate(({ oeste, este, sur, norte }) => {
    const map = (globalThis as unknown as ConMapa).__onielMap!
    if (map.isMoving()) return false
    const { x: izquierda, y: arriba } = map.project([oeste, norte])
    const { x: derecha, y: abajo } = map.project([este, sur])
    const ancho = map.getCanvas().clientWidth
    const alto = map.getCanvas().clientHeight
    const movil = ancho < 700
    // Ningún extremo se pierde detrás del panel. Al menos uno de los dos
    // ejes debe aprovechar el espacio hasta el margen, con dos píxeles de tolerancia.
    const lateral = movil ? 24 : 60
    const superior = movil ? 64 : 80
    const cabe = izquierda >= (movil ? 0 : 440) && derecha <= ancho && arriba >= 0 && abajo <= alto
    return cabe && (Math.abs(ancho - derecha - lateral) < 2 || Math.abs(arriba - superior) < 2)
  }, { oeste, este, sur, norte })).toBe(true)
}

test.describe('Trazo de la vía', () => {
  test('el mapa separa el tipo de línea del número de vías y el esquema usa los mismos trazos', async ({ page }) => {
    await mapaListo(page)
    const trazos = await page.evaluate(() => {
      const map = (globalThis as unknown as ConMapa).__onielMap!
      const vistos = new Set<string>()
      for (const f of map.querySourceFeatures('oniel-segments')) vistos.add(`${f.properties.tipo}/${f.properties.vias}`)
      return [...vistos].sort()
    })
    // la alta velocidad de vía única es la de Antequera a Granada desde la bifurcación Archidona
    expect(trazos).toEqual(['alta-velocidad/1', 'alta-velocidad/2', 'convencional/1', 'convencional/2'])
    // cada trazo tiene su capa de dibujo: filete, trazos blancos y trazos espaciados
    const capas = await page.evaluate(() => {
      const map = (globalThis as unknown as ConMapa).__onielMap!
      return ['oniel-segments-filete', 'oniel-segments-ticks', 'oniel-segments-ticks-unica'].map((id) => map.getLayer(id) !== undefined)
    })
    expect(capas).toEqual([true, true, true])

    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click() // en móvil, la hoja empieza plegada
    await abrirLinea(page, 'lav-madrid-sevilla')
    await expect(page.locator('[data-testid="esquema"] [data-trazo="alta-velocidad"]').first()).toBeAttached()
    await page.getByTestId('volver-red').click()
    await abrirLinea(page, 'convencional-madrid-alcazar-cordoba')
    await expect(page.locator('[data-testid="esquema"] [data-trazo="convencional"]').first()).toBeAttached()
    await expect(page.locator('[data-testid="esquema"] [data-trazo="via-unica"]').first()).toBeAttached()
    await expect(page.locator('[data-testid="esquema"] [data-trazo="alta-velocidad"]')).toHaveCount(0)
  })

  test('el trazo de Portbou en los dos anchos se clasifica como vía única convencional', async ({ page }) => {
    await mapaListo(page)
    for (const id of ['portbou-iberico', 'portbou-estandar']) {
      await page.goto('/linea/' + id)
      await expect(page.getByTestId('esquema')).toBeVisible()
      await expect.poll(() => page.evaluate((line) => {
        const map = (globalThis as unknown as ConMapa).__onielMap
        if (!map?.getSource('oniel-segments')) return []
        const tipos = map.querySourceFeatures('oniel-segments')
          .filter((f) => f.properties.line_id === line)
          .map((f) => [f.properties.tipo, f.properties.vias].join('/'))
        return [...new Set(tipos)]
      }, id)).toEqual(['convencional/1'])
    }
  })

  test('la leyenda muestra los tres trazos y resalta en el mapa el que se señala', async ({ page }, info) => {
    test.skip(info.project.name === 'movil', 'la leyenda solo existe en escritorio')
    await mapaListo(page)
    const opacidad = () =>
      page.evaluate(async () => {
        const map = (globalThis as unknown as ConMapa).__onielMap!
        const source = 'oniel-segments'
        const datos = (await (map.getSource(source) as GeoJSONSource).getData()) as FeatureCollection
        const enteros = new Set<string>()
        for (const f of datos.features) {
          if (map.getFeatureState({ source, id: f.id! })?.atenuado) continue
          enteros.add(f.properties?.vias === 1 ? 'via-unica' : String(f.properties?.tipo))
        }
        return [...enteros].sort()
      })
    const capas = await page.evaluate(() => {
      const map = (globalThis as unknown as ConMapa).__onielMap!
      return ['', '-ticks', '-ticks-unica', '-filete'].map((s) => map.getPaintProperty('oniel-segments' + s, 'line-opacity'))
    })
    expect(capas).toEqual(Array(4).fill(['case', ['boolean', ['feature-state', 'atenuado'], false], 0.18, 1]))
    const todos = ['alta-velocidad', 'convencional', 'via-unica']
    const mapa = page.getByTestId('mapa')
    await expect(page.getByTestId('leyenda-alta-velocidad')).toHaveText('Alta velocidad')
    await expect(page.getByTestId('leyenda-convencional')).toHaveText('Línea convencional')
    await expect(page.getByTestId('leyenda-via-unica')).toHaveText('Vía única')
    await expect.poll(opacidad).toEqual(todos)

    // pasar por encima resalta sin fijar y sin mover el mapa
    const antes = await encuadre(page)
    await page.getByTestId('leyenda-via-unica').hover()
    await expect(mapa).toHaveAttribute('data-resaltado', 'via-unica')
    await expect.poll(opacidad).toEqual(['via-unica'])
    expect(await encuadre(page)).toEqual(antes)
    await page.mouse.move(700, 400)
    await expect(mapa).not.toHaveAttribute('data-resaltado')
    await expect.poll(opacidad).toEqual(todos)

    // un clic lo deja fijado; otro lo suelta
    await page.getByTestId('leyenda-alta-velocidad').click()
    await page.mouse.move(700, 400)
    await expect(mapa).toHaveAttribute('data-resaltado', 'alta-velocidad')
    await expect(page.getByTestId('leyenda-alta-velocidad')).toHaveAttribute('aria-pressed', 'true')
    await expect.poll(opacidad).toEqual(['alta-velocidad'])
    await page.getByTestId('leyenda-alta-velocidad').click()
    await page.mouse.move(700, 400)
    await expect(mapa).not.toHaveAttribute('data-resaltado')

    await expect.poll(opacidad).toEqual(todos)
    await page.getByTestId('leyenda-convencional').hover()
    await expect.poll(opacidad).toEqual(['convencional'])

    // al fijar un trazo, el mapa lo encuadra
    await page.getByTestId('leyenda-via-unica').click()
    await encuadraLaViaUnica(page)
  })

  test('en escritorio la escala no queda detrás de la leyenda aunque la atribución esté desplegada', async ({ page }, info) => {
    test.skip(info.project.name === 'movil', 'la leyenda sobre el mapa solo existe en escritorio')
    await mapaListo(page)
    const atribucion = page.locator('.maplibregl-ctrl-attrib')
    await expect(atribucion).toHaveClass(/maplibregl-compact-show/)
    const [leyenda, escala, a] = [await page.locator('.leyenda').boundingBox(), await page.locator('.maplibregl-ctrl-scale').boundingBox(), await atribucion.boundingBox()]
    // la escala va en el renglón de la atribución, a su izquierda y por debajo de la leyenda
    expect(leyenda && escala && a && escala.y >= leyenda.y + leyenda.height && escala.x + escala.width <= a.x).toBe(true)
  })

  test('en el móvil la escala y el botón de la atribución caben en un renglón tras el primer toque', async ({ page }, info) => {
    test.skip(info.project.name !== 'movil', 'en escritorio hay sitio para las dos')
    await mapaListo(page)
    const atribucion = page.locator('.maplibregl-ctrl-attrib')
    const escala = page.locator('.maplibregl-ctrl-scale')
    // al llegar, la atribución está desplegada y la escala va encima
    await expect(atribucion).toHaveClass(/maplibregl-compact-show/)
    // un toque en cualquier parte, aquí en el panel, la pliega
    await page.getByRole('button', { name: 'Ampliar el panel' }).click()
    await expect(atribucion).not.toHaveClass(/maplibregl-compact-show/)
    // con la hoja abierta el mapa es muy bajo y la escala se quita; al recogerla, vuelve junto a «i»
    await expect(escala).toBeHidden()
    await page.getByRole('button', { name: 'Reducir el panel' }).click()
    await expect(escala).toBeVisible()
    const [a, e] = [await atribucion.boundingBox(), await escala.boundingBox()]
    expect(a && e && Math.abs(a.y + a.height - (e.y + e.height)) <= 2 && e.x + e.width <= a.x).toBe(true)
    // el botón «i» la vuelve a enseñar entera, con su enlace a OpenStreetMap
    await atribucion.locator('.maplibregl-ctrl-attrib-button').click()
    await expect(atribucion.getByRole('link', { name: 'OpenStreetMap' })).toBeVisible()
  })

  test('en el móvil la leyenda de los trazos va sobre el esquema y resalta el que se toca', async ({ page }, info) => {
    test.skip(info.project.name !== 'movil', 'en escritorio la leyenda va sobre el mapa')
    await mapaListo(page)
    await page.getByRole('button', { name: 'Ampliar el panel' }).click()
    const mapa = page.getByTestId('mapa')
    const leyenda = page.getByTestId('leyenda-trazos')
    // la vista de la red no la lleva: la lista de líneas ya enseña la muestra de cada tipo
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await expect(leyenda).toHaveCount(0)

    // en la vista de una línea, los tres trazos sobre el esquema
    await page.goto('/linea/lav-madrid-sevilla')
    await expect(leyenda.getByRole('button')).toHaveText(['Alta velocidad', 'Línea convencional', 'Vía única'])
    await page.getByTestId('leyenda-via-unica').click()
    await expect(mapa).toHaveAttribute('data-resaltado', 'via-unica')
    await expect(page.getByTestId('leyenda-via-unica')).toHaveAttribute('aria-pressed', 'true')
    // y el mapa lo encuadra, aunque esa línea no tenga vía única
    await encuadraLaViaUnica(page)
    await page.getByTestId('leyenda-via-unica').click()
    await expect(mapa).not.toHaveAttribute('data-resaltado')

    // al abrir un tramo, el resaltado se suelta
    await page.getByTestId('leyenda-alta-velocidad').click()
    await expect(mapa).toHaveAttribute('data-resaltado', 'alta-velocidad')
    await page.getByTestId('esquema-tramo-5').click()
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(leyenda).toHaveCount(0)
    await expect(mapa).not.toHaveAttribute('data-resaltado')
  })
})
