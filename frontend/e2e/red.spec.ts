import { expect, test, type Page } from '@playwright/test'
import type { FeatureCollection } from 'geojson'
import type { GeoJSONSource, Map as MapLibreMap } from 'maplibre-gl'

import { cabeceraDeZona, estacionesDeLaRed, indice, lineasConCorte, lineasDeLista, recuentoDeLaRed, renglonDe, zona, zonas } from './instantanea.ts'
import { abrirLinea, abrirZonas, irA } from './navegar.ts'

const cortesAndalucia = lineasConCorte('andalucia')
const avisoAndalucia = `${cortesAndalucia.length} líneas con un tramo sin circulación`

/** Lee el estado efectivo de las vías, también de las que quedan fuera de la vista. */
async function resaltadas(page: Page) {
  return page.evaluate(async () => {
    const map = (globalThis as unknown as { __onielMap: MapLibreMap }).__onielMap
    const source = 'oniel-segments'
    const datos = (await (map.getSource(source) as GeoJSONSource).getData()) as FeatureCollection
    const lineas = new Set<string>()
    const activos: boolean[] = []
    for (const f of datos.features) {
      const estado = map.getFeatureState({ source, id: f.id! })
      if (estado?.resaltado) lineas.add(String(f.properties?.line_id))
      activos.push(Boolean(estado?.resaltado) !== Boolean(estado?.atenuado))
    }
    // Si hay selección, cada tramo debe estar resaltado o atenuado. Al salir, ninguno.
    if (!activos.every((activo) => activo === (lineas.size > 0))) return null
    return [...lineas].sort()
  })
}

/** En el móvil la hoja empieza plegada: se amplía para ver la lista entera. */
async function abrirHoja(page: Page) {
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
}

/** Una red con muchas líneas: a las tres cargadas se les añaden copias con otro nombre, sin trazado. */
async function conMuchasLineas(page: Page, extra: number) {
  await page.route(/\/(data\/index\.json|api\/lines)$/, async (route) => {
    const res = await route.fetch()
    const net = await res.json()
    // las copias heredan la zona de su original: las dos son de Andalucía
    const [lav, conv] = [net.lines[0], net.lines[1]]
    for (let i = 0; i < extra; i++) {
      const base = i % 3 === 0 ? lav : conv
      const tipo = i % 3 === 0 ? 'de alta velocidad' : 'convencional'
      net.lines.push({ ...base, id: `prueba-${i}`, name: `Línea ${tipo} Origen ${i} – Destino ${i}`, length_km: 100 + i })
    }
    await route.fulfill({ response: res, json: net })
  })
}

