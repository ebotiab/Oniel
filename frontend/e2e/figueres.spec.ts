import { expect, test } from '@playwright/test'

/** El campo del buscador: en escritorio está a la vista; en el móvil lo despliega la lupa. */
async function abrirBuscador(page: import('@playwright/test').Page) {
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  return page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
}

test.describe('La línea de alta velocidad Barcelona – Girona – Figueres', () => {
  test('la línea tiene su ficha, con sus tres estaciones en el esquema, y describe los TGV cargados', async ({ page }) => {
    await page.goto('/linea/lav-barcelona-figueres')
    await expect(page.getByRole('heading', { name: 'Línea de alta velocidad Barcelona – Girona – Figueres' })).toBeVisible()
    await expect(page.locator('body')).toContainText('Une Barcelona-Sants con Girona y Figueres-Vilafant')
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(page.getByText('los TGV de SNCF Voyageurs entre París y Barcelona', { exact: false })).toBeVisible()
    const pie = page.getByTestId('mas-detalle').getByTestId('pie-fuente').first()
    await expect(pie).toContainText('osm-relation-11082425')
    await expect(pie).toContainText('adif-tramos-v68')
    const esquema = page.getByTestId('esquema')
    for (const estacion of ['Barcelona-Sants', 'Girona', 'Figueres-Vilafant', 'Límite con la sección internacional']) {
      await expect(esquema).toContainText(estacion)
    }
  })

  for (const [texto, nombre, id] of [
    ['girona', 'Girona', 'girona'],
    ['figueres', 'Figueres-Vilafant', 'figueres-vilafant'],
  ]) {
    test(`el buscador lleva a ${nombre}`, async ({ page }) => {
      await page.goto('/')
      await expect(page.getByTestId('vista-red')).toBeVisible()
      const campo = await abrirBuscador(page)
      await campo.fill(texto)
      const opcion = page.getByRole('option').filter({ hasText: nombre }).filter({ hasText: 'Estación' }).first()
      await expect(opcion).toBeVisible()
      await opcion.click()
      await expect(page).toHaveURL(new RegExp(`/nodo/${id}$`))
      const ficha = page.getByTestId('detalle-nodo')
      await expect(ficha.getByRole('heading', { name: nombre })).toBeVisible()
      // destinos directos del día de referencia
      await expect(ficha).toContainText('Barcelona-Sants')
      await expect(ficha).toContainText('Madrid-Puerta de Atocha')
    })
  }

  test('entre Girona y Figueres se citan ambos planos sin añadir una parada en el túnel', async ({ page }) => {
    await page.goto('/tramo/lav-barcelona-figueres:girona:figueres-vilafant')
    const ficha = page.getByTestId('detalle-tramo')
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await ficha.getByTestId('mas-detalle').locator('summary').click()
    const pie = ficha.getByTestId('pie-fuente').first()
    await expect(pie).toContainText('osm-relation-11082425')
    await expect(pie).toContainText('adif-tramos-v68')
    await expect(pie.getByRole('link', { name: /Administrador de infraestructuras ferroviarias/ })).toHaveAttribute('href', /4ec7c0fb3cab42b0b488d65e65eeb7aa/)
    await expect(ficha).toContainText('290 km/h')
  })

  test('de Barcelona-Sants ya no sale una conexión a trazos hacia la frontera: sale esta línea', async ({ page }) => {
    await page.goto('/nodo/barcelona-sants')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Barcelona-Sants' })).toBeVisible()
    await expect(ficha).toContainText('empieza la de Girona y Figueres')
    await expect(ficha).not.toContainText('LAV Barcelona – frontera francesa')
    await expect(ficha).toContainText('Girona')
    // las dos líneas de alta velocidad de la estación salen de la misma relación de OpenStreetMap:
    // se cita una vez; la convencional de Portbou y la de Tarragona por la costa salen de otras, y
    // se citan aparte
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await ficha.getByTestId('mas-detalle').locator('summary').click()
    const pie = ficha.getByTestId('pie-fuente').first()
    // Las tres relaciones de OSM siguen agrupadas. La 276 desde L’Hospitalet tiene otra fuente.
    await expect(pie.locator('p')).toHaveCount(2)
    const adif = pie.locator('p').filter({ hasText: 'adif-tramos-v68' })
    await expect(adif).toContainText('Fuente del trazado: © Administrador de infraestructuras ferroviarias')
    await expect(adif).toContainText('Identificador de la fuente: adif-tramos-v68')
    await expect(pie.locator('p').filter({ hasText: 'osm-relation-11082425' })).toContainText(/^Fuentes del trazado: Colaboradores de OpenStreetMap/)
    expect((await pie.innerText()).match(/Colaboradores de OpenStreetMap/g)).toHaveLength(1)
    expect((await pie.innerText()).match(/osm-relation-11082425/g)).toHaveLength(1)
  })

  test('en Llers la línea enlaza con la sección internacional y el trazo discontinuo empieza en la frontera', async ({ page }) => {
    await page.goto('/nodo/limite-seccion-internacional')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Límite con la sección internacional' })).toBeVisible()
    await expect(ficha).toContainText('Sección internacional de Figueres a la frontera del Pertús')
    await expect(ficha).not.toContainText('no cargada todavía')
    await page.goto('/nodo/frontera-pertus')
    await expect(ficha.getByRole('heading', { name: 'Frontera del Pertús' })).toBeVisible()
    await expect(ficha).toContainText('Sección internacional hacia Perpiñán')
    await expect(ficha).toContainText('no cargada todavía')
  })

  test('la ficha sitúa la frontera dentro del túnel y distingue el cambio de gestor', async ({ page }) => {
    await page.goto('/linea/llers-frontera-pertus')
    await expect(page.getByRole('heading', { name: 'Sección internacional de Figueres a la frontera del Pertús' })).toBeVisible()
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    const esquema = page.getByTestId('esquema')
    for (const punto of ['Límite con la sección internacional', 'Boca sur del túnel del Pertús', 'Frontera del Pertús']) {
      await expect(esquema).toContainText(punto)
    }
    await page.getByTestId('mas-detalle').locator('summary').click()
    await expect(page.locator('body')).toContainText('Línea Figueras Perpignan')
    await expect(page.locator('body')).toContainText('Institut Cartogràfic i Geològic de Catalunya')
  })

  test('por los dos tramos del Pertús solo pasan los ocho internacionales', async ({ page }) => {
    for (const tramo of ['limite-seccion-internacional:boca-sur-pertus', 'boca-sur-pertus:frontera-pertus']) {
      await page.goto('/tramo/llers-frontera-pertus:' + tramo)
      const ficha = page.getByTestId('detalle-tramo')
      await expect(ficha).toBeVisible()
      const asa = page.getByRole('button', { name: 'Ampliar el panel' })
      if (await asa.isVisible()) await asa.click()
      await expect(page.getByTestId('tramo-vias')).toHaveText('Vía doble')
      await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ERTMS de nivel 1')
      await expect(page.getByTestId('tramo-atributo-mando')).toContainText('Puesto de control central o local')
      for (const [operador, numeros] of [
        ['renfe', ['09725', '09730', '09737', '09742']],
        ['sncf', ['9704', '9708', '9711', '9715']],
      ] as const) {
        const lista = ficha.getByTestId('trenes-' + operador).locator('li')
        await expect(lista).toHaveCount(4)
        for (const numero of numeros) await expect(lista.filter({ hasText: numero })).toHaveCount(1)
      }
    }
  })

  test('los tramos son de vía doble, con ERTMS de nivel 1 y ASFA', async ({ page }) => {
    await page.goto('/tramo/lav-barcelona-figueres:girona:figueres-vilafant')
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía doble')
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ERTMS de nivel 1 y ASFA')
  })

  test('los TGV de SNCF cuentan una sola vez en Girona–Figueres y hasta el límite', async ({ page }) => {
    for (const tramo of ['girona:figueres-vilafant', 'figueres-vilafant:limite-seccion-internacional']) {
      await page.goto(`/tramo/lav-barcelona-figueres:${tramo}`)
      const ficha = page.getByTestId('detalle-tramo')
      await expect(ficha).toBeVisible()
      const asa = page.getByRole('button', { name: 'Ampliar el panel' })
      if (await asa.isVisible()) await asa.click()
      await expect(page.getByTestId('tramo-operadores')).toContainText('SNCF Voyageurs 4')
      const trenes = ficha.getByTestId('trenes-sncf')
      await expect(trenes.getByRole('heading')).toHaveText('SNCF Voyageurs · 4')
      await expect(trenes.locator('li')).toHaveCount(4)
      for (const numero of ['9704', '9708', '9711', '9715']) {
        await expect(trenes.locator('li').filter({ hasText: `TGV ${numero}` })).toHaveCount(1)
      }
      await expect(trenes).toContainText('Barcelona-Sants')
      await expect(trenes).not.toContainText('Barcelone')
    }
  })

  for (const nodo of ['barcelona-sants', 'girona', 'figueres-vilafant']) {
    test(`la ficha de ${nodo} incluye París con fuente SNCF y sin línea francesa inventada`, async ({ page }) => {
      await page.goto(`/nodo/${nodo}`)
      const ficha = page.getByTestId('detalle-nodo')
      await expect(ficha).toBeVisible()
      const asa = page.getByRole('button', { name: 'Ampliar el panel' })
      if (await asa.isVisible()) await asa.click()
      // El panel se abre antes de recibir los destinos. Esperar la lista antes de comprobar si hay más.
      await expect(ficha.getByTestId('lista-destinos')).toBeVisible()
      const todos = ficha.getByTestId('destinos-ver-todos')
      if (await todos.isVisible()) await todos.click()
      const paris = ficha.getByTestId('lista-destinos').locator('li').filter({ hasText: 'Paris Gare de Lyon' })
      await expect(paris).toHaveCount(1)
      await expect(paris).toContainText('2 trenes')
      await expect(paris).toContainText('TGV')
      await expect(paris).toContainText('SNCF Voyageurs')
      await expect(paris.getByRole('button')).toHaveCount(0)
      const perpignan = ficha.getByTestId('lista-destinos').locator('li').filter({ hasText: /^Perpignan/ })
      await expect(perpignan).toHaveCount(1)
      await expect(perpignan).toContainText('4 trenes')
      await expect(perpignan).toContainText('Renfe Viajeros 2, SNCF Voyageurs 2')
    })
  }

  test('el comparador encuentra Madrid – Girona y Barcelona – Figueres', async ({ page }) => {
    await page.goto('/recorridos/madrid-puerta-de-atocha/girona')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.first()).toBeVisible()
    await expect(recorridos.first()).toContainText('714,1 km')
    await expect(recorridos.first().getByTestId('recorrido-trenes')).toContainText(/\d+ trenes directos en el horario del /)
    await page.goto('/recorridos/barcelona-sants/figueres-vilafant')
    await expect(recorridos.first()).toBeVisible()
    await expect(recorridos.first()).toContainText('128,9 km')
    await expect(recorridos.first().getByTestId('recorrido-trenes')).toContainText(/\d+ trenes directos en el horario del /)
  })
})
