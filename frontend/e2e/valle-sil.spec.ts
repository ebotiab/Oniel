import { expect, test } from '@playwright/test'

const sil = 'ponferrada-monforte'
const mino = 'monforte-ourense'
const canaval = mino + ':canaval:areas'

test('de Ponferrada a Ourense por Monforte y los valles del Sil y del Miño', async ({ page }) => {
  for (const [id, tramos, parada, referencia] of [
    [sil, 15, 'O Barco de Valdeorras', 'A Pobra do Brollón'],
    [mino, 7, 'Os Peares', 'Santo Estevo do Sil'],
  ] as const) {
    await page.goto('/linea/' + id)
    const esquema = page.getByTestId('esquema')
    await expect(esquema.getByRole('button', { name: /^Tramo / })).toHaveCount(tramos)
    for (const nombre of ['Monforte de Lemos', parada, referencia]) {
      await expect(esquema).toContainText(nombre)
    }
  }
  for (const [desde, hasta] of [['ponferrada', 'ourense'], ['ourense', 'ponferrada']]) {
    await page.goto('/recorridos/' + desde + '/' + hasta)
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos).toContainText(['156,2 km'])
    await expect(recorridos.first()).toContainText('Invierte la marcha en Monforte de Lemos.')
  }
})

test('los desvíos de Canaval por León se distinguen aunque midan lo mismo @api', async ({ page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Se necesita la simulación de la API')
  const errores: string[] = []
  page.on('console', (msg) => {
    if (msg.type() === 'error' && /same key/.test(msg.text())) errores.push(msg.text())
  })
  await page.goto('/tramo/' + canaval + '/cierre/2026-12-18/00:00-23:59')
  const cierre = page.getByTestId('sim-resultado')
  for (const numero of ['12611', '00622', '04114']) await expect(cierre).toContainText(numero)
  const desvio = page.getByTestId('sim-alternativa')
  await expect(desvio).toContainText('336,8 km')
  // La vuelta por A Coruña es más corta. Al cerrar también esa salida reaparecen
  // los dos caminos por León que miden lo mismo y deben mantener nombres distintos.
  const escenario = 'c~' + canaval + ';c~monforte-lugo-coruna:guitiriz:teixeiro'
  await page.goto('/escenario/' + escenario + '/2026-12-18/00:00-23:59')
  for (const numero of ['12611', '00622', '04114']) await expect(cierre).toContainText(numero)
  await expect(desvio).toContainText('Pasa por el cambiador de Vilecha')
  await expect(desvio).toContainText('Pasa por el cambiador de Clasificación')
  expect(errores).toEqual([])
})
