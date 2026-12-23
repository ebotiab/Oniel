import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut, NodeServicesOut, Route, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'
import { cobertura, referenciaBreve } from './instantanea.ts'

const perales = 'enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes'
const atocha = 'madrid-puerta-de-atocha'
const brazos = ['lav-madrid-barcelona:madrid-puerta-de-atocha:bif-vallecas-av', 'lav-madrid-sevilla:madrid-puerta-de-atocha:bif-los-gavilanes']
const este = 'lav-madrid-barcelona:bif-vallecas-av:guadalajara-yebes'
const sur = 'lav-madrid-sevilla:bif-los-gavilanes:bif-torrejon-de-velasco'
const sentidos = [
  { origen: 'barcelona-sants', destino: 'sevilla-santa-justa', ave: ['03940', '03942'], iryo: ['06010', '06016'], ouigo: '6412', antes: ['06012', '06014', '6410'] },
  { origen: 'sevilla-santa-justa', destino: 'barcelona-sants', ave: ['03941', '03943'], iryo: ['06013', '06017'], ouigo: '6415', antes: ['06011', '06015', '6415'] },
]
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const referencia = cobertura.reference_date!
// El Ouigo de Sevilla a Barcelona no circula los lunes, como el de referencia; el de Barcelona a Sevilla sí.
const circulaOuigo = (n: string, dia: string) => dia !== '2026-12-13' && !(n === '6415' && new Date(dia).getUTCDay() === 1)

for (const { origen, destino, ave, iryo, ouigo } of sentidos) {
  const porAtocha = circulaOuigo(ouigo, referencia) ? [...iryo, ouigo] : iryo
  test(`De ${origen} a ${destino} dos AVE evitan Atocha y los de Iryo y Ouigo invierten la marcha en ella`, async ({ page }) => {
    await page.goto(`/recorridos/${origen}/${destino}`)
    await expect(page.getByTestId('recorridos-resumen')).toContainText(`${ave.length + porAtocha.length} trenes directos`)
    const rutas = page.getByTestId('recorrido')
    const curva = rutas.first()
    const porMadrid = rutas.filter({ has: page.getByTestId('recorrido-inversion').filter({ hasText: 'Atocha' }) })
    await expect(porMadrid).toHaveCount(1)
    // El rodeo por los dos cambiadores aragoneses también toma Perales.
    // Con la 200 cortada no se le pueden atribuir los directos de la 050.
    const porJalon = rutas.nth(1)
    await expect(porJalon).toContainText(/1\.?077,3 km/)
    await expect(porJalon).toContainText('Sin circulación')
    await expect(porJalon.getByTestId('recorrido-trenes')).toContainText(`Ningún tren directo en el horario del ${referenciaBreve}.`)
    await expect(curva).toContainText('Por el enlace de Perales del Río')
    await expect(curva).toContainText(/1\.?070,2 km/)
    await expect(porMadrid).toContainText(/1\.?090,5 km/)
    await expect(porMadrid.getByTestId('recorrido-inversion')).toContainText('Atocha')
    await expect(curva.getByTestId('recorrido-inversion')).toHaveCount(0)
    for (const [tarjeta, numeros] of [[curva, ave], [porMadrid, porAtocha]] as const) {
      await expect(tarjeta.getByTestId('recorrido-trenes')).toContainText(`${numeros.length} trenes directos`)
      for (const n of numeros) {
        await expect(tarjeta.locator('li').filter({ hasText: n })).toHaveCount(1)
        await expect(rutas.locator('li').filter({ hasText: n })).toHaveCount(1)
      }
    }
    await expect(page.getByTestId('recorridos-trenes-fuera')).toHaveCount(0)
  })
}

test('La ficha de la 068 separa dos trenes que comparten hora de salida', async ({ page }) => {
  await page.goto('/tramo/' + perales)
  const ficha = page.getByTestId('detalle-tramo')
  await expect(ficha).toContainText('160 km/h')
  const pasos = ficha.getByTestId('trenes-renfe').locator('li')
  await expect(pasos).toHaveCount(8)
  for (const n of ['03940', '03990']) await expect(pasos.filter({ hasText: n }).locator('.hora')).toHaveText('11:49')
})

