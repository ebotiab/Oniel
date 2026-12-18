import { expect, test, type Page } from '@playwright/test'

import { attributeRows, attributeSources } from '../src/app/segmentAttributes.ts'
import { composeNetwork } from '../src/data/network.ts'
import { cobertura, indice } from './instantanea.ts'

const red = composeNetwork(indice, {})
const fuentesRegistradas = new Set(cobertura.sources.map((fuente) => fuente.id))

const FUENTE = 'adif-declaracion-red-2026-mapas'
const ALTA_VELOCIDAD = 'lav-madrid-sevilla:urda:ciudad-real'
const VIA_UNICA = 'convencional-madrid-alcazar-cordoba:santa-cruz-de-mudela:almuradiel-viso-del-marques'
const MIXTO = 'convencional-madrid-alcazar-cordoba:cinco-casas:manzanares'
const MANZANARES_CIUDAD_REAL = 'manzanares-ciudad-real:manzanares:daimiel'

/** En el móvil la ficha vive en la hoja inferior: hay que ampliarla para verla entera. */
async function abrirDetalle(page: Page, tramo: string) {
  await page.goto(`/tramo/${tramo}`)
  await expect(page.getByTestId('detalle-tramo')).toBeVisible()
  const asa = page.getByRole('button', { name: 'Ampliar el panel' })
  if (await asa.isVisible()) await asa.click()
  await page.getByTestId('mas-detalle').locator('summary').click()
}

