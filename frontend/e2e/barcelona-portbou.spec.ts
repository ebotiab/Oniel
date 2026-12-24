import { expect, test } from '@playwright/test'
import type { NodeServicesOut } from '../src/data/types.ts'
import { fraseOtroCamino } from './instantanea.ts'

/** El campo del buscador: en escritorio está a la vista; en el móvil lo despliega la lupa. */
async function abrirBuscador(page: import('@playwright/test').Page) {
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  return page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
}

test.describe('La línea Barcelona – Girona – Portbou', () => {
  test('la línea tiene su ficha, con Granollers, Girona, Figueres y Portbou en el esquema', async ({ page }) => {
    await page.goto('/linea/barcelona-girona-portbou')
    await expect(page.getByRole('heading', { name: 'Línea convencional Barcelona – Girona – Portbou' })).toBeVisible()
    await expect(page.locator('body')).toContainText('Une Barcelona con Girona, Figueres y Portbou')
    const esquema = page.getByTestId('esquema')
    for (const estacion of ['Barcelona-Sants', 'Granollers Centre', 'Maçanet-Massanes', 'Girona', 'Figueres', 'Portbou']) {
      await expect(esquema).toContainText(estacion)
    }
  })

  test('el buscador distingue Figueres de Figueres-Vilafant', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    const campo = await abrirBuscador(page)
    await campo.fill('figueres')
    const opcion = page.getByRole('option').filter({ hasText: /^Figueres(?!-)/ }).filter({ hasText: 'Estación' }).first()
    await expect(opcion).toBeVisible()
    await opcion.click()
    await expect(page).toHaveURL(/\/nodo\/figueres$/)
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Figueres', exact: true })).toBeVisible()
    await expect(ficha).toContainText('Figueres-Vilafant')
    // destinos directos del día de referencia
    await expect(ficha).toContainText('Portbou')
  })

  test('Girona es una estación de las dos líneas', async ({ page }) => {
    await page.goto('/nodo/girona')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Girona', exact: true })).toBeVisible()
    const ampliar = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await ampliar.isVisible()) await ampliar.click()
    await expect(ficha.getByTestId('lista-destinos')).toBeVisible()
    const todos = ficha.getByTestId('destinos-ver-todos')
    if (await todos.isVisible()) await todos.click()
    await expect(ficha).toContainText('Figueres-Vilafant')
    await expect(ficha).toContainText('Flaçà')
    await expect(ficha).not.toContainText('Línea convencional Girona – Portbou')
  })

  test('la R11 sigue por Sant Andreu y la línea de Mataró se separa', async ({ page }) => {
    await page.goto('/nodo/barcelona-sant-andreu')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Barcelona-Sant Andreu' })).toBeVisible()
    await expect(ficha).toContainText('La Sagrera sin detenerse allí')
    await expect(ficha).toContainText('La línea 270 sigue por Sant Andreu hacia Granollers')
    await expect(ficha).toContainText('Las vías de la 276 se separan hacia la costa por Mataró')
  })

  test('Portbou distingue los dos anchos de vía hasta la frontera', async ({ page }) => {
    await page.goto('/nodo/portbou')
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Portbou' })).toBeVisible()
    // La lista usa el nombre corto, seguido del tipo de línea.
    await expect(ficha).toContainText('Portbou a la frontera en ancho ibérico convencional')
    await expect(ficha).toContainText('Portbou a la frontera en ancho estándar convencional')
    await expect(ficha).not.toContainText('no cargada todavía')
  })

  test('de Vilamalla a Figueres hay bloqueo de vía doble sin control centralizado', async ({ page }) => {
    await page.goto('/tramo/barcelona-girona-portbou:vilamalla:figueres')
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    const asa = page.getByRole('button', { name: 'Ampliar el panel' })
    if (await asa.isVisible()) await asa.click()
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía doble')
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
    await expect(page.getByTestId('tramo-atributo-mando')).toHaveText('Sin control centralizado')
  })

  test('el tramo de Granollers dice si sus trenes tendrían otro camino', async ({ page }) => {
    const id = 'barcelona-girona-portbou:granollers-centre:sant-celoni'
    await page.goto(`/tramo/${id}`)
    await expect(page.getByTestId('tramo-alternativa')).toContainText(fraseOtroCamino(id))
  })

  test('el comparador enseña los dos caminos de Barcelona a Girona y a Figueres', async ({ page }) => {
    const recorridos = page.getByTestId('recorrido')
    await page.goto('/recorridos/barcelona-sants/girona')
    await expect(recorridos).toHaveCount(2)
    await expect(recorridos.nth(0)).toContainText('94,1 km')
    await expect(recorridos.nth(1)).toContainText('100,7 km')
    await expect(recorridos.nth(1).getByTestId('recorrido-trenes')).toContainText(/\d+ trenes directos en el horario del /)

    await page.goto('/recorridos/barcelona-sants/figueres')
    await expect(recorridos).toHaveCount(2)
    await expect(recorridos.nth(0)).toContainText('135,7 km')
    await expect(recorridos.nth(0)).toContainText('Recorre dos líneas')
    await expect(recorridos.nth(1)).toContainText('142,3 km')
  })
})

test('el cuadro de la R11 separa los cambios de hora y el día de Navidad', { tag: '@api' }, async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se comprueba el calendario de cada día.')
  async function paradas(id: string, date: string) {
    const res = await request.get('/api/nodes/' + id + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    return (await res.json() as NodeServicesOut).calls
  }
  for (const [date, primera, segunda] of [
    ['2026-12-21', '12:35', '14:35'],
    ['2026-12-22', '12:35', '14:35'],
    ['2026-12-24', '12:35', '14:35'],
    ['2026-12-25', '12:35', '14:35'],
    ['2027-01-06', '12:35', '14:35'],
    ['2027-01-07', '12:35', '14:35'],
    ['2027-01-24', '12:35', '14:35'],
  ] as const) {
    const portbou = await paradas('portbou', date)
    for (const [numero, hora] of [['15862', primera], ['15866', segunda]]) {
      const tren = portbou.filter(c => c.train_number === numero)
      expect(tren).toHaveLength(1)
      expect(tren[0]).toMatchObject({ departure: hora, boards: true, alights: false })
    }
  }
  for (const fecha of ['2026-12-18', '2026-12-22', '2026-12-24', '2027-01-15', '2027-01-22']) {
    const figueres = await paradas('figueres', fecha)
    expect(figueres.some(c => c.train_number === '15770')).toBe(false)
    expect(figueres.find(c => c.train_number === '15868')?.departure).toBe('15:46')
    const girona = await paradas('girona', fecha)
    expect(girona.find(c => c.train_number === '15770')).toMatchObject({
      departure: '06:14', boards: true, alights: false,
    })
  }
  for (const date of ['2026-12-24', '2026-12-25', '2026-12-26']) {
    const oferta = await paradas('figueres', date)
    for (const numero of ['15738', '15850']) {
      expect(oferta.filter(c => c.train_number === numero)).toHaveLength(date === '2026-12-25' ? 0 : 1)
    }
  }
})
