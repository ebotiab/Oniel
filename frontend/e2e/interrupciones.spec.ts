import { expect, test, type Page } from '@playwright/test'
import type { FeatureCollection } from 'geojson'
import type { GeoJSONSource, Map as MapLibreMap } from 'maplibre-gl'
import { abrirLinea } from './navegar.ts'


// «Hoy» es el 10 de noviembre de 2026, el día en que se comprobaron las dos interrupciones
// iniciales (obras entre Almuradiel y Alcolea de Córdoba; alta velocidad entre La Sagra y Córdoba):
// ambas estaban vigentes. Con el reloj fijo, las pruebas no dependen del día en que se ejecutan ni
// de que más adelante se registre el final de alguna de ellas.
const HOY = new Date('2026-11-10T12:00:00')
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

const LINEA = 'convencional-madrid-alcazar-cordoba'
const TRAMO_CORTADO = `${LINEA}:venta-de-cardenas:vilches` // tramo 16 de la línea
const TRAMO_ABIERTO = `${LINEA}:valdepenas:santa-cruz-de-mudela` // tramo 13

type ConMapa = { __onielMap?: MapLibreMap }

async function abrirLineaConvencional(page: Page) {
  await page.goto('/')
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click() // en móvil, la hoja empieza plegada
  await abrirLinea(page, LINEA)
  await expect(page.getByTestId('esquema-tramo-16')).toBeAttached()
}

async function lineasConCorte(page: Page) {
  await page.waitForFunction(() => (globalThis as unknown as ConMapa).__onielMap?.getSource('oniel-segments') !== undefined)
  return page.evaluate(async () => {
    const map = (globalThis as unknown as ConMapa).__onielMap!
    const data = (await (map.getSource('oniel-segments') as GeoJSONSource).getData()) as FeatureCollection
    const cortes = data.features.filter((f) => f.properties?.interrumpido)
    return [...new Set(cortes.map((f) => String(f.properties?.oniel_id).split(':')[0]))]
  })
}