test.describe('Señalización: protección del tren, bloqueo y mando de cada tramo', () => {
  test('el ASFA de Extremadura cita el mapa de señalización y distingue el límite de Zafra', async ({ page }) => {
    const casos = [
      ['caceres-valencia-de-alcantara:san-vicente-de-alcantara:valencia-de-alcantara', 'ASFA'],
      ['merida-zafra-los-rosales:zafra-feria:zafra', 'ASFA'],
      ['merida-zafra-los-rosales:zafra:bif-zafra', 'Sin dato publicado'],
    ]
    for (const [id, valor] of casos) {
      await abrirDetalle(page, id)
      await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText(valor)
      const fuente = page.getByTestId('atributos-fuente').locator('p').filter({ hasText: 'Protección del tren' })
      await expect(fuente).toContainText(FUENTE)
      await expect(fuente).toContainText('Declaración sobre la Red 2026')
      await expect(fuente).toContainText('18 de diciembre de 2026')
    }
  })

  test('todos los tramos de la instantánea traen los tres, con la fuente y la fecha', () => {
    // Los tramos compartidos cuentan en cada línea y aparecen una sola vez en la red.
    expect(red.segments).toHaveLength(red.lines.reduce(
      (suma, linea) => suma + linea.segment_count - (linea.shared_segment_ids?.length ?? 0), 0,
    ))
    for (const s of red.segments) {
      for (const clave of ['proteccion_tren', 'bloqueo', 'mando']) {
        expect(fuentesRegistradas.has(s.attributes?.[clave]?.source_id ?? ''), `${clave} de ${s.id}`).toBe(true)
        // la fecha indica cuándo se comprobó la fuente: cada línea, el día en que se cargó, desde el 12 de noviembre de 2026
        expect(s.attributes?.[clave]?.checked_on, `${clave} de ${s.id}`).toMatch(/^\d{4}-\d{2}-\d{2}$/)
        expect((s.attributes?.[clave]?.checked_on ?? '') >= '2026-11-12', `${clave} de ${s.id}`).toBe(true)
      }
      const filas = attributeRows(s, red.lines.find((l) => l.id === s.line_id), 'detalle')
      // cada valor tiene su texto en la ficha: ninguno sale con la clave cruda
      for (const f of filas) expect(f.atributo.formato(f.valor!.value)).not.toMatch(/_|^[a-z]/)
      const conFuente = filas.filter((f) => f.valor?.source_id && !f.atributo.sinCita)
      const citas = attributeSources(filas)
      expect(citas.flatMap((c) => c.etiquetas).sort()).toEqual(conFuente.map((f) => f.atributo.etiqueta).sort())
      for (const cita of citas) {
        const mismas = conFuente.filter((f) => f.valor?.source_id === cita.sourceId && f.valor.checked_on === cita.checkedOn)
        expect(cita.etiquetas).toEqual(mismas.map((f) => f.atributo.etiqueta))
      }
    }
  })

  test('van plegados bajo «Más detalle», con su fuente y la fecha en que se comprobaron', async ({ page }) => {
    await page.goto(`/tramo/${VIA_UNICA}`)
    await expect(page.getByTestId('detalle-tramo')).toBeVisible()
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toBeHidden()
    await abrirDetalle(page, VIA_UNICA)
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ASFA')
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('Automático de vía única')
    await expect(page.getByTestId('tramo-atributo-mando')).toHaveText('Control de tráfico centralizado')
    const fuente = page.getByTestId('atributos-fuente')
    await expect(fuente).toContainText(/Protección del tren, bloqueo y mando: Adif Alta Velocidad; Adif, comprobado el 12 de noviembre de 2026/)
    await expect(fuente).toContainText('Declaración sobre la Red 2026')
    await expect(fuente).toContainText(FUENTE)
  })

  test('la alta velocidad dice su sistema y su bloqueo, y que el mando no está publicado', async ({ page }) => {
    await abrirDetalle(page, ALTA_VELOCIDAD)
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('LZB y ASFA')
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('De control automático')
    await expect(page.getByTestId('tramo-atributo-mando')).toHaveText('Sin dato publicado')
  })

  test('las líneas de alta velocidad de Córdoba a Granada dicen su ERTMS, con el ASFA de respaldo', async ({ page }) => {
    await abrirDetalle(page, 'lav-cordoba-malaga:bif-malaga:la-marota')
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ERTMS de niveles 1 y 2 y ASFA')
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('De control automático')
    await abrirDetalle(page, 'lav-antequera-granada:bif-riofrio:loja')
    await expect(page.getByTestId('tramo-atributo-proteccion_tren')).toHaveText('ERTMS de nivel 2 y ASFA')
    await expect(page.getByTestId('tramo-atributo-mando')).toHaveText('Sin dato publicado')
  })

  test('el tramo que cambia de bloqueo donde no hay nodo lo dice, y Manzanares – Ciudad Real es de vía única', async ({ page }) => {
    await abrirDetalle(page, MIXTO)
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('Automático: banalizado en una parte y de vía doble en otra')
    await abrirDetalle(page, MANZANARES_CIUDAD_REAL)
    await expect(page.getByTestId('tramo-atributo-bloqueo')).toHaveText('Automático de vía única')
    await expect(page.getByTestId('tramo-atributo-mando')).toHaveText('Control de tráfico centralizado')
  })

  test('cada término abre su nota y lleva a su entrada del glosario', async ({ page }) => {
    await abrirDetalle(page, ALTA_VELOCIDAD)
    const ficha = page.getByTestId('detalle-tramo')
    await ficha.getByRole('button', { name: 'LZB y ASFA' }).click()
    const nota = page.getByTestId('termino-nota').filter({ visible: true })
    await expect(nota).toContainText('LZB')
    await expect(nota).toContainText('Supervisa de forma continua la velocidad')
    await page.keyboard.press('Escape')
    await ficha.getByRole('button', { name: 'Bloqueo', exact: true }).click()
    await expect(nota).toContainText('solo haya un tren a la vez')
    await page.keyboard.press('Escape')
    await ficha.getByRole('button', { name: 'De control automático' }).click()
    await expect(nota).toContainText('Bloqueo de control automático')
    await nota.getByRole('link', { name: 'Ver en el glosario' }).click()
    await expect(page).toHaveURL(/\/glosario\/bloqueo-de-control-automatico$/)
    await expect(page.getByTestId('pagina-glosario')).toContainText('Bloqueo de control automático')
    // los términos nuevos están en la página, cada uno con su ruta
    for (const id of ['asfa', 'lzb', 'ertms', 'bloqueo-automatico', 'control-de-trafico-centralizado', 'puesto-de-mando', 'proteccion-del-tren']) {
      await page.goto(`/glosario/${id}`)
      await expect(page.getByTestId(`glosario-${id}`)).toHaveAttribute('aria-current', 'true')
    }
  })
})