test('La API y el cliente respetan por separado los dos accesos de Atocha y el enlace @api', async ({ request }) => {
  test.skip(estatico, 'Requiere la API local.')
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const { origen, destino } of sentidos) {
    for (const tramo of ['', perales, ...brazos]) {
      const scenario = tramo ? `c~${tramo}` : ''
      const params = { from: origen, to: destino, date: referencia, scenario }
      const respuesta = await request.get('/api/routes', { params })
      expect(respuesta.ok()).toBeTruthy()
      const cuerpo = await respuesta.json() as { routes: (Route & { interruptions: unknown })[] }
      const local = findRoutes(grafo, origen, destino, scenarioFromCode(scenario))
      expect(cuerpo.routes.map(({ interruptions: _avisos, ...r }) => r)).toEqual(local)
      expect(local[0]!.length_km).toBe(tramo === perales ? 1090.4 : 1070.2)
      expect(local[0]!.reverse_node_ids).toEqual(tramo === perales ? [atocha] : [])
      if (tramo) for (const r of local) expect(r.segment_ids).not.toContain(tramo)
    }
  }
})

test('El paso estimado enlaza las dos líneas sin paradas en las agujas ni duplicados @api', async ({ request }) => {
  test.skip(estatico, 'Contrasta la instantánea de diciembre y las ediciones de enero.')
  for (const date of ['2026-12-11', '2026-12-13', '2026-12-17', '2026-12-18', '2026-12-21', referencia, '2027-01-15']) {
    const acceso = async (id: string) => {
      const r = await request.get(`/api/segments/${id}/services`, { params: { date } })
      expect(r.ok()).toBeTruthy()
      const ficha = await r.json() as SegmentServicesOut
      if (date === referencia) expect(ficha.passes).toEqual((JSON.parse(readFileSync(`public/data/segments/${id.replaceAll(':', '--')}.json`, 'utf8')) as SegmentServicesOut).passes)
      return ficha
    }
    const [curva, zaragoza, andalucia, ...entradas] = await Promise.all([perales, este, sur, ...brazos].map(acceso))
    const horarioParcial = date === '2026-12-13'
    if (horarioParcial) expect(curva!.partial_operator_ids).toContain('renfe')
    const numeros = ['03932', '03933', '03940', '03941', '03942', '03943', '03990', '03991']
    expect(curva!.passes.map((p) => p.service.train_number).sort()).toEqual(horarioParcial ? [] : numeros)
    const directos = new Set(curva!.passes.map((p) => p.service.id))
    expect(directos.size).toBe(curva!.passes.length)
    for (const p of curva!.passes) {
      expect(p.kind).toBe('estimado')
      const [a, b] = p.km_increasing ? [zaragoza!, andalucia!] : [andalucia!, zaragoza!]
      expect(a.passes.find((x) => x.service.id === p.service.id)?.exit).toBe(p.enter)
      expect(b.passes.find((x) => x.service.id === p.service.id)?.enter).toBe(p.exit)
      for (const tramo of entradas) expect(tramo.passes.some((x) => x.service.id === p.service.id)).toBe(false)
    }
    const parada = async (id: string) => {
      const r = await request.get(`/api/nodes/${id}/services`, { params: { date } })
      expect(r.ok()).toBeTruthy()
      const ficha = await r.json() as NodeServicesOut
      if (date === referencia) expect(ficha.calls).toEqual((JSON.parse(readFileSync(`public/data/nodes/${id}.json`, 'utf8')) as NodeServicesOut).calls)
      return ficha.calls
    }
    for (const id of ['bif-vallecas-av', 'bif-los-gavilanes']) expect(await parada(id)).toEqual([])
    const madrid = new Set((await parada(atocha)).map((p) => p.service_id))
    for (const { origen, destino, ave, iryo, ouigo, antes } of sentidos) {
      const llegadas = new Map((await parada(destino)).filter((p) => p.alights).map((p) => [p.service_id, p.arrival]))
      const trenes = (await parada(origen)).filter((p) => p.boards && p.departure && p.departure < (llegadas.get(p.service_id) ?? ''))
      const otros = date === '2026-12-11' ? antes : circulaOuigo(ouigo, date) ? [...iryo, ouigo] : iryo
      expect(trenes.map((p) => p.train_number).sort()).toEqual([...(horarioParcial ? [] : ave), ...otros].sort())
      for (const t of trenes) {
        const sinParada = ave.includes(t.train_number)
        expect(directos.has(t.service_id)).toBe(sinParada)
        expect(madrid.has(t.service_id)).toBe(!sinParada)
        for (const tramo of entradas) expect(tramo.passes.some((x) => x.service.id === t.service_id)).toBe(!sinParada)
      }
    }
  }
})
