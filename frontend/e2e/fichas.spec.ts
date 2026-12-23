import { expect, test, type Page } from '@playwright/test'

import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'
import { abrirLinea, irA } from './navegar.ts'

const TRAMO = 'lav-madrid-sevilla:urda:ciudad-real'

/** En el móvil la ficha vive en la hoja inferior: hay que ampliarla para verla entera. */
async function abrirHoja(page: Page) {
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
}

test.describe('Fichas: lo esencial primero y el detalle plegado', () => {
  test('una parada sin subida ni bajada lo dice y muestra el tramo comercial del tren', async ({ page }) => {
    for (const [estacion, nombre, hora, trayecto, aviso] of [
      ['cuenca-fernando-zobel', 'AVE 05170', '18:32', 'León → València-Joaquín Sorolla', 'Sin subida ni bajada'],
      ['requena-utiel', 'AVE 05170', '19:07', 'León → València-Joaquín Sorolla', 'Sin subida ni bajada'],
      ['girona', 'TGV 9708', '10:04', 'Barcelona-Sants → Paris Gare de Lyon', 'Solo subida'],
    ] as const) {
      await page.goto('/nodo/' + estacion)
      const tren = page.getByTestId('detalle-nodo').locator('.lista-servicios li').filter({ hasText: nombre })
      await expect(tren).toHaveCount(1)
      await expect(tren.locator('.hora')).toHaveText(hora)
      await expect(tren).toContainText(trayecto)
      await expect(tren).toContainText(aviso)
    }
  })

  test('los extremos comerciales de un viaje respetan los permisos del horario @api', async ({ request }) => {
    test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Las consultas usan fechas ajenas al día de referencia.')
    for (const [date, numero, origen, destino, estaciones] of [
      ['2026-12-24', '01152', 'València-Estació del Nord', 'Barcelona-Sants', [
        ['valencia-estacio-del-nord', true, false], ['barcelona-sants', false, true],
        ['girona', false, false], ['figueres-vilafant', false, false],
      ]],
      ['2026-07-03', '6420', 'Madrid-Puerta de Atocha', 'Málaga-María Zambrano', [
        ['barcelona-sants', false, false], ['zaragoza-delicias', false, false], ['madrid-puerta-de-atocha', true, false],
      ]],
      ['2026-07-03', '6425', 'Córdoba', 'Barcelona-Sants', [
        ['malaga-maria-zambrano', false, false], ['cordoba', true, false], ['barcelona-sants', false, true],
      ]],
      // en Navidad sale de Girona; en enero viene de Figueres sin admitir viajeros hasta allí
      ['2027-01-15', '15770', 'Girona', 'Barcelona-Sants', [
        ['figueres', false, false], ['flaca', false, false], ['girona', true, false],
      ]],
    ] as const) {
      for (const [id, boards, alights] of estaciones) {
        const r = await request.get('/api/nodes/' + id + '/services', { params: { date } })
        expect(r.ok()).toBeTruthy()
        const ficha = await r.json() as NodeServicesOut
        const paradas = ficha.calls.filter(c => c.train_number === numero)
        expect(paradas).toHaveLength(1)
        expect(paradas[0]).toMatchObject({ origin_name: origen, destination_name: destino, boards, alights })
        if (id === 'valencia-estacio-del-nord') {
          expect(ficha.destinations?.some(d => d.node_id === 'girona' || d.node_id === 'figueres-vilafant')).toBe(false)
        }
      }
    }
    // El tren pasa por la vía aunque el horario de viajeros acabe antes.
    const r = await request.get('/api/segments/lav-barcelona-figueres:girona:figueres-vilafant/services', { params: { date: '2026-12-24' } })
    expect(r.ok()).toBeTruthy()
    const pasos = (await r.json() as SegmentServicesOut).passes.filter(p => p.service.train_number === '01152')
    expect(pasos).toHaveLength(1)
    expect(pasos[0]).toMatchObject({ enter: '19:20', exit: '19:34' })
  })

  test('en una parada intermedia se ve qué hora y qué permiso corresponden al viajero', async ({ page }) => {
    await page.goto('/nodo/la-llosa')
    const lista = page.getByTestId('detalle-nodo').locator('.lista-servicios li')
    const bajada = lista.filter({ hasText: 'Regional 14443' })
    await expect(bajada.locator('.hora')).toHaveText('16:33')
    await expect(bajada).toContainText('Solo bajada · sale a las 16:34')
    const subida = lista.filter({ hasText: 'Regional 14444' })
    await expect(subida.locator('.hora')).toHaveText('13:16')
    await expect(subida).toContainText('Solo subida · llega a las 13:15')
  })

  test('en un tramo el detalle está plegado, se abre y muestra los kilómetros medidos y la fuente', async ({ page }) => {
    await page.goto(`/tramo/${TRAMO}`)
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toBeVisible()
    // a la vista, sin abrir nada: cuánto mide, a qué velocidad se circula y cuántas vías tiene
    await expect(ficha).toContainText('51,1 km')
    await expect(ficha).toContainText('270 km/h')
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía doble')
    const detalle = page.getByTestId('mas-detalle')
    await expect(detalle.locator('summary')).toHaveText('Más detalle')
    await expect(detalle).not.toHaveAttribute('open')
    await expect(page.getByTestId('tramo-pk')).toBeHidden()
    await expect(page.getByTestId('pie-fuente')).toBeHidden()
    await detalle.locator('summary').click()
    await expect(page.getByTestId('tramo-pk')).toHaveText('del 119,8 al 170,9')
    await expect(page.getByTestId('pie-fuente')).toContainText(/Fuente del trazado: Colaboradores de OpenStreetMap, consultada el 8 de noviembre de 2026/)
    await expect(page.getByTestId('pie-fuente')).toContainText('osm-relation-1254828')
  })

  test('en un nodo el detalle está plegado, se abre y muestra el punto kilométrico, el código y la fuente', async ({ page }) => {
    await page.goto('/nodo/urda')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha).toBeVisible()
    // lo técnico no es lo primero que se lee
    await expect(ficha.locator('.sobre').first()).toHaveText('Puesto de adelantamiento y estacionamiento')
    const detalle = page.getByTestId('mas-detalle')
    await expect(detalle).not.toHaveAttribute('open')
    await expect(page.getByTestId('nodo-pk')).toBeHidden()
    await expect(ficha.getByText('37107')).toBeHidden()
    await detalle.locator('summary').click()
    await expect(page.getByTestId('nodo-pk')).toHaveText('km 119,8')
    await expect(ficha.getByText('37107')).toBeVisible()
    await expect(page.getByTestId('pie-fuente')).toContainText(/Fuente del trazado: Colaboradores de OpenStreetMap/)
  })

  test('el detalle se abre con el teclado y sigue abierto al pasar a otra ficha', async ({ page }) => {
    await page.goto(`/tramo/${TRAMO}`)
    const resumen = page.getByTestId('mas-detalle').locator('summary')
    await resumen.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByTestId('tramo-pk')).toBeVisible()
    // el nodo de un extremo: su detalle ya está abierto, porque el visitante lo dejó así
    await page.getByTestId('detalle-tramo').getByRole('button', { name: 'Ciudad Real' }).click()
    await expect(page.getByTestId('detalle-nodo')).toBeVisible()
    await expect(page.getByTestId('mas-detalle')).toHaveAttribute('open')
    await expect(page.getByTestId('nodo-pk').first()).toBeVisible()
    // y al cerrarlo, se queda cerrado en la siguiente
    await page.getByTestId('mas-detalle').locator('summary').click()
    await page.getByRole('button', { name: /Urda – Ciudad Real/ }).click()
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('mas-detalle')).not.toHaveAttribute('open')
  })

  test('en una estación compartida cada línea conserva su PK y su distancia medida', async ({ page }) => {
    await page.goto('/nodo/ciudad-real')
    const detalle = page.getByTestId('mas-detalle')
    await detalle.locator('summary').click()
    for (const [linea, medido, referencia] of [
      ['Manzanares – Ciudad Real', 'km 64,4', '261,783 km'],
      ['Madrid – Sevilla', 'km 170,9', '170,7 km'],
    ]) {
      await expect(detalle.getByText(`Distancia desde el inicio del trazado en ${linea}`, { exact: true }).locator('+ dd')).toHaveText(medido)
      await expect(detalle.locator('dt').filter({ hasText: `PK de referencia en ${linea}` }).locator('+ dd')).toHaveText(referencia)
    }
    await page.goto('/nodo/madrid-principe-pio')
    for (const destino of ['Pinar de las Rozas', 'Madrid-Atocha por el Pasillo Verde']) {
      const texto = 'Distancia desde el inicio del trazado en Enlace Madrid-Príncipe Pío – ' + destino
      const rotulo = detalle.getByText(texto, { exact: true })
      await expect(rotulo).toBeVisible()
      await expect(rotulo.locator('+ dd')).toHaveText('km 0,0')
    }
    await expect(detalle.getByRole('button', { name: 'PK de referencia' })).toHaveCount(0)
  })

  test('la línea a la vista y la página de cobertura tienen su ruta en la URL', async ({ page }) => {
    await page.goto('/')
    await abrirHoja(page)
    await expect(page).toHaveURL(/\/$/)
    await abrirLinea(page, 'manzanares-ciudad-real')
    await expect(page).toHaveURL(/\/linea\/manzanares-ciudad-real$/)
    // el enlace abre esa misma línea
    await page.goto('/linea/convencional-madrid-alcazar-cordoba')
    await page.reload()
    await expect(page.getByRole('heading', { name: /Línea convencional Madrid – Alcázar de San Juan – Córdoba/ })).toBeVisible()
    // «Toda la línea» vuelve a la línea del tramo, con su ruta
    await page.goto('/tramo/manzanares-ciudad-real:daimiel:almagro')
    await page.reload()
    await page.getByRole('button', { name: '← Toda la línea' }).click()
    await expect(page).toHaveURL(/\/linea\/manzanares-ciudad-real$/)
    await expect(page.getByRole('heading', { name: 'Línea convencional Manzanares – Ciudad Real' })).toBeVisible()
    // «Toda la red» vuelve a la vista de la red, que es la raíz
    await page.getByTestId('volver-red').click()
    await expect(page).toHaveURL(/\/$/)
    // la cobertura
    await irA(page, 'cobertura')
    await expect(page).toHaveURL(/\/cobertura$/)
    await page.reload()
    await expect(page.getByTestId('pagina-cobertura')).toBeVisible()
  })
})
