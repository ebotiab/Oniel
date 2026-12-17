import { expect, test, type Page } from '@playwright/test'
import type { Map as MapLibreMap } from 'maplibre-gl'
import { FICHA_RED } from './instantanea.ts'
import { abrirLinea } from './navegar.ts'

// La red se carga por partes: al arrancar solo el índice; el detalle de cada línea, al abrirla o al
// acercar el mapa. Vale igual con la instantánea estática (/data/…) que con la API (/api/lines…).

const LAV = 'lav-madrid-sevilla'
const MZCR = 'manzanares-ciudad-real'

/** Anota qué partes de la red pide la página: el índice, cada línea y la red entera (que ya no debe pedirse). */
function partesPedidas(page: Page) {
  const pedidas = { indice: 0, lineas: [] as string[], redEntera: 0 }
  page.on('request', (req) => {
    const ruta = new URL(req.url()).pathname
    if (/\/(data\/index\.json|api\/lines)$/.test(ruta)) pedidas.indice++
    if (/\/(data\/network\.json|api\/network|data\/segment-counts\.json)$/.test(ruta)) pedidas.redEntera++
    const linea = /\/(?:data\/lines\/([^/]+)\.json|api\/lines\/([^/]+))$/.exec(ruta)
    if (linea) pedidas.lineas.push(decodeURIComponent(linea[1] ?? linea[2]!))
  })
  return pedidas
}

async function abrirHoja(page: Page) {
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
}

