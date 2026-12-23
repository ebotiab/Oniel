import { expect, test } from '@playwright/test'

const mino = 'ourense-vigo-guixar'
const puente = 'guillarei-tui:tui:frontera-tui'

test('la vía del Miño y la frontera se mantienen visibles durante el transbordo', async ({ page }) => {
  await page.goto('/linea/' + mino)
  const esquema = page.getByTestId('esquema')
  await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(21)
  for (const nombre of ['Ribadavia', 'Guillarei', 'O Porriño', 'Redondela', 'Vigo-Guixar']) {
    await expect(esquema).toContainText(nombre)
  }
  await page.goto('/tramo/' + puente)
  const aviso = page.getByTestId('interrupcion')
  await expect(aviso).toContainText('Celta')
  await expect(aviso).toContainText('Valença')
  await expect(aviso).toContainText('autobús')
})

test('As Gándaras y Louredo-Valos se distinguen de las paradas del regional', async ({ page }) => {
  for (const [id, funcion] of [
    ['as-gandaras', 'apartadero entre Guillarei y O Porriño'],
    ['louredo-valos', 'remodelación de sus andenes'],
  ] as const) {
    await page.goto('/nodo/' + id)
    const ficha = page.getByText(funcion)
    await expect(ficha).toBeVisible()
    await expect(ficha).toContainText('No figura como parada')
    const detalle = page.getByTestId('detalle-nodo')
    await expect(detalle.getByTestId('nodo-pk')).toHaveCount(1)
    await expect(detalle.getByTestId('nodo-lineas')).toHaveCount(0)
    const tramos = id === 'as-gandaras'
      ? ['Aguja norte de Guillarei – As Gándaras', 'As Gándaras – O Porriño']
      : ['O Porriño – Louredo-Valos', 'Louredo-Valos – Aguja de entrada a Redondela']
    for (const name of tramos) await expect(detalle.getByRole('button', { name, exact: true })).toBeVisible()
  }
})

test('el Celta puede ir al puente sin entrar en Guillarei y existe otra ruta con inversión', async ({ page }) => {
  await page.goto('/recorridos/vigo-guixar/tui')
  const rutas = page.getByTestId('recorrido')
  await expect(rutas).toHaveCount(2)
  await expect(rutas.first()).toContainText('38,5 km')
  await expect(rutas.first()).not.toContainText('Invierte la marcha')
  await expect(rutas.last()).toContainText('Invierte la marcha en Guillarei.')
})

test('los trenes del Miño no se prolongan por el recorrido de los autobuses @api', async ({ request }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Requiere consultar cada fecha con la API')
  const fecha = '2026-12-18'
  const trenes = async (tramo: string, date = fecha) => {
    const res = await request.get('/api/segments/' + tramo + '/services', { params: { date } })
    expect(res.ok()).toBe(true)
    const { passes } = await res.json() as { passes: { service: { train_number: string } }[] }
    return passes.map(p => p.service.train_number).sort()
  }
  expect(await trenes(mino + ':caldelas:guillarei')).toEqual(['12607', '12608', '12614', '12623'])
  expect(await trenes(mino + ':louredo-valos:aguja-redondela')).toEqual([])
  expect(await trenes(puente)).toEqual([])
  const guixar = mino + ':bif-chapela:vigo-guixar'
  expect(await trenes(guixar)).toHaveLength(15)
  expect(await trenes(mino + ':aguja-redondela:redondela')).toEqual(await trenes(guixar))
  expect(await trenes('arcade-redondela:bif-arcade:cesantes')).toEqual(await trenes(guixar))
  expect(await trenes(guixar, '2027-01-11')).toHaveLength(13)
  expect(await trenes(guixar, '2027-01-12')).toEqual([])
})
