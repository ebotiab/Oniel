import { expect, test } from '@playwright/test'

import { cobertura } from './instantanea.ts'

const estatico = Boolean(process.env.ONIEL_E2E_STATIC)

test.describe('Simular un cierre', { tag: '@api' }, () => {
  test.skip(estatico, 'la simulación necesita la API')

test('los Avant de refuerzo del 16 de diciembre pasan por Almagro sin llegar en tren a Puertollano', async ({ page }) => {
    await page.goto('/tramo/manzanares-ciudad-real:almagro:ciudad-real/cierre/2026-12-16/12:15-14:00')
    const resultado = page.getByTestId('sim-resultado')
    await expect(resultado).toBeVisible()
    for (const [numero, hora] of [['35816', '12:47'], ['35817', '13:15']] as const) {
      const paso = resultado.locator('li', { hasText: 'Avant ' + numero })
      await expect(paso).toHaveCount(1)
      await expect(paso).toContainText(hora)
      await expect(paso).not.toContainText('Puertollano')
    }
    await page.goto('/tramo/lav-madrid-sevilla:ciudad-real:puertollano/cierre/2026-12-16/12:15-14:00')
    await expect(resultado).toBeVisible()
    await expect(resultado).not.toContainText(/35816|35817/)
  })

  test('un cierre que solo coincide con la vuelta muestra el segundo intervalo de Plasencia', async ({ page }) => {
    await page.goto('/tramo/lav-plasencia-badajoz:plasencia:bif-san-esteban/cierre/2026-12-18/22:46-22:55')
    const tren = page.getByTestId('sim-resultado').locator('li').filter({ hasText: '17018' })
    await expect(tren).toHaveCount(1)
    await expect(tren).toContainText('22:46')
    await expect(tren).toContainText('22:50')
    await tren.getByText('Por qué').click()
    await expect(tren).toContainText('Paso 1.')
    await expect(tren).toContainText('Paso 2.')
  })

  test('el caso calculado a mano: AVE 02070, Villanueva–Adamuz, 20/11/2026 de 8:00 a 9:00', async ({ page }) => {
    // Los casos calculados a mano conservan su fecha mediante el enlace reproducible.
    // El formulario de consultas nuevas usa la vigencia común de los feeds actuales.
    await page.goto('/tramo/lav-madrid-sevilla:villanueva-de-cordoba:adamuz/cierre/2026-11-20/08:00-09:00')
    await expect(page.getByTestId('panel-simulacion')).toBeVisible()
    const resultado = page.getByTestId('sim-resultado')
    await expect(resultado).toBeVisible()
    await expect(resultado).toContainText(/trenes afectados/)
    await expect(resultado).toContainText(/afectados con paso estimado/i)
    // el AVE 02070 aparece como afectado con paso estimado entre las 8:34 y las 8:44
    const fila = resultado.locator('li', { hasText: 'AVE 02070' }).first()
    await expect(fila).toBeVisible()
    await expect(fila).toContainText('08:34')
    await expect(fila).toContainText('08:44')
    await fila.getByText('Por qué').click()
    await expect(fila).toContainText(/en proporción a la distancia/)
    // la línea convencional por Alcázar une Madrid y Córdoba a ambos lados del tramo cerrado
    const alternativa = page.getByTestId('sim-alternativa')
    await expect(alternativa).toBeVisible()
    await expect(alternativa).toContainText('Madrid-Puerta de Atocha')
    await expect(alternativa).toContainText('Córdoba')
    await expect(alternativa).toContainText('Alcázar de San Juan')
    await expect(alternativa).toContainText(/vía única/)
    // la explicación del método está disponible
    await page.getByRole('button', { name: 'Cómo se calcula' }).click()
    await expect(page.getByText(/margen del 15 %/)).toBeVisible()
    await expect(resultado.getByText(/El horario de Renfe Viajeros procede de/)).toBeVisible()
    await expect(resultado.getByText(/El horario de Ouigo España procede de/)).toBeVisible()
    // la dirección lleva el día y la franja calculados: el enlace reproduce la simulación
    await expect(page).toHaveURL(/\/cierre\/2026-11-20\/08:00-09:00$/)
  })

  test('un cierre en Despeñaperros señala la alta velocidad como alternativa', async ({ page }) => {
    await page.goto('/tramo/convencional-madrid-alcazar-cordoba:venta-de-cardenas:vilches/cierre/2026-11-20/07:00-10:00')
    const resultado = page.getByTestId('sim-resultado')
    await expect(resultado).toBeVisible()
    await expect(resultado).toContainText('0 trenes afectados de 0 considerados')
    await expect(page.getByTestId('sim-resultado-interrumpido')).toContainText('6 de septiembre de 2026')
    await expect(page.getByTestId('sim-alternativa')).toContainText(/alta velocidad Madrid – Sevilla/)
    // La misma consulta al norte del transbordo sí encuentra trenes.
    await page.goto('/tramo/convencional-madrid-alcazar-cordoba:santa-cruz-de-mudela:almuradiel-viso-del-marques/cierre/2027-01-15/07:38-07:43')
    await expect(resultado).toContainText('Regional 18031')
    await expect(page.getByTestId('sim-resultado-interrumpido')).toHaveCount(0)
  })

  test('un cierre entre Almagro y Ciudad Real afecta a los Intercity desviados por Manzanares', async ({ page }) => {
    await page.goto('/tramo/manzanares-ciudad-real:almagro:ciudad-real/cierre/2026-11-20/13:00-14:00')
    const resultado = page.getByTestId('sim-resultado')
    await expect(resultado).toBeVisible()
    await expect(resultado).toContainText(/trenes afectados/)
    // el Intercity 10080 llega a Ciudad Real a las 13:46 publicadas; su entrada en el tramo es estimada
    const fila = resultado.locator('li', { hasText: 'Intercity 10080' }).first()
    await expect(fila).toBeVisible()
    await expect(fila).toContainText('13:32–13:46')
    await fila.getByText('Por qué').click()
    await expect(fila).toContainText(/dentro de la ventana/)
    await expect(fila).toContainText(/entra en esta línea por Manzanares/)
    await expect(fila).toContainText(/196 km por esa línea hasta Madrid-Puerta de Atocha/)
    await expect(fila).not.toContainText(/línea recta/)
    await expect(resultado).toContainText(/Regional \d{5}/)
    // Córdoba carece de paso directo entre las vías ibéricas y la línea de alta velocidad.
    const alternativa = page.getByTestId('sim-alternativa')
    await expect(alternativa).not.toContainText(/hasta Córdoba y línea de alta velocidad Madrid – Sevilla hasta Ciudad Real/)
    await expect(alternativa).toContainText(/602,9 km frente a 64,4 km/)
    await expect(alternativa).not.toContainText('366,9 km')
    // Los rodeos pasan por Cuenca, Granada y el Pasillo Verde.
    await expect(alternativa).toContainText('689,5 km')
    await expect(alternativa).toContainText('764,6 km')
    await expect(alternativa.locator('p.texto:not(.suave)')).toHaveCount(11)
    await expect(alternativa).toContainText('924,1 km')
    await expect(alternativa).toContainText('873,9 km')
    await expect(alternativa).toContainText('874,6 km')
    await expect(alternativa).toContainText('891,5 km')
    await expect(alternativa).toContainText('1.020,2 km')
    await expect(alternativa).toContainText('Mérida por Puertollano hasta Ciudad Real')
    await expect(page.getByTestId('sim-alternativa-omitidas')).toHaveText(/^Existen otros \d+ recorridos más largos, que no se enseñan/)
  })

  test('un cierre entre Urda y Ciudad Real señala el desvío por Manzanares, que usa dos líneas', async ({ page }) => {
    await page.goto('/tramo/lav-madrid-sevilla:urda:ciudad-real/cierre/2026-11-20/08:00-09:00')
    const alternativa = page.getByTestId('sim-alternativa')
    await expect(alternativa).toBeVisible()
    const desvio = alternativa.locator('p.texto').first()
    await expect(desvio).toContainText('Madrid-Puerta de Atocha')
    await expect(desvio).toContainText(/encadena 2 líneas: línea convencional Madrid – Alcázar de San Juan – Córdoba hasta Manzanares y línea convencional Manzanares – Ciudad Real hasta Ciudad Real/)
    await expect(desvio).toContainText(/260,5 km frente a 170,9 km por la línea cerrada, con 64,4 km de vía única/)
    // la convencional entera, de Madrid a Córdoba, sigue apareciendo como antes
    await expect(alternativa.locator('p.texto:not(.suave)')).toHaveCount(11)
    await expect(alternativa).toContainText('688,3 km')
    await expect(alternativa).toContainText('817,0 km')
    await expect(alternativa).toContainText('440,7 km')
    // En Ciudad Real la vía de Manzanares no desemboca en la de alta velocidad.
    await expect(alternativa).not.toContainText('478,3 km')
    await expect(alternativa).not.toContainText('607,0 km')
    await expect(alternativa).toContainText('638,1 km')
    await expect(alternativa).toContainText('638,8 km')
    // Entran también los rodeos por Extremadura con inversión en Huelva. Tres vuelven por San Jerónimo.
    await expect(alternativa).toContainText('761,5 km')
    await expect(alternativa).toContainText('766,9 km')
    await expect(alternativa).toContainText('767,6 km')
    await expect(alternativa).toContainText('Huelva')
    await expect(alternativa.locator('p.texto').nth(1)).toContainText(/existe otra línea: línea convencional Madrid – Alcázar de San Juan – Córdoba, por Aranjuez/)
    // la vuelta por Granada hasta la bifurcación de Málaga (698 km frente a 358) y las tres que salen de
    // Torrejón de Velasco por Cuenca y Albacete existen, pero no se listan
    await expect(alternativa).not.toContainText('Granada')
    await expect(page.getByTestId('sim-alternativa-omitidas')).toHaveText(/^Existen otros \d+ recorridos más largos, que no se enseñan: dan un rodeo de más del doble/)
  })

  test('el cierre nocturno incluye el AVE 02061 que sale al día siguiente', async ({ page }) => {
    await page.goto('/tramo/lav-madrid-sevilla:ciudad-real:puertollano/cierre/2026-11-19/23:00-08:00')
    const resultado = page.getByTestId('sim-resultado')
    const tren = resultado.locator('li', { hasText: 'AVE 02061' }).filter({ hasText: 'sale el día siguiente' })
    await expect(tren).toHaveCount(1)
    await expect(tren).toContainText('07:31–07:43')
    await expect(resultado).toContainText('08:00 del día siguiente')
  })

  test('una ventana sin trenes devuelve cero afectados', async ({ page }) => {
    await page.goto('/tramo/lav-madrid-sevilla:ciudad-real:puertollano')
    await page.getByTestId('boton-simular').click()
    await expect(page.getByTestId('panel-simulacion')).toBeVisible()
    await page.getByTestId('sim-fecha').fill('2026-12-11')
    await page.getByTestId('sim-inicio').fill('02:00')
    await page.getByTestId('sim-fin').fill('04:00')
    await page.getByTestId('sim-calcular').click()
    const resultado = page.getByTestId('sim-resultado')
    await expect(resultado).toContainText(/^0 trenes afectados de 130 considerados/)
    await expect(resultado.getByTestId('horario-parcial')).toHaveCount(0)
  })

  const cierre = '/tramo/lav-madrid-sevilla:ciudad-real:puertollano/cierre/'

  for (const fecha of ['2026-12-13', '2026-12-14']) {
    test(`el cierre del ${fecha} entre dos ediciones de Ouigo conserva el aviso de horario parcial`, async ({ page }) => {
      await page.goto(cierre + fecha + '/02:00-04:00')
      const resultado = page.getByTestId('sim-resultado')
      const aviso = resultado.getByTestId('horario-parcial')
      await expect(aviso).toContainText('Horario no disponible para Ouigo España')
      await expect(aviso).toContainText('Horario parcial de Renfe Viajeros')
      await expect(resultado).toContainText('Los horarios disponibles no permiten determinar cuántos trenes se verían afectados en total.')
      await expect(resultado).toContainText('De los 28 trenes considerados, ninguno figura como afectado por el cierre')
      await expect(resultado).not.toContainText('0 trenes afectados')
    })
  }

  for (const [fecha, trenes] of [
    ['2026-12-18', 124],
    ['2026-12-21', 123],
    [cobertura.reference_date, 124],
    ['2027-01-15', 125],
  ] as const) {
    test(`el cierre del ${fecha} con los tres horarios completos distingue cero afectados de un dato ausente`, async ({ page }) => {
      expect(cobertura.reference_date).toBe('2026-12-28')
      await page.goto(cierre + fecha + '/02:00-04:00')
      const resultado = page.getByTestId('sim-resultado')
      await expect(resultado).toContainText(`0 trenes afectados de ${trenes} considerados`)
      await expect(resultado.getByTestId('horario-parcial')).toHaveCount(0)
    })
  }
})