test.describe('Carga de la red por partes', () => {
  test('el arranque descarga solo el índice, que es ligero', async ({ page, request }) => {
    const pedidas = partesPedidas(page)
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await expect(page.getByTestId('ficha-red')).toContainText(FICHA_RED)
    await expect(page.locator('.maplibregl-canvas')).toBeVisible()
    await page.waitForTimeout(1_500) // margen para una petición que no debe llegar
    expect(pedidas.indice).toBeGreaterThan(0)
    expect(pedidas.lineas).toEqual([])
    expect(pedidas.redEntera).toBe(0)
    // El índice lleva toda la red con geometría simplificada y un presupuesto por línea.
    const indice = await (await request.get('/data/index.json')).body()
    // Las anotaciones de red (interrupciones, proyectos) van enteras en el índice y no dependen de la
    // geometría: la red mantiene su tope y ellas tienen el suyo. Cuando no quepan, su detalle se pedirá aparte.
    // Tampoco los lados de cada bifurcación (`turns`), que dicen qué giros permiten las vías: no son geometría.
    const { annotations, interruptions, turns, ...red } = JSON.parse(indice.toString('utf-8')) as Record<string, unknown>
    const bytes = (parte: unknown) => Buffer.byteLength(JSON.stringify(parte))
    // El tope de la red crece con ella: 20 KB sin comprimir por línea cargada (hoy son 15 KB de media).
    expect(bytes(red)).toBeLessThan(20_000 * (red.lines as unknown[]).length)
    // El de las anotaciones subió de 45 a 70 KB con los proyectos de la alta velocidad de Extremadura,
    // que traen muchos hitos y un esbozo propio, y los de la línea de València a Camp de Tarragona:
    // de 70 a 75 KB con la «Y» vasca, y de 75 a 85 KB con los dos proyectos de la línea de València a
    // Alicante por Xàtiva: hoy pesan 75,3 KB.
    // Los dos cortes programados de Haro llevan las anotaciones y su alias a 84,7 KB compactos
    // y 87,7 KB en la instantánea del importador. Los dos presupuestos pasan a 90 KB.
    // Desde el corte de la R13 cada aviso viaja una sola vez en el índice estático.
    expect(interruptions).toBeUndefined()
    expect(bytes({ annotations, interruptions })).toBeLessThan(90_000)
    // Los lados son un número por cada extremo de tramo que no es una estación: 60 bytes por tramo sobran (hoy, 33).
    expect(bytes(turns)).toBeLessThan(60 * (red.segment_features as { features: unknown[] }).features.length)
    // Compararlo con cinco detalles concretos dejaba de servir al ampliar la red. El presupuesto
    // por línea de arriba se calcula con la instantánea y sigue detectando un índice excesivo.
  })

  test('el detalle de una línea se pide al abrirla, y una sola vez', async ({ page }) => {
    // abre tres veces una línea desde la lista, y cada vez despliega solo la zona de esa línea: abrirlas
    // todas no cabía en el minuto de la prueba en el móvil del CI (e2e/navegar.ts)
    const pedidas = partesPedidas(page)
    await page.goto('/')
    await abrirHoja(page)
    await abrirLinea(page, LAV)
    await expect(page.getByTestId('esquema')).toBeVisible()
    await expect(page.getByTestId('esquema-rotulo-trenes').or(page.getByTestId('esquema-tramo-1')).first()).toBeVisible()
    await expect.poll(() => new Set(pedidas.lineas)).toEqual(new Set([LAV]))

    // una segunda línea pide su detalle; volver a la primera no la pide otra vez
    await page.getByTestId('volver-red').click()
    await abrirLinea(page, MZCR)
    await expect(page.getByRole('heading', { name: /Manzanares – Ciudad Real/ })).toBeVisible()
    // (al encuadrarla, el mapa queda cerca y puede pedir también las vecinas)
    await expect.poll(() => pedidas.lineas).toContain(MZCR)
    const antes = pedidas.lineas.filter((l) => l === LAV).length
    await page.getByTestId('volver-red').click()
    await abrirLinea(page, LAV)
    await expect(page.getByTestId('esquema')).toBeVisible()
    await page.waitForTimeout(1_500) // margen para una petición que no debe llegar
    expect(pedidas.lineas.filter((l) => l === LAV).length).toBe(antes)
  })

  test('un enlace directo a un tramo de una línea sin cargar muestra el tramo y pide su línea', async ({ page }) => {
    const pedidas = partesPedidas(page)
    await page.goto(`/tramo/${MZCR}:daimiel:almagro`)
    await abrirHoja(page)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByRole('heading', { name: /Daimiel/ })).toBeVisible()
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
    await expect(page.getByTestId('lista-servicios').locator('li').first()).toBeVisible()
    await expect.poll(() => pedidas.lineas).toContain(MZCR)
    expect(pedidas.redEntera).toBe(0)
    // «Toda la línea» lleva a su esquema, ya con el detalle cargado
    await page.getByRole('button', { name: /Toda la línea/ }).click()
    await expect(page.getByTestId('esquema')).toBeVisible()
    await expect(page).toHaveURL(new RegExp(`/linea/${MZCR}$`))
  })

  test('un enlace directo a una estación muestra su descripción, que llega con la línea', async ({ page }) => {
    const pedidas = partesPedidas(page)
    await page.goto('/nodo/puertollano')
    await abrirHoja(page)
    await expect(page.getByTestId('detalle-nodo')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Puertollano' })).toBeVisible()
    await expect.poll(() => pedidas.lineas).toContain(LAV)
    await expect(page.getByTestId('detalle-nodo')).toContainText(/alta velocidad/i)
  })

  test('el encuadre inmediato de Portbou carga las vecinas de la frontera', async ({ page }) => {
    const pedidas = partesPedidas(page)
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.goto('/linea/portbou-estandar')
    await expect(page.getByTestId('cabecera-linea')).toBeAttached()
    await expect.poll(() => pedidas.lineas).toContain('portbou-iberico')
    expect(pedidas.lineas).toContain('portbou-estandar')
    expect(pedidas.lineas).not.toContain('baipas-lleida')
  })

  test('la respuesta de una línea durante el viaje del mapa no descarga las líneas de paso', async ({ page }) => {
    const pedidas = partesPedidas(page)
    await page.emulateMedia({ reducedMotion: 'no-preference' })
    // Retenemos la respuesta de Daimiel hasta que el mapa pase por Madrid camino de Aranda.
    const solicitud = page.waitForRequest((r) => r.url().includes('/lines/' + MZCR))
    let entregar!: () => void
    const espera = new Promise<void>((resolve) => { entregar = resolve })
    await page.route('**/lines/' + MZCR + '*', async (route) => {
      await espera
      await route.continue()
    })
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await page.waitForFunction(() => (globalThis as unknown as { __onielMap?: MapLibreMap }).__onielMap?.getLayer('oniel-nodes-stations') !== undefined)
    await page.evaluate(() => {
      const mapa = (globalThis as unknown as { __onielMap: MapLibreMap }).__onielMap
      mapa.jumpTo({ center: [-3.60408, 39.06129], zoom: 13 })
    })
    await solicitud
    expect(pedidas.lineas).not.toContain(LAV)
    await page.evaluate(() => {
      const mapa = (globalThis as unknown as { __onielMap: MapLibreMap }).__onielMap
      // El tramo intermedio se mantiene a la vista el tiempo necesario para recibir el detalle.
      mapa.easeTo({
        center: [-3.775, 41.723],
        duration: 2500,
        easing: (t) => t < 0.85 ? 0.5 : 0.5 + (t - 0.85) / 0.3,
      })
    })
    await page.waitForFunction(() => {
      const mapa = (globalThis as unknown as { __onielMap: MapLibreMap }).__onielMap
      return mapa.isMoving() && mapa.getBounds().contains([-3.69, 40.406])
    })
    const recibida = page.waitForResponse((r) => r.url().includes('/lines/' + MZCR) && r.ok())
    entregar()
    await recibida
    await page.waitForFunction(() => !(globalThis as unknown as { __onielMap: MapLibreMap }).__onielMap.isMoving())
    expect(pedidas.lineas).toContain(MZCR)
    expect(pedidas.lineas).not.toContain(LAV)
  })

  test('al acercar el mapa a una línea se pide su geometría completa', async ({ page }) => {
    const pedidas = partesPedidas(page)
    await page.goto('/')
    await expect(page.locator('.maplibregl-canvas')).toBeVisible()
    await page.waitForTimeout(1_500) // margen para una petición que no debe llegar
    expect(pedidas.lineas).toEqual([])
    // Sin abrir ninguna línea: basta con acercar el mapa a Daimiel, en la línea Manzanares – Ciudad Real.
    await page.evaluate(() => {
      const mapa = (globalThis as unknown as { __onielMap: { jumpTo: (o: { center: [number, number]; zoom: number }) => void } }).__onielMap
      mapa.jumpTo({ center: [-3.615, 39.07], zoom: 11 })
    })
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await expect.poll(() => pedidas.lineas).toContain(MZCR)
  })
})