test.describe('Interrupciones del servicio', () => {
  test.beforeEach(async ({ page }) => {
    await page.clock.setFixedTime(HOY)
  })

  test('un tramo interrumpido dice el motivo, las fechas y la fuente', async ({ page }) => {
    await page.goto(`/tramo/${TRAMO_CORTADO}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    const bloque = page.getByTestId('interrupcion')
    await expect(bloque).toHaveCount(1)
    await expect(bloque).toContainText('sin circulación')
    await expect(bloque).toContainText('Almuradiel-Viso del Marqués – Alcolea de Córdoba')
    await expect(bloque).toContainText(/autopista ferroviaria/)
    await expect(page.getByTestId('interrupcion-fechas')).toHaveText(/^Desde el 6 de septiembre de 2026\. Reanudación prevista: otoño de 2027\.$/)
    // la fuente principal es el aviso de Adif, con enlace; debajo, la fecha de la comprobación
    const fuentes = page.getByTestId('interrupcion-fuentes')
    await expect(fuentes.getByRole('link').first()).toHaveAttribute('href', /^https:\/\/www\.adif\.es\//)
    await expect(fuentes).toContainText(/Comprobado el \d+ de [a-z]+ de \d{4}\./)
    // El aviso se conserva y no queda ningún servicio por carretera en la lista.
    await expect(page.getByTestId('nota-horario')).toHaveText(/^Horario publicado; sin circulación real desde el 6 de septiembre de 2026 \(Adif\)\.$/)
    await expect(page.getByTestId('tramo-sin-trenes')).toContainText('Ningún tren de los horarios cargados recorre este tramo ese día')
    await expect(page.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
  })

  test('un tramo sin interrupción no lleva bloque ni nota', async ({ page }) => {
    await page.goto(`/tramo/${TRAMO_ABIERTO}`)
    await expect(page.getByTestId('lista-servicios').locator('li').first()).toBeVisible()
    await expect(page.getByTestId('interrupcion')).toHaveCount(0)
    await expect(page.getByTestId('nota-horario')).toHaveCount(0)
  })

  test('una interrupción ya terminada queda en el detalle del tramo, sin señal roja', async ({ page }) => {
    await page.goto('/tramo/lav-madrid-sevilla:adamuz:cordoba')
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    // la vigente sigue fuera del detalle, y es la única con la señal de «sin circulación»
    await expect(page.getByTestId('interrupcion')).toHaveCount(1)
    const anteriores = page.getByTestId('interrupciones-anteriores')
    await expect(anteriores).toBeHidden()
    await page.getByTestId('mas-detalle').locator('summary').click()
    const anterior = anteriores.getByTestId('interrupcion-anterior')
    await expect(anterior).toHaveCount(1)
    await expect(anterior).toContainText('interrupción terminada')
    await expect(anterior).toContainText('Villanueva de Córdoba-Los Pedroches – Córdoba')
    await expect(anterior.locator('.senal.roja')).toHaveCount(0)
    await expect(page.getByTestId('interrupcion-anterior-fechas')).toHaveText(
      /^Desde el 19 de enero de 2026\. La circulación se reanudó el 17 de febrero de 2026\.$/,
    )
    await expect(page.getByTestId('interrupcion-anterior-fuentes').getByRole('link').first()).toHaveAttribute('href', /^https:\/\/www\.adif\.es\//)

    // un tramo al que no afectó no lleva el apartado
    await page.goto(`/tramo/${TRAMO_ABIERTO}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('interrupciones-anteriores')).toHaveCount(0)
  })

  test('el esquema de la línea marca los tramos sin circulación y lleva al primero', async ({ page }) => {
    await abrirLineaConvencional(page)
    await expect(page.getByTestId('esquema-tramo-16')).toHaveAttribute('data-interrumpido', 'true')
    await expect(page.getByTestId('esquema-tramo-16')).toHaveAttribute('aria-label', /sin circulación hoy/)
    await expect(page.getByTestId('esquema-tramo-13')).not.toHaveAttribute('data-interrumpido')
    // una línea de texto sobre el esquema dice qué está cortado, desde cuándo y según quién
    const cortes = page.getByTestId('cortes-linea')
    await expect(cortes.locator('li')).toHaveCount(1)
    await expect(cortes).toContainText('Sin circulación entre Almuradiel-Viso del Marqués y Alcolea de Córdoba desde el 6 de septiembre de 2026 (Adif)')
    await cortes.getByRole('button').click()
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page).toHaveURL(new RegExp(`/tramo/${LINEA}:almuradiel-viso-del-marques:venta-de-cardenas$`))
    await expect(page.getByTestId('interrupcion')).toBeVisible()
  })

  test('el mapa dibuja en rojo los tramos interrumpidos y la leyenda lo explica', async ({ page }) => {
    await page.goto('/')
    await expect(page.locator('.maplibregl-canvas')).toBeVisible()
    await page.waitForFunction(() => (globalThis as unknown as ConMapa).__onielMap?.getSource('oniel-segments') !== undefined)
    const tramos = await page.evaluate(async () => {
      const map = (globalThis as unknown as ConMapa).__onielMap!
      const data = (await (map.getSource('oniel-segments') as GeoJSONSource).getData()) as FeatureCollection
      const ids = (cortado: boolean) => data.features.filter((f) => Boolean(f.properties?.interrumpido) === cortado).map((f) => String(f.properties?.oniel_id))
      // el color del trazo depende de esa propiedad: rojo si el tramo está interrumpido
      return { cortados: ids(true), abiertos: ids(false), color: JSON.stringify(map.getPaintProperty('oniel-segments', 'line-color')) }
    })
    expect(tramos.cortados).toContain(TRAMO_CORTADO)
    expect(tramos.cortados).toContain('lav-madrid-sevilla:bif-la-sagra:urda')
    expect(tramos.cortados).toContain('lav-madrid-sevilla:adamuz:cordoba')
    expect(tramos.abiertos).toContain(TRAMO_ABIERTO)
    expect(tramos.abiertos).toContain('lav-madrid-sevilla:madrid-puerta-de-atocha:bif-los-gavilanes')
    expect(tramos.abiertos).toContain('lav-madrid-sevilla:cordoba:bif-malaga')
    expect(tramos.color).toContain('"interrumpido"')
    expect(tramos.color).toContain('#B4232A')
    // la leyenda solo existe en escritorio
    if (await page.locator('.leyenda').isVisible()) {
      await expect(page.getByTestId('leyenda-interrupcion')).toBeVisible()
      await expect(page.locator('.leyenda')).toContainText('Sin circulación hoy')
    }
  })

  test('antes del primer corte de la red no se marca nada', async ({ page }) => {
    await page.clock.setFixedTime(new Date('2022-08-31T12:00:00+02:00'))
    await abrirLineaConvencional(page)
    await expect(page.getByTestId('esquema-tramo-16')).not.toHaveAttribute('data-interrumpido')
    await expect(page.getByTestId('cortes-linea')).toHaveCount(0)
    await expect(page.getByTestId('leyenda-interrupcion')).toHaveCount(0)
    await page.goto(`/tramo/${TRAMO_CORTADO}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('interrupcion')).toHaveCount(0)
  })

  test('en marzo de 2024 sigue el corte por Cieza y no está cortada la convencional de Andalucía', async ({ page, isMobile }) => {
    await page.clock.setFixedTime(new Date('2024-03-04T12:00:00+01:00'))
    await abrirLineaConvencional(page)
    await expect(page.getByTestId('esquema-tramo-16')).not.toHaveAttribute('data-interrumpido')
    await expect(page.getByTestId('cortes-linea')).toHaveCount(0)
    await expect(page.getByTestId('leyenda-interrupcion')).toHaveCount(isMobile ? 0 : 1)
    expect(await lineasConCorte(page)).toEqual(['chinchilla-murcia'])
    await page.goto(`/tramo/${TRAMO_CORTADO}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('interrupcion')).toHaveCount(0)
    await page.goto('/linea/chinchilla-murcia')
    await expect(page.getByTestId('cortes-linea')).toContainText('entre Bifurcación de Chinchilla de Montearagón y Murcia del Carmen desde el 1 de septiembre de 2022')
  })

  test('en julio se muestran los cortes de Teruel, el Henares, el Jalón, Soria y el Miño, además del corte hacia Algeciras. Manzanares sigue abierta', async ({ page, isMobile }) => {
    await page.clock.setFixedTime(new Date('2026-07-27T12:00:00+02:00'))
    await abrirLineaConvencional(page)
    await expect(page.getByTestId('esquema-tramo-16')).not.toHaveAttribute('data-interrumpido')
    await expect(page.getByTestId('cortes-linea')).toHaveCount(0)
    // La leyenda general solo aparece en escritorio. El mapa y la cobertura son comunes.
    await expect(page.getByTestId('leyenda-interrupcion')).toHaveCount(isMobile ? 0 : 1)
    const lineas = await lineasConCorte(page)
    expect(lineas.sort()).toEqual(['antequera-av-las-maravillas', 'bobadilla-ronda-algeciras', 'chinchilla-murcia', 'enlace-cambiador-antequera', 'enlace-guillarei', 'guadalajara-casetas', 'guillarei-tui', 'madrid-guadalajara', 'moreda-guadix-almeria', 'ourense-vigo-guixar', 'torralba-soria', 'xativa-alcoi', 'zaragoza-teruel-sagunt'])
    await page.goto(`/tramo/${TRAMO_CORTADO}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('interrupcion')).toHaveCount(0)
    await page.goto('/cobertura')
    const cortes = page.getByTestId('cobertura-interrupciones').getByTestId('interrupcion')
    await expect(cortes).toHaveCount(14)
    for (const tramo of ['Huércal-Viator – Almería', 'Bobadilla – Algeciras', 'Bifurcación de Chinchilla de Montearagón – Murcia del Carmen', 'Aguja de Las Maravillas – Antequera AV', 'Antequera-Santa Ana – Aguja sur de Antequera-Santa Ana', 'Aguja de la CIM de Zaragoza – Sagunt', 'Guadalajara – Aguja de Plasencia de Jalón', 'Grisén – Casetas', 'Madrid-Chamartín – Guadalajara', 'Aguja de Torralba – Soria', 'Xàtiva – Alcoi', 'Guillarei – Aguja de entrada a Redondela', 'Aguja de Guillarei hacia Tui – Frontera de Tui', 'Aguja norte de Guillarei – Aguja de Guillarei hacia Tui']) {
      await expect(cortes.filter({ hasText: tramo })).toHaveCount(1)
    }
  })

  test('simular un cierre en un tramo ya interrumpido lo indica', async ({ page }) => {
    await page.goto(`/tramo/${TRAMO_CORTADO}/cierre`)
    await expect(page.getByTestId('panel-simulacion')).toBeVisible()
    await expect(page.getByTestId('sim-interrumpido')).toHaveText(/^Este tramo ya está sin circulación desde el 6 de septiembre de 2026 \(Adif\)\. La simulación se calcula sobre el horario publicado\.$/)
    // en un tramo abierto, el formulario no lleva ninguna nota
    await page.goto(`/tramo/${TRAMO_ABIERTO}/cierre`)
    await expect(page.getByTestId('panel-simulacion')).toBeVisible()
    await expect(page.getByTestId('sim-interrumpido')).toHaveCount(0)
  })

  test('el resultado de la simulación señala el tramo y la alternativa interrumpidos ese día', { tag: '@api' }, async ({ page }) => {
    test.skip(estatico, 'la simulación necesita la API')
    // Enlace histórico: conserva las dos interrupciones del caso, aunque cambie la vigencia común actual.
    await page.goto('/tramo/lav-madrid-sevilla:villanueva-de-cordoba:adamuz/cierre/2026-11-20/08:00-09:00')
    await expect(page.getByTestId('sim-resultado')).toBeVisible()
    await expect(page.getByTestId('sim-resultado-interrumpido')).toHaveText(/^Ese día el tramo ya está interrumpido\. Horario publicado; sin circulación real desde el 28 de octubre de 2026 hasta la reanudación del 17 de diciembre de 2026 \(Adif\)\.$/)
    // la alternativa por Despeñaperros cruza el corte por obras, y el rodeo de Ciudad Real a Córdoba por Manzanares también
    await expect(page.getByTestId('sim-alternativa-interrumpida')).toHaveCount(2)
    await expect(page.getByTestId('sim-alternativa-interrumpida').last()).toContainText('no hay circulación entre Almuradiel-Viso del Marqués y Alcolea de Córdoba desde el 6 de septiembre de 2026 (Adif)')
    await expect(page.getByTestId('sim-interrumpido')).toHaveCount(0)
  })

  test('un nodo del corte y la página de cobertura enumeran la interrupción', async ({ page }) => {
    await page.goto('/nodo/venta-de-cardenas')
    await expect(page.getByTestId('detalle-nodo')).toBeVisible()
    await expect(page.getByTestId('interrupcion')).toHaveCount(1)
    await expect(page.getByTestId('interrupcion')).toContainText(/autopista ferroviaria/)
    // los dos tramos que confluyen en Venta de Cárdenas están sin circulación
    await expect(page.getByTestId('detalle-nodo').locator('.lista-simple .senal.roja')).toHaveCount(2)
    await page.goto('/cobertura')
    const cobertura = page.getByTestId('cobertura-interrupciones')
    await expect(cobertura.getByTestId('interrupcion')).toHaveCount(19)
    await expect(cobertura).toContainText('Bifurcación de Chinchilla de Montearagón – Murcia del Carmen')
    await expect(cobertura).toContainText('Huércal-Viator – Almería')
    await expect(cobertura).toContainText('Bobadilla – Algeciras')
    await expect(cobertura).toContainText('Aguja de Las Maravillas – Antequera AV')
    await expect(cobertura).toContainText('Antequera-Santa Ana – Aguja sur de Antequera-Santa Ana')
    await expect(cobertura).toContainText('Xàtiva – Alcoi')
    await expect(cobertura).toContainText('Aguja de Torralba – Soria')
    await expect(cobertura).toContainText('Madrid-Chamartín – Guadalajara')
    await expect(cobertura).toContainText('Guadalajara – Aguja de Plasencia de Jalón')
    await expect(cobertura).toContainText('Grisén – Casetas')
    await expect(cobertura).toContainText('Aguja de la CIM de Zaragoza – Sagunt')
    await expect(cobertura).toContainText('Les Borges Blanques – La Plana-Picamoixons')
    await expect(cobertura).toContainText('Bifurcación La Sagra – Córdoba')
    await expect(cobertura).toContainText('Almuradiel-Viso del Marqués – Alcolea de Córdoba')
    await expect(cobertura).toContainText('Bifurcación de Espelúy lado estación – Jaén')
    await expect(cobertura).toContainText('Bifurcación de Espelúy lado Linares – Bifurcación de Espelúy lado Jaén')
    await expect(cobertura).toContainText('Guillarei – Aguja de entrada a Redondela')
    await expect(cobertura).toContainText('Aguja de Guillarei hacia Tui – Frontera de Tui')
    await expect(cobertura).toContainText('Aguja norte de Guillarei – Aguja de Guillarei hacia Tui')
  })
})

test('el tráfico regional por Castelldefels se reanuda el 22 de diciembre', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-12-23T12:00:00'))
  for (const [indice, tramo] of ['sant-vicenc-de-calders:vilanova-i-la-geltru', 'vilanova-i-la-geltru:barcelona-sants'].entries()) {
    await page.goto('/tramo/tarragona-barcelona:' + tramo)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('interrupcion')).toHaveCount(0)
    const detalle = page.getByTestId('mas-detalle')
    // Al cambiar de tramo se mantiene abierto el detalle de la ficha anterior.
    if (indice === 0) await detalle.locator('summary').click()
    await expect(detalle).toHaveJSProperty('open', true)
    const anterior = page.getByTestId('interrupcion-anterior').filter({ hasText: 'Castelldefels' })
    await expect(anterior).toHaveCount(1)
    await expect(anterior).toBeVisible()
    await expect(anterior.locator('.senal.roja')).toHaveCount(0)
    await expect(anterior.getByTestId('interrupcion-anterior-fechas')).toHaveText(
      'Desde el 15 de diciembre de 2026. La circulación se reanudó el 22 de diciembre de 2026.',
    )
    await expect(anterior.getByRole('link', { name: /Regionales por Castelldefels/ })).toHaveAttribute(
      'href', 'https://gtfsrt.renfe.com/vehicle_positions_LD.json',
    )
  }
})
