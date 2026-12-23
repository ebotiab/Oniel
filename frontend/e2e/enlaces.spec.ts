import { expect, test, type Page } from '@playwright/test'
import { alternativas, fechaReferencia, cabeceraDeZona, FICHA_RED, fraseOtroCamino, zona } from './instantanea.ts'
import { abrirLinea, abrirZona } from './navegar.ts'

const ENLACE = 'enlace-monforte-del-cid:monforte-del-cid-av:bif-vinalopo'

/** En el móvil la hoja empieza plegada: la despliega para ver la ficha. */
async function abrirPanel(page: Page) {
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
}

// El enlace de Monforte del Cid es una vía corta entre dos líneas: lleva los trenes de Alicante a la
// línea de alta velocidad de Murcia. Para el visitante es parte de la línea de Murcia, de la que
// cuelga (docs/diseno.md, «Enlaces entre líneas»).
test.describe('El enlace de Monforte del Cid', () => {
  test('en la lista cuelga de la línea de Murcia, sangrado, y no cuenta como línea', async ({ page }) => {
    await page.goto('/')
    await abrirPanel(page)
    const red = page.getByTestId('vista-red')
    await expect(page.getByTestId('ficha-red')).toContainText(FICHA_RED)
    const levante = red.getByRole('region', { name: 'Comunidad Valenciana y Murcia' })
    await expect(levante.locator('.zona-cabecera')).toHaveText(cabeceraDeZona(zona('levante')))
    await abrirZona(page, 'levante')
    await expect(levante.locator('.fila-linea')).toHaveCount(zona('levante').lineas.length)
    const enlaces = levante.getByRole('list', { name: 'Enlaces de Monforte del Cid – Murcia' }).getByRole('button')
    await expect(enlaces).toHaveText([/^Enlace de Monforte del Cid2 km$/])
    // el filtro encuentra la línea de Murcia por el nombre de su enlace
    const filtro = page.getByTestId('filtro-lineas')
    await filtro.fill('enlace de monforte')
    await expect(red.locator('.fila-linea')).toHaveText([/Monforte del Cid – Murcia68 km$/])
    await filtro.fill('')
    // y el enlace tiene su ficha de línea
    await abrirLinea(page, 'enlace-monforte-del-cid')
    await expect(page).toHaveURL(/\/linea\/enlace-monforte-del-cid$/)
    await expect(page.getByRole('heading', { name: 'Enlace de Monforte del Cid' })).toBeVisible()
    await expect(page.getByTestId('ficha-linea')).toContainText('2,1 km')
  })

  test('el buscador lo encuentra por su nombre y no lo ofrece sin escribir', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    const lupa = page.getByTestId('buscador-abrir')
    if (await lupa.isVisible()) await lupa.click()
    const campo = page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
    await campo.focus()
    await expect(page.getByRole('option').filter({ hasText: 'Enlace de Monforte' })).toHaveCount(0)
    await campo.fill('enlace de monforte')
    const primero = page.getByRole('option').first()
    await expect(primero).toContainText('Enlace de Monforte del Cid')
    await expect(primero).toContainText('Enlace de alta velocidad · 2,1 km')
    await campo.press('Enter')
    await expect(page).toHaveURL(/\/linea\/enlace-monforte-del-cid$/)
  })

  test('su tramo lleva los trenes que pasan por Alicante y dice por qué van por él', async ({ page }) => {
    await page.goto(`/tramo/${ENLACE}`)
    await abrirPanel(page)
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha.getByRole('heading', { name: /Monforte del Cid/ })).toBeVisible()
    await expect(ficha).toContainText('Tramo 1 de 1 · Enlace de Monforte del Cid')
    await expect(ficha).toContainText('2,1 km')
    await expect(page.getByTestId('tramo-tipo')).toHaveText('Alta velocidad, vía única')
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ERTMS de nivel 2 y ASFA')
    // 20 Avant entre Alicante y Murcia, y seis AVE o AVLO y cuatro Ouigo que también paran en Alicante.
    await expect(ficha).toContainText(`30 el ${fechaReferencia}`)
    const lista = page.getByTestId('lista-servicios')
    await expect(lista.locator('li')).toHaveCount(30)
    // todos con paso estimado, y la explicación empieza por el motivo, según el sentido, con el nombre
    // de la parada como lo da el horario de cada operador
    const vienen = lista.locator('[title^="Viene de Alicante"][title*=": por eso va por aquí. Estimado"]')
    const van = lista.locator('[title^="Va a Alicante"][title*=": por eso va por aquí. Estimado"]')
    await expect(vienen).toHaveCount(15)
    await expect(van).toHaveCount(15)
    // El rodeo por los otros dos lados del triángulo exigiría invertir la marcha.
    // La alternativa entre terminales recorre la línea ibérica de Elx.
    const tramo = alternativas.segments.find((s) => s.segment_id === ENLACE)!
    const grupo = tramo.groups.find((g) =>
      g.from_node_id === 'alicante-terminal' && g.to_node_id === 'murcia-del-carmen',
    )!
    expect(grupo.alternative?.line_ids).toEqual(['valencia-xativa-alicante', 'alicante-elx-murcia', 'lav-monforte-murcia'])
    expect(grupo.alternative?.via).toContain('Elx-Parc')
    expect(grupo.alternative?.extra_km).toBe(-11)
    expect(grupo.alternative?.extra_min).toBe(8)
    await expect(page.getByTestId('tramo-alternativa')).toHaveText(
      `Si este tramo se cortara, ${fraseOtroCamino(ENLACE)} en las líneas que Oniel tiene cargadas; los demás, sí. Para los más numerosos (${grupo.trains}, entre ${grupo.from_name} y ${grupo.to_name}), 11 km menos y 8 min más.`,
    )
    // de Monforte del Cid ya no sale ninguna conexión a trazos: el enlace está cargado
    await page.goto('/nodo/monforte-del-cid-av')
    await abrirPanel(page)
    const nodo = page.getByTestId('detalle-nodo')
    await expect(nodo).toContainText('Enlace de Monforte del Cid')
    await expect(nodo.getByRole('button', { name: 'Monforte del Cid – Bifurcación Vinalopó' })).toBeVisible()
    await expect(nodo).not.toContainText('no cargada todavía')
  })

  test('el comparador va de Alicante a Murcia por el enlace, sin retroceder a la bifurcación de Murcia', async ({ page }) => {
    await page.goto('/recorridos/alicante-terminal/murcia-del-carmen')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toHaveCount(2)
    const convencional = recorridos.first()
    await expect(convencional).toContainText('77,5 km · 34 min sin paradas')
    const altaVelocidad = recorridos.nth(1)
    await expect(altaVelocidad).toContainText('88,5 km · 26 min sin paradas')
    await expect(altaVelocidad).toContainText('Recorre dos líneas')
    await expect(altaVelocidad).not.toContainText('Bifurcación Murcia')
    await expect(page.getByTestId('recorridos-resumen')).toContainText('trenes directos en este sentido')
  })

  test('los recorridos de Madrid a Murcia respetan el triángulo de Monforte', async ({ page }) => {
    await page.goto('/recorridos/madrid-chamartin/murcia-del-carmen')
    const recorridos = page.getByTestId('recorrido')
    // El más corto baja a Atocha por el túnel y sigue por Albacete, Hellín y Cieza.
    await expect(recorridos.first()).toContainText('451,6 km')
    await expect(recorridos.filter({ hasText: '493,8 km' })).toHaveCount(1)
    const altaVelocidad = recorridos.filter({ hasText: '529,8 km · 2 h 4 min sin paradas' })
    await expect(altaVelocidad).toContainText('Recorre tres líneas')
    // Solo pasa por el enlace el recorrido que llega antes a Alicante, por València y Xàtiva (#208): entra
    // en él desde Alicante/Alacant-Terminal, como los trenes de Alicante a Murcia, y no dobla ninguna esquina
    for (const recorrido of await recorridos.all()) {
      const texto = (await recorrido.textContent()) ?? ''
      if (texto.includes('Alicante/Alacant-Terminal')) expect(texto).toMatch(/Xàtiva|Almansa/)
      else expect(texto).not.toContain('Monforte del Cid')
    }
  })
})