test.describe('Elegir línea sin pestañas', () => {
  test('la clave de la red mantiene los dos tipos de vía al consultar el glosario', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await abrirHoja(page)
    const clave = page.getByTestId('clave-lineas')
    const convencional = clave.getByRole('button', { name: 'Línea convencional', exact: true })
    // El foco prepara la definición en el DOM. Solo los dos rótulos forman la clave visible.
    await convencional.focus()
    const nota = clave.getByTestId('termino-nota').filter({ hasText: 'Línea convencional' })
    await expect(nota).toBeAttached()
    await expect(nota).toBeHidden()
    const rotulos = clave.getByRole('button')
    await expect(rotulos).toHaveText(['Alta velocidad', 'Línea convencional'])
    await expect(rotulos.first()).toBeVisible()
    await expect(convencional).toBeVisible()
    await expect(clave).toHaveText(/^Alta velocidad\s*Línea convencional$/, { useInnerText: true })
    await convencional.click()
    await expect(nota).toBeVisible()
    await expect(nota).toContainText('ancho ibérico')
    await expect(nota).toContainText('ancho estándar')
    await expect(nota).toContainText('Portbou')
    await page.keyboard.press('Escape')
    await expect(nota).toBeHidden()
    await expect(convencional).toHaveAttribute('aria-expanded', 'false')
    await expect(rotulos).toHaveText(['Alta velocidad', 'Línea convencional'])
  })

  test('sin línea elegida, el panel muestra la vista de la red con sus líneas agrupadas por zonas', async ({ page }) => {
    await page.goto('/')
    await abrirHoja(page)
    const red = page.getByTestId('vista-red')
    await expect(red.getByRole('heading', { name: 'La red ferroviaria española, línea a línea' })).toBeVisible()
    // los totales salen de la instantánea (e2e/instantanea.ts): cuántas líneas, sin los baipases ni los enlaces, sus kilómetros y sus estaciones
    await expect(page.getByTestId('ficha-red').locator('li')).toHaveText([recuentoDeLaRed, estacionesDeLaRed])
    await expect(red).toContainText(/Toca una vía en el mapa o elige una línea de la lista/)
    // las zonas van de norte a sur, y solo las que tienen alguna línea; con más de doce líneas empiezan
    // plegadas: la lista es un índice de zonas, y cada una dice cuántas líneas tiene y sus ciudades con estación
    await expect(red.locator('.zona-nombre')).toHaveText(zonas.map((z) => z.zona.name))
    await expect(red.locator('.zona-cabecera')).toHaveText(zonas.map((z) => cabeceraDeZona(z)))
    for (const z of zonas) {
      const detalle = page.getByTestId(`zona-${z.zona.id}`).locator('.zona-detalle')
      if (z.ciudades.length > 0) await expect(detalle).toContainText(z.ciudades.join(', '))
    }
    // Los tres cortes comprobados en Andalucía deben figurar incluso con la zona plegada.
    expect(cortesAndalucia).toEqual(expect.arrayContaining([
      'convencional-madrid-alcazar-cordoba', 'espeluy-jaen', 'bobadilla-ronda-algeciras',
    ]))
    await expect(page.getByTestId('zona-andalucia').locator('.zona-detalle')).toHaveText(new RegExp(`^Sevilla, Córdoba, .*${avisoAndalucia}$`))
    for (const cabecera of await red.locator('.zona-cabecera').all()) await expect(cabecera).toHaveAttribute('aria-expanded', 'false')
    await expect(red.locator('.fila-linea')).toHaveCount(0)
    // desplegadas, cada zona enseña sus líneas: primero la alta velocidad y, en cada tipo, de la más larga
    // a la más corta, cada una con sus kilómetros
    await abrirZonas(page)
    for (const z of zonas) {
      const filas = page.getByTestId(`zona-${z.zona.id}`).locator('.fila-linea')
      await expect(filas).toHaveCount(z.lineas.length)
      expect(await filas.evaluateAll((els) => els.map((e) => e.getAttribute('data-testid'))), z.zona.name).toEqual(z.lineas.map((l) => renglonDe(l, z.zona.id)))
      await expect(filas.locator('.fila-linea-km')).toHaveText(z.lineas.map((l) => `${Math.round(l.length_km)} km`))
    }
    // el renglón de una línea: su tipo, su nombre corto, sus kilómetros y, si lo tiene, el tramo sin circulación
    await expect(page.getByTestId('linea-lav-madrid-sevilla')).toHaveText(/^Alta velocidad: Madrid – Sevilla470 km$/)
    await expect(page.getByTestId('linea-convencional-madrid-alcazar-cordoba')).toHaveText(/^Línea convencional: Madrid – Córdoba por Alcázar de San Juan441 kmun tramo sin circulación$/)
    await expect(page.getByTestId('linea-manzanares-ciudad-real')).toHaveText(/^Línea convencional: Manzanares – Ciudad Real64 km$/)
    // el tipo de vía ya no agrupa: lo dice la muestra de cada fila, con su clave sobre las zonas
    await expect(page.getByTestId('clave-lineas').getByRole('button')).toHaveText(['Alta velocidad', 'Línea convencional'])
    // una zona abierta ya no dice sus ciudades; al plegarla vuelve a decirlas, con la señal de sus líneas
    const andalucia = red.getByRole('region', { name: 'Andalucía' })
    await expect(andalucia.locator('.zona-detalle')).toHaveCount(0)
    await andalucia.locator('.zona-cabecera').click()
    await expect(andalucia.locator('.fila-linea')).toHaveCount(0)
    await expect(andalucia.locator('.zona-detalle')).toHaveText(new RegExp(`^${zona('andalucia').ciudades.join(', ')}${avisoAndalucia}$`))
    await andalucia.locator('.zona-cabecera').click()
    await expect(andalucia.locator('.fila-linea')).toHaveCount(zona('andalucia').lineas.length)
    // no arranca en ninguna línea: ni esquema ni pestañas, y con ocho líneas aparece ya el filtro de la lista
    await expect(page.getByTestId('esquema')).toHaveCount(0)
    await expect(page.getByRole('tab')).toHaveCount(0)
    await expect(page.getByTestId('filtro-lineas')).toBeVisible()
    await expect(page).toHaveURL(/\/$/)
  })

  test('se cambia de línea desde la lista: «Toda la red» vuelve a ella', async ({ page }) => {
    await page.goto('/')
    await abrirHoja(page)
    await abrirLinea(page, 'lav-madrid-sevilla')
    await expect(page).toHaveURL(/\/linea\/lav-madrid-sevilla$/)
    await expect(page.getByRole('heading', { name: 'Línea de alta velocidad Madrid – Sevilla' })).toBeVisible()
    await page.getByRole('button', { name: '← Toda la red' }).click()
    await expect(page).toHaveURL(/\/$/)
    await abrirLinea(page, 'manzanares-ciudad-real')
    await expect(page).toHaveURL(/\/linea\/manzanares-ciudad-real$/)
    await expect(page.getByRole('heading', { name: 'Línea convencional Manzanares – Ciudad Real' })).toBeVisible()
    await expect(page.getByTestId('esquema-nodo-almagro')).toBeAttached()
  })

  test('cada línea tiene su URL, y una línea que no existe lleva a la vista de la red', async ({ page }) => {
    await page.goto('/linea/convencional-madrid-alcazar-cordoba')
    await expect(page.getByRole('heading', { name: /Línea convencional Madrid – Alcázar de San Juan – Córdoba/ })).toBeVisible()
    await expect(page.getByTestId('vista-red')).toHaveCount(0)
    await page.goto('/linea/no-existe')
    await page.reload()
    await expect(page.getByTestId('vista-red')).toBeVisible()
  })

  test('«Mapa» y la marca de la cabecera llevan a la vista de la red desde cualquier ficha', async ({ page }) => {
    await page.goto('/tramo/lav-madrid-sevilla:ciudad-real:puertollano')
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await irA(page, 'mapa')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await expect(page).toHaveURL(/\/$/)
    await page.goto('/nodo/ciudad-real')
    await expect(page.getByTestId('detalle-nodo')).toBeVisible()
    await page.getByTestId('marca').click()
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await expect(page).toHaveURL(/\/$/)
  })

  test('desde Ciudad Real se puede abrir cada una de sus tres líneas', async ({ page }) => {
    const opciones = [
      ['lav-madrid-sevilla', 'Madrid – Sevilla', 'Línea de alta velocidad'],
      ['manzanares-ciudad-real', 'Manzanares – Ciudad Real', 'Línea convencional'],
      ['ciudad-real-puertollano-merida', 'Ciudad Real – Mérida por Puertollano', 'Línea convencional'],
    ] as const
    for (const [id, nombre, tipo] of opciones) {
      await page.goto('/nodo/ciudad-real')
      const lineas = page.getByTestId('nodo-lineas')
      await expect(lineas).toContainText('3 líneas')
      await expect(lineas.getByRole('button')).toHaveText(opciones.map(([, titulo]) => titulo))
      await page.getByTestId('nodo-linea-' + id).click()
      await expect(page).toHaveURL('/linea/' + id)
      await expect(page.getByRole('heading', { name: tipo + ' ' + nombre, exact: true })).toBeVisible()
    }
  })

  test('con muchas líneas las zonas empiezan plegadas, la lista se filtra y la cabecera no crece', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    const cabecera = page.locator('.cabecera')
    const altoConTres = (await cabecera.boundingBox())!.height

    await conMuchasLineas(page, 60)
    await page.reload()
    await abrirHoja(page)
    await expect(page.getByTestId('ficha-red')).toContainText(new RegExp(`^${lineasDeLista.length + 60} líneas · `))
    // la cabecera no enumera las líneas ni las cuenta: mide lo mismo con dieciocho que con setenta y ocho
    expect((await cabecera.boundingBox())!.height).toBe(altoConTres)
    const lista = page.getByTestId('lista-lineas')
    // con más de doce líneas la lista es un índice de zonas: un renglón por zona, ninguna línea a la vista
    await expect(lista.locator('.zona-cabecera')).toHaveText(zonas.map((z) => cabeceraDeZona(z, z.zona.id === 'andalucia' ? 60 : 0)))
    await expect(lista.locator('.fila-linea')).toHaveCount(0)
    // plegar no esconde un corte
    await expect(page.getByTestId('zona-andalucia').locator('.zona-detalle')).toContainText(avisoAndalucia)
    await page.getByTestId('zona-andalucia').locator('.zona-cabecera').click()
    await expect(lista.locator('.fila-linea')).toHaveCount(zona('andalucia').lineas.length + 60)
    const filtro = page.getByTestId('filtro-lineas')
    await filtro.fill('alcazar')
    // dos líneas llevan Alcázar en el nombre; filtrando, sus zonas están abiertas
    await expect(lista.locator('.fila-linea')).toHaveText([/Alcázar de San Juan – La Encina por Albacete/, /Madrid – Córdoba por Alcázar de San Juan/])
    // el filtro busca también en las estaciones por las que pasa cada línea, sin acentos
    await filtro.fill('lleida')
    await expect(lista.locator('.fila-linea')).toHaveText([
      /Zaragoza-Miraflores – Lleida por Tardienta187 km$/,
      /Madrid – Barcelona por Zaragoza627 kmpasa por Lleida-Pirineus$/,
      /Lleida – Sant Vicenç de Calders por Valls105 kmun tramo sin circulación$/,
      /Lleida a La Pobla de Segur89 km$/,
    ])
    await filtro.fill('almagro')
    await expect(lista.locator('.fila-linea')).toHaveText([/Manzanares – Ciudad Real64 kmpasa por Almagro$/])
    await filtro.fill('zzz')
    await expect(lista.locator('.fila-linea')).toHaveCount(0)
    await expect(lista).toContainText('Ninguna línea coincide.')
    await filtro.fill('destino 59')
    await lista.locator('.fila-linea').first().click()
    await expect(page).toHaveURL(/\/linea\/prueba-59$/)
  })

  test('el teclado resalta la zona y un toque abre la lista sin atenuar la red', async ({ page, isMobile }) => {
    await page.goto('/')
    await abrirHoja(page)
    const mapa = page.getByTestId('mapa')
    const botones = page.getByTestId('lista-lineas').locator('.zona-cabecera')
    if (isMobile) {
      await botones.first().tap()
      await expect(botones.first()).toHaveAttribute('aria-expanded', 'true')
      await expect(mapa).not.toHaveAttribute('data-lineas-resaltadas')
      await botones.first().tap()
      await expect(botones.first()).toHaveAttribute('aria-expanded', 'false')
    }
    await botones.nth(1).press('Shift+Tab')
    await expect(botones.first()).toBeFocused()
    await expect(mapa).toHaveAttribute('data-lineas-resaltadas', /.+/)
    await expect.poll(() => resaltadas(page)).toEqual((await mapa.getAttribute('data-lineas-resaltadas'))!.split('|').sort())
    await botones.first().press('Shift+Tab')
    await expect(mapa).not.toHaveAttribute('data-lineas-resaltadas')
    await expect.poll(() => resaltadas(page)).toEqual([])
  })

  test('al pasar por una línea o por una zona de la lista, el mapa las resalta', async ({ page, isMobile }) => {
    test.skip(isMobile, 'en el móvil no hay cursor que pase por encima')
    await page.goto('/')
    const mapa = page.getByTestId('mapa')
    await expect(page.locator('.maplibregl-canvas')).toBeVisible()
    await expect(mapa).not.toHaveAttribute('data-lineas-resaltadas')
    // Al pasar por la línea de Barcelona se iluminan sus dos baipases y los enlaces de Perales y Plasencia de Jalón.
    await abrirZonas(page)
    await page.getByTestId('linea-lav-madrid-barcelona').hover()
    await expect(mapa).toHaveAttribute('data-lineas-resaltadas', 'lav-madrid-barcelona|baipas-zaragoza|baipas-lleida|enlace-perales-del-rio|enlace-cambiador-plasencia-de-jalon')
    await expect.poll(() => resaltadas(page)).toEqual(['baipas-lleida', 'baipas-zaragoza', 'enlace-cambiador-plasencia-de-jalon', 'enlace-perales-del-rio', 'lav-madrid-barcelona'])
    await page.getByTestId('zona-madrid-castilla-la-mancha').locator('.zona-cabecera').hover()
    // las de la zona, con las que llegan a ella desde otra y los baipases y enlaces de todas, en cualquier orden
    const deLaZona = zona('madrid-castilla-la-mancha').lineas.flatMap((l) => [l.id, ...indice.lines.filter((b) => (b.bypass_of ?? b.link_of) === l.id).map((b) => b.id)])
    expect(deLaZona).toEqual(expect.arrayContaining(['alcazar-albacete', 'lav-la-sagra-toledo', 'manzanares-ciudad-real', 'lav-madrid-sevilla']))
    await expect.poll(async () => (await mapa.getAttribute('data-lineas-resaltadas'))?.split('|').sort()).toEqual(deLaZona.sort())
    await expect.poll(() => resaltadas(page)).toEqual(deLaZona.sort())
    await page.getByTestId('ficha-red').hover()
    await expect(mapa).not.toHaveAttribute('data-lineas-resaltadas')
    await expect.poll(() => resaltadas(page)).toEqual([])
    // al elegir una línea no queda nada resaltado, ni al volver a la red
    await abrirLinea(page, 'espeluy-jaen')
    await expect(page).toHaveURL(/\/linea\/espeluy-jaen$/)
    await expect(mapa).not.toHaveAttribute('data-lineas-resaltadas')
    await page.getByTestId('ficha-linea').hover()
    await page.getByRole('button', { name: '← Toda la red' }).click()
    await expect(page.getByTestId('vista-red')).toBeVisible()
    await expect(mapa).not.toHaveAttribute('data-lineas-resaltadas')
  })
})
