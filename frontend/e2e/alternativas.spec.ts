import { expect, test, type Page } from '@playwright/test'

import { fechaReferencia, alternativas, cobertura, fraseOtroCamino, sinOtroCamino } from './instantanea.ts'
import { irA } from './navegar.ts'

// Trenes por tramo y si tienen otro camino en las líneas cargadas, en el día de la instantánea.
// El cálculo es del servidor y viaja en `alternatives.json`, así que estas pruebas valen igual
// con la API y en modo estático.

async function abrirPanel(page: Page) {
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click() // en móvil, la hoja empieza plegada
}

const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test.describe('Tramos sin otro camino', () => {
  test('con la API en marcha, la vista lee la instantánea y no espera al cálculo del servidor', { tag: '@api' }, async ({ page }) => {
    test.skip(estatico, 'sin API el visor ya lee la instantánea')
    let pedidas = 0
    await page.route('**/api/alternatives*', (route) => {
      pedidas++
      return route.continue()
    })
    // se espera a que el visor hable ya con la API: antes de eso leería la instantánea de todos modos
    await page.goto('/')
    await expect(page.locator('.cabecera')).toHaveAttribute('data-estado', 'disponible')
    await page.goto('/sin-otro-camino')
    await expect(page.getByTestId('lista-sin-alternativa').locator('> li')).toHaveCount(sinOtroCamino.lineas.length)
    await page.goto('/tramo/lav-madrid-sevilla:bif-malaga:majarabique')
    await expect(page.getByTestId('tramo-alternativa')).toContainText(fraseOtroCamino('lav-madrid-sevilla:bif-malaga:majarabique'))
    expect(pedidas).toBe(0)
  })

  test('una respuesta de otro día se descarta y la vista puede recuperarse al volver a abrirla', async ({ page }) => {
    let recuperado = false
    let consultasApi = 0
    await page.route('**/api/coverage', (route) => route.fulfill({ json: cobertura }))
    await page.route('**/data/alternatives.json', (route) =>
      route.fulfill({ json: estatico && recuperado ? alternativas : { ...alternativas, date: '2000-01-01' } }),
    )
    await page.route('**/api/alternatives*', (route) => {
      consultasApi++
      const date = new URL(route.request().url()).searchParams.get('date')
      return recuperado ? route.fulfill({ json: { ...alternativas, date } }) : route.fulfill({ status: 503 })
    })
    await page.goto('/')
    if (!estatico) await expect(page.locator('.cabecera')).toHaveAttribute('data-estado', 'disponible')
    await irA(page, 'sin-otro-camino')
    await expect(page.getByText('No se ha podido cargar esta vista.')).toBeVisible()
    await expect(page.getByTestId('tramos-sin-alternativa')).toHaveCount(0)
    expect(consultasApi).toBe(estatico ? 0 : 1)

    recuperado = true
    await irA(page, 'glosario')
    await expect(page.getByTestId('glosario-indice').first()).toBeVisible()
    await irA(page, 'sin-otro-camino')
    await expect(page.getByTestId('lista-sin-alternativa').locator('> li')).toHaveCount(sinOtroCamino.lineas.length)
    await expect(page.getByText('No se ha podido cargar esta vista.')).toHaveCount(0)
    expect(consultasApi).toBe(estatico ? 0 : 2)
  })

  test('el arranque no pide el análisis: llega al abrir un tramo', async ({ page }) => {
    const pedidos: string[] = []
    page.on('request', (r) => {
      if (/alternatives/.test(r.url())) pedidos.push(r.url())
    })
    await page.goto('/')
    await expect(page.locator('.maplibregl-canvas')).toBeVisible()
    await page.waitForTimeout(1_500) // margen para una petición que no debe llegar
    expect(pedidos).toEqual([])
    await page.goto('/tramo/lav-madrid-sevilla:adamuz:cordoba')
    await abrirPanel(page)
    await expect(page.getByTestId('tramo-alternativa')).toBeVisible()
    expect(pedidos.length).toBeGreaterThan(0)
  })

  test('un tramo con otro camino dice cuánto añade, y el desglose va en «Más detalle»', async ({ page }) => {
    await page.goto('/tramo/lav-madrid-sevilla:adamuz:cordoba')
    await abrirPanel(page)
    // lo esencial, a la vista: cuántos trenes, si tienen otro camino y dónde se ha buscado
    await expect(page.getByTestId('tramo-alternativa')).toHaveText(
      'Si este tramo se cortara, sus 102 trenes tendrían otro camino en las líneas que Oniel tiene cargadas. Para los más numerosos (35, entre Madrid-Puerta de Atocha y Sevilla-Santa Justa), 100 km y 2 h 5 min más.',
    )
    const detalle = page.getByTestId('tramo-alternativa-detalle')
    await expect(detalle).toBeHidden()
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(detalle).toBeVisible()
    const grupos = detalle.locator('li')
    // Los dos billetes de enlace a Algeciras comparten plaza con los AVE a Málaga.
    // Atraviesan Adamuz una sola vez y ya no forman un grupo propio a Santa Ana.
    // De los tres de Huelva, dos paran en Santa Justa. El 02384 sigue por San Jerónimo
    // y se compara el viaje entero.
    await expect(grupos).toHaveCount(13)
    await expect(grupos.filter({ hasText: '31 trenes entre Madrid-Puerta de Atocha y Málaga-María Zambrano' })).toHaveCount(1)
    await expect(grupos.filter({ hasText: '2 trenes entre Madrid-Puerta de Atocha y Bifurcación de Majarabique' })).toHaveCount(1)
    await expect(grupos.filter({ hasText: 'entre Madrid-Puerta de Atocha y Huelva' })).toHaveCount(1)
    await expect(grupos.first()).toHaveText(
      '35 trenes entre Madrid-Puerta de Atocha y Sevilla-Santa Justa: otro camino por la línea convencional Madrid – Alcázar de San Juan – Córdoba, la línea convencional Córdoba – Sevilla por Palma del Río y la línea convencional Sevilla – Huelva, 100 km y 2 h 5 min más (569,9 km en vez de 470,4).',
    )
    // para los de Granada el otro camino, por Moreda, es más corto
    await expect(grupos.nth(2)).toContainText('7 trenes entre Madrid-Puerta de Atocha y Cádiz')
    await expect(grupos.nth(3)).toContainText('7 trenes entre Madrid-Puerta de Atocha y Granada')
    await expect(grupos.nth(3)).toContainText('82 km')
    // Los dos grupos de Intercity desviados por Manzanares ya no circulan en esta fecha.
    await expect(detalle).not.toContainText('7 km y 38 min más')
    // el detalle dice qué significa y qué no mira el cálculo
    await expect(detalle).toContainText('no hay otro camino en las líneas que Oniel tiene cargadas, no que no exista en la red real')
    await expect(detalle).toContainText('no mira si el tren cabe por él')
    await expect(page.getByTestId('detalle-tramo')).not.toContainText(/criticidad/i)
  })

  test('hacia Sevilla, la ficha separa los trenes con otro camino por Palma del Río y los que no lo tienen', async ({ page }) => {
    await page.goto('/tramo/lav-madrid-sevilla:bif-malaga:majarabique')
    await abrirPanel(page)
    const resumen = page.getByTestId('tramo-alternativa')
    await expect(resumen).toContainText('20 de sus 78 trenes no tendrían otro camino')
    await expect(resumen).toContainText('35, entre Madrid-Puerta de Atocha y Sevilla-Santa Justa), 100 km y 2 h 5 min más')
    // Iryo también pasa por aquí y sus trenes salen de una compilación no oficial: la ficha lo dice junto al recuento
    await expect(page.getByTestId('tramo-operadores-no-oficiales')).toContainText('Iryo')
    await page.getByTestId('mas-detalle').locator('summary').click()
    const grupos = page.getByTestId('tramo-alternativa-detalle').locator('li')
    // Los tres pasan por la bifurcación. Solo se asigna el acceso a Santa Justa
    // a los dos Intercity que paran allí. El otro sigue por San Jerónimo.
    await expect(grupos).toHaveCount(9)
    await expect(grupos.filter({ hasText: '2 trenes entre Madrid-Puerta de Atocha y Bifurcación de Majarabique' })).toHaveCount(1)
    await expect(grupos.filter({ hasText: 'entre Madrid-Puerta de Atocha y Huelva' })).toHaveCount(1)
    await expect(grupos.filter({ hasText: 'sin otro camino en las líneas cargadas.' })).toHaveCount(1)
    await expect(grupos.filter({ hasText: 'otro camino por' })).toHaveCount(8)
    await expect(grupos.first()).toContainText('Córdoba – Sevilla por Palma del Río')
  })

  test('los regionales de Manzanares a Ciudad Real conservan sus alternativas tras terminar los desvíos', async ({ page }) => {
    await page.goto('/tramo/manzanares-ciudad-real:almagro:ciudad-real')
    await abrirPanel(page)
    const resumen = page.getByTestId('tramo-alternativa')
    await expect(resumen).toContainText(fraseOtroCamino('manzanares-ciudad-real:almagro:ciudad-real'))
    // Por la 024 el rodeo de alta velocidad es más largo y el cálculo sin paradas tarda menos.
    await expect(resumen).toContainText('entre Ciudad Real y Alicante/Alacant-Terminal), 167 km más y 40 min menos')
    // Los Intercity desviados hacia Andalucía terminan el 22/11 en el GTFS vigente.
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(page.getByTestId('tramo-alternativa-detalle')).not.toContainText('Madrid-Puerta de Atocha y Málaga-María Zambrano')
  })

  test('«Tramos sin otro camino» tiene su vista: un renglón por línea y los demás tramos, plegados', async ({ page }) => {
    await page.goto('/sin-otro-camino')
    const vista = page.getByTestId('vista-sin-otro-camino')
    await expect(vista.getByRole('heading', { name: 'Tramos sin otro camino' })).toBeVisible()
    // el alcance, siempre delante: las líneas cargadas, no la red real
    await expect(page.getByTestId('alternativa-alcance')).toHaveText(
      'Si uno de estos tramos se cortara, ninguno de sus trenes tendría por dónde ir en las líneas que Oniel tiene cargadas. No quiere decir que no exista otro camino en la red real.',
    )
    // los totales salen del análisis de la instantánea (e2e/instantanea.ts): cambian con cada línea que se carga
    const { sin, con, lineas: esperadas } = sinOtroCamino
    await expect(page.getByTestId('sin-camino-resumen')).toHaveText(`Son ${sin} de los ${sin + con} tramos con trenes analizados, en ${esperadas.length} líneas. En el mapa, lo demás va atenuado.`)
    // Se identifica la procedencia no oficial de los datos de Iryo.
    await expect(page.getByTestId('sin-camino-faltan')).toHaveCount(0)
    await expect(page.getByTestId('sin-camino-no-oficiales')).toHaveText('Los trenes de Iryo salen de una compilación no oficial de sus horarios, que no publica el operador.')
    // una línea por renglón, de la que deja a más trenes sin otro camino a la que menos; los tramos de un
    // baipás o de un enlace van en el renglón de su línea, que no cuenta como una línea más
    const lineas = page.getByTestId('lista-sin-alternativa').locator('> li')
    await expect(lineas).toHaveCount(esperadas.length)
    // (a igualdad de trenes y de tramos el orden no está fijado: se comparan por tandas)
    const orden = await lineas.evaluateAll((els) => els.map((e) => (e.getAttribute('data-testid') ?? '').replace('sin-camino-linea-', '')))
    const alfabetico = (a: string, b: string) => a.localeCompare(b)
    expect([...orden].sort(alfabetico)).toEqual(esperadas.map((l) => l.id).sort(alfabetico))
    const clave = (id: string) => esperadas.find((l) => l.id === id)!
    expect(orden.map((id) => [clave(id).max, clave(id).tramos])).toEqual(esperadas.map((l) => [l.max, l.tramos]))
    // cada renglón dice cuántos de sus tramos son (o que es toda la línea) y cuántos trenes llevan
    for (const l of esperadas) {
      const fila = page.getByTestId(`sin-camino-linea-${l.id}`)
      await expect(fila.locator('.cuantos')).toHaveText(l.min === l.max ? (l.max === 1 ? '1 tren' : `${l.max} trenes`) : `de ${l.min} a ${l.max} trenes`)
      await expect(fila).toContainText(l.tramos === l.total ? `Toda la línea, ${l.tramos} tramos` : l.tramos === 1 ? `1 de sus ${l.total} tramos` : `${l.tramos} de sus ${l.total} tramos`)
    }
    // Seis de los diez trenes pueden esquivar Granja–Aljucén por La Isla.
    await expect(page.getByTestId('sin-camino-linea-ramal-merida')).toHaveCount(0)
    await expect(page.getByTestId('sin-camino-linea-merida-zafra-los-rosales')).toContainText('8 de sus 17 tramos')
    // Por Valencia de Alcántara no hay trenes el lunes 21. Los de Cartagena sí circulan.
    await expect(page.getByTestId('sin-camino-linea-caceres-valencia-de-alcantara')).toHaveCount(0)
    await expect(page.getByTestId('sin-camino-linea-murcia-cartagena')).toContainText('Toda la línea, 4 tramos')
    await expect(page.getByTestId('sin-camino-linea-lav-madrid-sevilla')).toHaveCount(0)
    // una línea con otro camino en todos sus tramos no figura (por ejemplo, la de Alcázar de San Juan a Albacete): la lista tiene solo los renglones de arriba
    await expect(vista).toContainText(`Trenes del ${fechaReferencia}`)
    await expect(vista).not.toContainText(/criticidad/i)
    // el mapa atenúa el resto de la red; mientras no se mira nada, no hay nada en azul
    await expect(page.getByTestId('mapa')).not.toHaveAttribute('data-recorrido-elegido')

    // los demás, plegados: los tramos con lo que añade su otro camino, los dos baipases entre ellos
    const resto = page.getByTestId('tramos-con-alternativa')
    await expect(resto.locator('summary')).toHaveText(`Los otros ${con} tramos tienen otro camino`)
    await expect(page.getByTestId('lista-con-alternativa')).toBeHidden()
    // El listado puede tener cientos de filas. No se construye hasta que se pide.
    await expect(page.getByTestId('lista-con-alternativa')).toHaveCount(0)
    await resto.locator('summary').click()
    const otros = page.getByTestId('lista-con-alternativa').locator('li')
    await expect(otros).toHaveCount(con)
    // Entre Los Gavilanes y Torrejón pasan también los de Levante que entran en Atocha por la 010.
    // El grupo más numeroso de los dos tramos llega a Sevilla y podría pasar por Palma del Río.
    const aljucen = otros.filter({ has: page.getByTestId('tramo-ramal-merida:bif-granja-las-encinas:aljucen') })
    await expect(aljucen).toContainText('Bifurcación Granja-Las Encinas – Aljucén')
    await expect(aljucen.locator('.cuantos')).toHaveText('10 trenes · 4 sin él')
    const merida = otros.filter({ has: page.getByTestId('tramo-ramal-merida:aljucen:merida') })
    await expect(merida.locator('.cuantos')).toHaveText('18 trenes · 16 sin él')
    const gavilanes = otros.first()
    await expect(gavilanes).toContainText('Bifurcación Los Gavilanes – Bifurcación Torrejón de Velasco')
    await expect(gavilanes).toContainText('160 trenes')
    await expect(gavilanes).toContainText('30 sin él')
    await expect(gavilanes).toContainText('+100 km · +2 h 5 min')
    // Los Avant de Toledo siguen hasta La Sagra. Desde Yeles el recuento incluye los que evitan Madrid.
    const yeles = otros.filter({ hasText: 'Bifurcación Yeles – Bifurcación La Sagra' })
    await expect(yeles).toContainText('154 trenes')
    await expect(yeles).toContainText('30 sin él')
    await expect(yeles).toContainText('+100 km · +2 h 5 min')
    // Los trenes largos pueden rodear el corte por Palma del Río.
    const cordoba = otros.filter({ hasText: 'Córdoba – Bifurcación Málaga-Alta Velocidad' })
    await expect(cordoba).toContainText('124 trenes')
    await expect(cordoba).toContainText('20 sin él')
    await expect(cordoba).toContainText('+100 km')
    await expect(resto).toContainText('no mira si el tren cabe por él')
    // entre la estación de Moreda y la bifurcación no pasa ningún tren: no está en ninguna lista
    await expect(vista).not.toContainText('Moreda – Bifurcación Almería')
    // cada fila lleva a la ficha de su tramo
    await cordoba.getByRole('button').click()
    await expect(page).toHaveURL(/\/tramo\/lav-madrid-sevilla:cordoba:bif-malaga$/)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
  })

  test('los tramos sin otro camino aparecen en el orden de la línea', async ({ page }) => {
    await page.goto('/sin-otro-camino')
    const linea = page.getByTestId('sin-camino-linea-murcia-cartagena')
    await linea.locator('button[aria-expanded]').click()
    const tramos = linea.locator('ol > li')
    await expect(tramos).toHaveCount(4)
    await expect(tramos.nth(0)).toContainText('Bifurcación El Reguerón – Balsicas-Mar Menor')
    await expect(tramos.nth(1)).toContainText('Balsicas-Mar Menor – Torre-Pacheco')
    await expect(tramos.nth(2)).toContainText('Torre-Pacheco – Aguja de Cartagena')
    await expect(tramos.nth(3)).toContainText('Aguja de Cartagena – Cartagena')
  })

  test('la línea de Zafra enseña los tramos sin alternativa desde Mérida y permite simular su cierre', async ({ page }) => {
    await page.goto('/sin-otro-camino')
    const linea = page.getByTestId('sin-camino-linea-merida-zafra-los-rosales')
    const boton = linea.getByRole('button', { name: /Mérida – Los Rosales por Zafra/ }).and(linea.locator('[aria-expanded]'))
    await expect(boton).toHaveAttribute('aria-expanded', 'false')
    await boton.click()
    await expect(boton).toHaveAttribute('aria-expanded', 'true')
    // La bifurcación de Zafra permite desviarse por Huelva hacia Sevilla.
    const tramos = linea.locator('ol > li')
    await expect(tramos).toHaveCount(8)
    await expect(tramos.nth(0)).toContainText('Mérida – Fin de la catenaria de Mérida')
    await expect(tramos.nth(0)).toContainText('6 trenes')
    await expect(page.getByTestId('tramo-ramal-merida:aljucen:merida')).toHaveCount(0)
    // al elegir un tramo se pinta en azul en el mapa y se despliega en el sitio
    const tramo = page.getByTestId('tramo-merida-zafra-los-rosales:merida:fin-catenaria-merida')
    await tramo.click()
    await expect(tramo).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByTestId('mapa')).toHaveAttribute('data-recorrido-elegido', '1')
    const detalle = page.getByTestId('sin-camino-detalle')
    await expect(detalle).toContainText('Los más numerosos (2) van entre Mérida y Fin de la catenaria de Mérida.')
    await expect(page.getByTestId('sin-camino-ficha')).toHaveAttribute('href', '/tramo/merida-zafra-los-rosales:merida:fin-catenaria-merida')
    const simular = page.getByTestId('sin-camino-simular')
    await expect(simular).toHaveText('Simular su cierre')
    await expect(simular).toHaveAttribute('href', '/tramo/merida-zafra-los-rosales:merida:fin-catenaria-merida/cierre')
    // la simulación del cierre de ese tramo, a un toque
    await simular.click()
    await expect(page).toHaveURL(/\/tramo\/merida-zafra-los-rosales:merida:fin-catenaria-merida\/cierre$/)
    await expect(page.getByTestId('panel-simulacion')).toBeVisible()
  })

  test('desde el detalle de una línea se abre la ficha del tramo elegido', async ({ page }) => {
    await page.goto('/sin-otro-camino')
    const linea = page.getByTestId('sin-camino-linea-merida-zafra-los-rosales')
    const boton = linea.getByRole('button', { name: /Mérida – Los Rosales por Zafra/ }).and(linea.locator('[aria-expanded]'))
    const tramo = page.getByTestId('tramo-merida-zafra-los-rosales:merida:fin-catenaria-merida')
    // El ramal de Jaén se mantiene en el mapa, pero hoy no tiene trenes que desviar.
    await expect(linea).toBeVisible()
    await expect(page.getByTestId('sin-camino-linea-espeluy-jaen')).toHaveCount(0)
    await boton.click()
    await expect(boton).toHaveAttribute('aria-expanded', 'true')
    await tramo.click()
    await expect(tramo).toHaveAttribute('aria-pressed', 'true')
    await page.getByTestId('sin-camino-ficha').click()
    await expect(page).toHaveURL(/\/tramo\/merida-zafra-los-rosales:merida:fin-catenaria-merida$/)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
  })

  test('los tramos con alternativa se preparan al abrirlos con el teclado y se recuerda la elección', async ({ page }) => {
    await page.goto('/sin-otro-camino')
    const resumen = page.getByTestId('tramos-con-alternativa').locator('summary')
    const lista = page.getByTestId('lista-con-alternativa')
    await expect(resumen).toBeVisible()
    await expect(lista).toHaveCount(0)
    await resumen.press('Enter')
    await expect(lista.locator('li')).toHaveCount(sinOtroCamino.con)
    await page.reload()
    await expect(lista).toBeVisible()
    await expect(lista.locator('li')).toHaveCount(sinOtroCamino.con)
    await resumen.press('Space')
    await expect(lista).toHaveCount(0)
    await expect(resumen).toBeFocused()
  })

  test('«Cobertura y fuentes» ya no lleva la lista: enlaza con la vista', async ({ page }) => {
    await page.goto('/cobertura')
    await expect(page.getByTestId('pagina-cobertura')).toBeVisible()
    await expect(page.getByTestId('tramos-sin-alternativa')).toHaveCount(0)
    const enlace = page.getByTestId('cobertura-sin-otro-camino').getByRole('link', { name: 'Tramos sin otro camino' })
    await expect(enlace).toHaveAttribute('href', '/sin-otro-camino')
    await enlace.click()
    await expect(page).toHaveURL(/\/sin-otro-camino$/)
    await expect(page.getByTestId('vista-sin-otro-camino')).toBeVisible()
  })
})
