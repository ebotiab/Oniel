import { expect, test } from '@playwright/test'

/** El campo del buscador: en escritorio está a la vista; en el móvil lo despliega la lupa. */
async function abrirBuscador(page: import('@playwright/test').Page) {
  const lupa = page.getByTestId('buscador-abrir')
  if (await lupa.isVisible()) await lupa.click()
  return page.getByRole('combobox', { name: 'Buscar una estación o una línea' })
}

test.describe('El ramal de Espelúy a Jaén', () => {
  test('el buscador lleva a Jaén y su ficha dice a dónde se llega sin cambiar de tren', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('vista-red')).toBeVisible()
    const campo = await abrirBuscador(page)
    await campo.fill('jaen')
    const primero = page.getByRole('option').first()
    await expect(primero).toContainText('Jaén')
    await expect(primero).toContainText('Estación')
    await campo.press('Enter')
    await expect(page).toHaveURL(/\/nodo\/jaen$/)
    const ficha = page.getByTestId('detalle-nodo')
    await expect(ficha.getByRole('heading', { name: 'Jaén' })).toBeVisible()
    await expect(ficha).toContainText('Estación término')
    // El autobús a Córdoba no aparece como destino ferroviario.
    await expect(ficha.getByTestId('destinos-directos')).toContainText('Ningún tren con viajeros sale de aquí')
    await expect(ficha.getByTestId('lista-destinos')).toHaveCount(0)
    await expect(ficha.locator('.lista-servicios li')).toHaveCount(0)
    // y la interrupción vigente, con su fuente
    await expect(ficha).toContainText('autobús en Almuradiel-Viso del Marqués')
    await expect(ficha).toContainText('Desde Cádiz y Sevilla se cambia en Córdoba')
  })

  test('la línea tiene su ficha con las dos agujas y los tres tramos de vía única', async ({ page, isMobile }) => {
    await page.goto('/linea/espeluy-jaen')
    await expect(page.getByRole('heading', { name: 'Línea convencional Espelúy – Jaén' })).toBeVisible()
    await expect(page.locator('body')).toContainText('Desde allí hay una sola vía hasta Jaén')
    await expect(page.locator('body')).toContainText('los trenes de Madrid pueden tomar el enlace directo')
    const esquema = page.getByTestId('esquema')
    await expect(esquema).toContainText('Espelúy')
    await expect(esquema).toContainText('lado estación')
    // En el esquema compacto, las bifurcaciones intermedias conservan su botón sin rótulo.
    const bif = esquema.getByTestId('esquema-nodo-bif-espeluy-jaen')
    await expect(bif).toBeVisible()
    await expect(bif).toHaveAccessibleName('Bif. de Espelúy lado Jaén, kilómetro 1,6')
    if (!isMobile) await expect(esquema).toContainText('lado Jaén')
    await expect(esquema).toContainText('Mengíbar-Artichuela')
    await expect(esquema).toContainText('Jaén')
  })

  test('un tramo del ramal dice su vía única y su bloqueo', async ({ page }) => {
    await page.goto('/tramo/espeluy-jaen:mengibar-artichuela:jaen')
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toBeVisible()
    await expect(page.getByTestId('tramo-vias')).toHaveText('Vía única')
    // la señalización va bajo «Más detalle»: está en la ficha aunque plegada
    await expect(ficha.getByText('De liberación automática en vía única')).toHaveCount(1)
  })

  test('la vía directa enlaza con la de Jaén sin entrar en Espelúy y conserva el aviso de obras', async ({ page }) => {
    await page.goto('/linea/enlace-espeluy')
    await expect(page.getByRole('heading', { name: 'Enlace de Espelúy' })).toBeVisible()
    await expect(page.getByTestId('esquema')).toContainText('lado Linares')
    await expect(page.getByTestId('esquema')).toContainText('lado Jaén')
    await page.goto('/tramo/enlace-espeluy:bif-espeluy-linares:bif-espeluy-jaen')
    const ficha = page.getByTestId('detalle-tramo')
    await expect(ficha).toBeVisible()
    await expect(ficha.getByTestId('tramo-vias')).toHaveText('Vía única')
    await expect(ficha).toContainText('Almuradiel-Viso del Marqués')
    await expect(ficha.locator('.lista-servicios li')).toHaveCount(0)
  })

  test('el comparador encuentra el recorrido de Madrid a Jaén', async ({ page }) => {
    await page.goto('/recorridos/madrid-puerta-de-atocha/jaen')
    const recorridos = page.getByTestId('recorrido')
    await expect(recorridos.first()).toBeVisible()
    await expect(recorridos.first()).toContainText('369,2 km · tiempo sin estimar')
    await expect(recorridos.first()).toContainText('Enlace de Espelúy')
    await expect(recorridos.first()).toContainText('Recorre dos líneas')
    // el recorrido está cortado hoy, y lo dice
    await expect(recorridos.first()).toContainText('Sin circulación hoy')
  })
})
