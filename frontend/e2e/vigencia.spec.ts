import { expect, test } from '@playwright/test'

import { cobertura } from './instantanea.ts'

const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const tramo = 'lav-madrid-sevilla:ciudad-real:puertollano'

test('la cobertura parcial conserva la fuente anterior sin atribuirle los horarios del día', async ({ page }) => {
  const datasets = [...(cobertura.datasets ?? []), ...(cobertura.unavailable_datasets ?? [])]
  const anterior = datasets.find((d) => d.operator_id === 'ouigo')!
  const parcial = {
    ...cobertura,
    datasets: datasets.filter((d) => d.operator_id !== 'ouigo'),
    unavailable_datasets: [{ ...anterior, valid_from: '2026-06-26', valid_to: '2026-12-12' }],
    reference_date: '2026-12-18',
    feed_start: '2026-12-16',
    feed_end: '2027-04-30',
  }
  await page.route(/\/(data\/coverage\.json|api\/coverage)$/, (route) => route.fulfill({ json: parcial }))
  await page.goto('/cobertura')
  await expect(page.getByTestId('cobertura-validez')).toContainText('Cobertura parcial de horarios')
  await expect(page.getByTestId('pagina-cobertura').getByTestId('horario-parcial')).toContainText('Horario no disponible para Ouigo España')
  const ouigo = page.getByTestId('operador-ouigo')
  await expect(ouigo).toContainText('El último horario cubre del 26 de junio de 2026 al 12 de diciembre de 2026.')
  await expect(ouigo).not.toContainText('No publica')
  await expect(ouigo).toContainText('Punto de Acceso Nacional')
})

test('una ficha sin horarios consultables no anuncia que no pasan trenes', async ({ page }) => {
  await page.route(/\/(data\/segments\/lav-madrid-sevilla--ciudad-real--puertollano\.json|api\/segments\/[^/]+\/services.*)$/, async (route) => {
    const response = await route.fetch()
    const ficha = await response.json()
    await route.fulfill({ json: { ...ficha, passes: [], missing_operator_ids: ['ouigo', 'iryo', 'renfe'] } })
  })
  await page.goto(`/tramo/${tramo}`)
  const panel = page.getByTestId('detalle-tramo')
  await expect(panel.getByTestId('horario-parcial')).toContainText('Horario no disponible para Ouigo España, Iryo y Renfe Viajeros')
  await expect(panel.getByTestId('tramo-sin-trenes')).toHaveCount(0)
  await expect(panel).not.toContainText('· 0 el')
})

test('las consultas fuera de todos los calendarios no presentan cero afectados', { tag: '@api' }, async ({ page }) => {
  test.skip(estatico, 'la simulación necesita la API')
  await page.goto(`/tramo/${tramo}/cierre/2099-01-01/09:00-10:00`)
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado.getByTestId('horario-parcial')).toContainText('Renfe Viajeros')
  await expect(resultado).toContainText('no permiten determinar cuántos trenes')
  await expect(resultado).not.toContainText('0 trenes afectados')
})

test('el horario parcial de un operador no se convierte en ausencia de servicio', async ({ page }) => {
  await page.route(/\/(data\/segments\/lav-madrid-sevilla--ciudad-real--puertollano\.json|api\/segments\/[^/]+\/services.*)$/, async (route) => {
    const response = await route.fetch()
    const ficha = await response.json()
    await route.fulfill({ json: { ...ficha, passes: [], missing_operator_ids: [], partial_operator_ids: ['renfe'] } })
  })
  await page.goto(`/tramo/${tramo}`)
  const panel = page.getByTestId('detalle-tramo')
  await expect(panel.getByTestId('horario-parcial')).toContainText('Horario parcial de Renfe Viajeros')
  await expect(panel.getByTestId('tramo-sin-trenes')).toHaveCount(0)
  await expect(panel).not.toContainText('· 0 el')
})

test('el 13 de diciembre se conserva el 05203 que sí figura en el horario parcial', { tag: '@api' }, async ({ page }) => {
  test.skip(estatico, 'la simulación necesita la API')
  await page.goto('/tramo/lav-albacete-alicante:monforte-del-cid-av:alicante-terminal/cierre/2026-12-13/19:45-20:05')
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado.getByTestId('horario-parcial')).toContainText('Horario parcial de Renfe Viajeros')
  await expect(resultado).toContainText('AVE 05203')
})

test('el cierre que llega al 25 de enero avisa del cambio de cobertura', { tag: '@api' }, async ({ page }) => {
  test.skip(estatico, 'la simulación necesita la API')
  await page.goto(`/tramo/${tramo}/cierre/2027-01-24/23:55-00:05`)
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado.getByTestId('horario-parcial')).toContainText('Horario parcial de Renfe Viajeros')
  await expect(resultado.getByTestId('horario-parcial')).not.toContainText('Ouigo España')
  await expect(resultado).toContainText('no permiten determinar cuántos trenes')
  await expect(resultado).toContainText('De los 112 trenes considerados, ninguno figura como afectado')
  await expect(resultado).not.toContainText('0 trenes afectados')
})

test('una laguna entre dos fechas con trenes no es un cierre de la línea', { tag: '@api' }, async ({ page }) => {
  test.skip(estatico, 'la simulación necesita la API')
  await page.goto(`/tramo/${tramo}/cierre/2027-05-01/03:00-03:05`)
  const resultado = page.getByTestId('sim-resultado')
  const aviso = resultado.getByTestId('horario-parcial')
  await expect(aviso).toContainText('Horario no disponible para Renfe Viajeros')
  await expect(aviso).not.toContainText('Ouigo España')
  await expect(resultado).toContainText('De los 39 trenes considerados, ninguno figura como afectado')
  await expect(resultado).toContainText('no permiten determinar cuántos trenes')
  await expect(resultado).not.toContainText('0 trenes afectados')
})

test('al terminar el calendario de Ouigo durante el cierre se identifican ambos operadores sin horario', { tag: '@api' }, async ({ page }) => {
  test.skip(estatico, 'la simulación necesita la API')
  await page.goto(`/tramo/${tramo}/cierre/2027-08-08/23:55-00:05`)
  const resultado = page.getByTestId('sim-resultado')
  await expect(resultado.getByTestId('horario-parcial')).toContainText('Horario no disponible para Ouigo España y Renfe Viajeros')
  await expect(resultado).toContainText('De los 29 trenes considerados, ninguno figura como afectado')
  await expect(resultado).toContainText('no permiten determinar cuántos trenes')
  await expect(resultado).not.toContainText('0 trenes afectados')
})