// Los tres enlaces cargados el 23 de noviembre de 2026 (#260): eran conexiones a trazos, y el comparador
// daba rodeos que ningún tren hace (docs/datos.md, «Cómo se cargaron los enlaces de Soto de Cerrato, de
// Aljucén a La Garrovilla y de Atocha a Chamartín»).
test.describe('Los enlaces de Soto de Cerrato y de Aljucén y los túneles de Atocha a Chamartín', () => {
  const TUNEL = 'enlace-atocha-chamartin'
  const ALJUCEN = 'enlace-aljucen-la-garrovilla:aljucen:bif-la-isla'
  const CERRATO = 'enlace-soto-de-cerrato:bif-soto-de-cerrato:aguja-soto-cerrato'

  // Una prueba por enlace. Varias cargas de página seguidas no cabían en el
  // minuto que da el CI a cada prueba en el móvil.
  for (const [id, nombre, km] of [
    ['enlace-soto-de-cerrato', 'Enlace de Soto de Cerrato', '4,4 km'],
    ['enlace-aljucen-la-garrovilla', 'Enlace de Aljucén a La Isla', '5,8 km'],
    [TUNEL, 'Túnel de Atocha a Chamartín por Recoletos', '8,0 km'],
    ['enlace-tunel-sol', 'Túnel de Atocha a Chamartín por Sol', '8,7 km'],
  ]) {
    test(`${nombre}: cuelga de su línea en la lista y tiene su ficha`, async ({ page }) => {
      await page.goto('/')
      await abrirPanel(page)
      await expect(page.getByTestId('ficha-red')).toContainText(FICHA_RED)
      await abrirLinea(page, id)
      await expect(page).toHaveURL(new RegExp(`/linea/${id}$`))
      await expect(page.getByRole('heading', { name: nombre })).toBeVisible()
      await expect(page.getByTestId('ficha-linea')).toContainText(km)
    })
  }

  test('el buscador encuentra el túnel por su nombre', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    const lupa = page.getByTestId('buscador-abrir')
    if (await lupa.isVisible()) await lupa.click()
    const campo = page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
    await campo.fill('túnel de atocha')
    await expect(page.getByRole('option').filter({ hasText: 'Túnel de Atocha a Chamartín por Sol' })).toContainText('Enlace convencional · 8,7 km')
    await campo.fill('túnel de atocha a chamartín por recoletos')
    const primero = page.getByRole('option').first()
    await expect(primero).toContainText('Túnel de Atocha a Chamartín por Recoletos')
    await expect(primero).toContainText('Enlace convencional · 8,0 km')
    await campo.press('Enter')
    await expect(page).toHaveURL(new RegExp(`/linea/${TUNEL}$`))
  })

  test('sus tramos llevan los trenes que los recorren', async ({ page }) => {
    for (const [tramo, rotulo, km] of [
      [ALJUCEN, 'Tramo 1 de 1 · Enlace de Aljucén a La Isla', '5,8 km'],
      [CERRATO, 'Tramo 1 de 1 · Enlace de Soto de Cerrato', '4,4 km'],
      [`${TUNEL}:madrid-recoletos:madrid-nuevos-ministerios`, 'Tramo 2 de 3 · Túnel de Atocha a Chamartín por Recoletos', '2,7 km'],
    ]) {
      await page.goto(`/tramo/${tramo}`)
      await abrirPanel(page)
      const ficha = page.getByTestId('detalle-tramo')
      await expect(ficha).toContainText(rotulo)
      await expect(ficha).toContainText(km)
      await expect(page.getByTestId('tramo-alternativa')).toContainText(fraseOtroCamino(tramo))
    }
  })

  test('el comparador distingue los dos túneles ibéricos de Atocha a Chamartín', async ({ page }) => {
    await page.goto('/recorridos/madrid-puerta-de-atocha/madrid-chamartin')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toHaveCount(2)
    await expect(recorridos.locator('.recorrido-titulo')).toHaveText(['Por Recoletos', 'Por Sol'])
    await expect(recorridos.last()).toContainText('8,7 km · 6 min sin paradas')
    // Antes el único recorrido doblaba en la bifurcación de Torrejón de Velasco.
    await expect(recorridos.first()).toContainText('8,0 km · 8 min sin paradas')
    await expect(recorridos.first()).not.toContainText('Torrejón de Velasco')
  })

  test('el comparador distingue el ramal de Magaz de las dos formas de llegar al enlace de Soto de Cerrato', async ({ page }) => {
    await page.goto('/recorridos/merida/badajoz')
    await expect(page.getByTestId('recorrido').first()).toContainText('59,1 km')
    await page.goto('/recorridos/palencia/burgos-rosa-manzano')
    const caminos = page.getByTestId('recorrido')
    await expect(caminos).toHaveCount(3)
    await expect(caminos.first()).toContainText('91,3 km')
    await expect(caminos.nth(1)).toContainText('93,6 km')
    await expect(caminos.nth(2)).toContainText('93,7 km')
    await expect(caminos.locator('.recorrido-titulo')).toHaveText(['Por el ramal de Magaz', 'Por el cambiador de Villamuriel', 'Por la alta velocidad'])
  })
})
