import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { composeNetwork } from '../src/data/network.ts'
import type { NetworkIndexOut, NodeServicesOut, Route, SegmentServicesOut } from '../src/data/types.ts'
import { buildGraph, findRoutes } from '../src/routing/graph.ts'
import { scenarioFromCode } from '../src/routing/scenario.ts'

const enlace = 'enlace-conxo:bif-conxo:bif-rio-sar'
const brazos = ['lav-ourense-santiago:bif-conxo:santiago', 'eje-atlantico:santiago:bif-rio-sar']
const diciembre = '2026-12-18'
const enero = '2027-01-15'
const estatico = Boolean(process.env.ONIEL_E2E_STATIC)
const sentidos = [
  { origen: 'ourense', destino: 'vigo-urzaiz', numero: '04515', salida: '13:42', llegada: '15:16', otros: ['04475', '04565', '04975', '00622', '37722'] },
  { origen: 'vigo-urzaiz', destino: 'ourense', numero: '04384', salida: '17:25', llegada: '18:52', otros: ['04464', '04494', '04254', '00621', '37621'] },
]
const horariosPorSantiago: Record<string, string> = {
  '04475': '10:54 → 12:34', '04565': '18:03 → 19:44', '04975': '20:45 → 22:29',
  '00622': '21:01 → 22:57', '37722': '21:01 → 22:57',
  '04464': '05:50 → 07:25', '04494': '09:44 → 11:24', '04254': '13:37 → 15:10',
  '00621': '07:32 → 09:18', '37621': '07:32 → 09:18',
}

for (const { origen, destino, numero, salida, llegada, otros } of sentidos) {
  test(`De ${origen} a ${destino} se ven los seis trenes del día de referencia y el itinerario pendiente`, async ({ page }) => {
    await page.goto(`/recorridos/${origen}/${destino}`)
    const tarjetas = page.getByTestId('recorrido')
    await expect(tarjetas).toHaveCount(3)
    await expect(page.getByTestId('recorridos-resumen')).toContainText('6 trenes directos')
    const pendiente = page.getByTestId('itinerario-pendiente')
    await expect(pendiente).toHaveText(`AVE ${numero} · ${salida} → ${llegada} · itinerario pendiente de confirmar`)
    await expect(tarjetas.first()).toContainText('146,0 km')
    await expect(tarjetas.first()).toContainText('Redondela')
    await expect(tarjetas.first()).toContainText('Arcade')
    await expect(tarjetas.nth(1)).toContainText('Por el enlace de Conxo')
    await expect(tarjetas.nth(1)).toContainText('178,4 km')
    await expect(tarjetas.nth(1)).toContainText('Ningún tren con paso acreditado')
    await expect(tarjetas.nth(2)).toContainText('181,8 km')
    await expect(tarjetas.nth(2).getByTestId('recorrido-inversion')).toContainText('Santiago')
    await expect(tarjetas.nth(2)).toContainText('5 trenes directos')
    for (const n of otros) await expect(tarjetas.nth(2)).toContainText(`${n} · ${horariosPorSantiago[n]}`)
    await expect(tarjetas.nth(2)).not.toContainText(numero)
    await page.goto(`/nodo/${origen}`)
    await expect(page.getByTestId('detalle-nodo').locator('li').filter({ hasText: numero }).filter({ hasText: 'itinerario pendiente de confirmar' })).toHaveCount(1)
  })
}

test('La ficha de la 842 enlaza ambas agujas y distingue un paso sin acreditar', async ({ page }) => {
  await page.goto(`/tramo/${enlace}`)
  const ficha = page.getByTestId('detalle-tramo')
  await expect(ficha.getByTestId('tramo-sin-trenes')).toContainText('Ningún tren tiene un paso acreditado')
  await expect(ficha.getByTestId('lista-servicios').locator('li')).toHaveCount(0)
  await page.goto('/linea/enlace-conxo')
  const esquema = page.getByTestId('esquema')
  for (const [nombre, id] of [['Bif. de Conxo', 'bif-conxo'], ['Bif. Río Sar', 'bif-rio-sar']]) {
    await esquema.getByRole('button', { name: new RegExp(nombre!) }).click()
    await expect(page).toHaveURL(new RegExp('/nodo/' + id + '$'))
    await expect(page.getByTestId('nodo-lineas')).toContainText('Enlace de Conxo')
    await page.goto('/linea/enlace-conxo')
  }
})

test('La API y el visor estático coinciden en ambos sentidos y en cada cierre de Conxo @api', async ({ request }) => {
  test.skip(estatico, 'Necesita la API local.')
  const indice = JSON.parse(readFileSync('public/data/index.json', 'utf8')) as NetworkIndexOut
  const grafo = buildGraph(composeNetwork(indice, {}))
  for (const { origen, destino } of sentidos) {
    for (const tramo of ['', enlace, ...brazos]) {
      const scenario = tramo ? `c~${tramo}` : ''
      const respuesta = await request.get('/api/routes', { params: { from: origen, to: destino, date: diciembre, scenario } })
      expect(respuesta.ok()).toBeTruthy()
      const cuerpo = await respuesta.json() as { routes: (Route & { interruptions: unknown })[]; max_ratio: number }
      expect(cuerpo.max_ratio).toBe(2)
      const local = findRoutes(grafo, origen, destino, scenarioFromCode(scenario))
      expect(cuerpo.routes.map(({ interruptions: _avisos, ...r }) => r)).toEqual(local)
      const porConxo = tramo === enlace ? [] : [178.4, 178.6, 180.3, 180.5]
      const porSantiago = brazos.includes(tramo) ? [] : [181.8, 182, 183.7, 183.9]
      // La vía de O Carballiño se incorpora en A Grandeira antes de la bifurcación.
      // Sin cierre, el límite de doce alternativas corta la última combinación.
      const porCarballino = [
        ...(tramo === enlace ? [] : [219.9, 220.1, 221.7, 221.9]),
        ...(brazos.includes(tramo) ? [] : [223.2, 223.5, 225.1, 225.3]),
      ]
      expect(local.map((r) => r.length_km)).toEqual([146, ...porConxo, ...porSantiago, ...porCarballino].slice(0, 12))
      for (const r of local.slice(1 + porConxo.length + porSantiago.length)) {
        expect(r.line_ids).toContain('conv-ourense-santiago')
        expect(r.node_ids).toContain('o-carballino')
      }
      const mino = local[0]!
      expect(mino.reverse_node_ids).toEqual(origen === 'ourense' ? ['redondela', 'arcade'] : ['arcade', 'redondela'])
      expect(mino.line_ids).toContain('arcade-redondela')
      for (const id of [enlace, ...brazos]) expect(mino.segment_ids).not.toContain(id)
      for (const r of local.slice(1)) {
        const directo = r.segment_ids.includes(enlace)
        expect(r.reverse_node_ids).toEqual(directo ? [] : ['santiago'])
        for (const brazo of brazos) expect(r.segment_ids.includes(brazo)).toBe(!directo)
      }
    }
  }
})

test('Se confirma cada fecha por separado aunque el 04384 conserve su identidad @api', async ({ request }) => {
  test.skip(estatico, 'Contrasta las ediciones de diciembre, enero y el día observado con las fichas publicadas.')
  for (const date of ['2026-11-17', '2026-12-10', '2026-12-11', '2026-12-16', '2026-12-17', diciembre, '2026-12-21', '2026-12-28', enero]) {
    const confirmado = ['2026-11-17', '2026-12-11', '2026-12-16', '2026-12-17', diciembre, '2026-12-21'].includes(date)
    const fichas = await Promise.all([enlace, ...brazos].map(async (id) => {
      const respuesta = await request.get(`/api/segments/${id}/services`, { params: { date } })
      expect(respuesta.ok()).toBeTruthy()
      const ficha = await respuesta.json() as SegmentServicesOut
      if (date === '2026-12-28') expect(ficha.passes).toEqual((JSON.parse(readFileSync(`public/data/segments/${id.replaceAll(':', '--')}.json`, 'utf8')) as SegmentServicesOut).passes)
      return new Set(ficha.passes.map((p) => p.service.id))
    }))
    expect(fichas[0]!.size).toBe(confirmado ? 2 : 0)
    for (const { origen, destino, numero, salida, llegada, otros } of sentidos) {
      const llamadas = await Promise.all([origen, destino].map(async (id) => {
        const respuesta = await request.get(`/api/nodes/${id}/services`, { params: { date } })
        expect(respuesta.ok()).toBeTruthy()
        const ficha = await respuesta.json() as NodeServicesOut
        if (date === '2026-12-28') expect(ficha.calls).toEqual((JSON.parse(readFileSync(`public/data/nodes/${id}.json`, 'utf8')) as NodeServicesOut).calls)
        return ficha.calls
      }))
      const destinos = new Map(llamadas[1]!.filter((c) => c.alights).map((c) => [c.service_id, c.arrival]))
      const directos = llamadas[0]!.filter((c) => c.boards && c.departure && c.departure < (destinos.get(c.service_id) ?? ''))
      expect(directos.map((c) => c.train_number).sort()).toEqual([numero, ...otros].sort())
      for (const c of directos) {
        const candidato = c.train_number === numero
        expect(fichas[0]!.has(c.service_id)).toBe(candidato && confirmado)
        for (const brazo of fichas.slice(1)) expect(brazo.has(c.service_id)).toBe(!candidato)
        if (!candidato) {
          if (date !== '2026-11-17') expect(`${c.departure} → ${destinos.get(c.service_id)}`).toBe(horariosPorSantiago[c.train_number])
          continue
        }
        const viajes: Record<string, string> = {
          '2026-11-17': numero + '12026-11-16',
          '2026-12-10': numero === '04384' ? '0438412026-11-16' : '0451512026-12-09',
          '2026-12-11': numero === '04384' ? '0438412026-11-16' : '0451512026-12-09',
          '2026-12-16': numero + '12026-12-15',
          '2026-12-17': numero + '12026-12-16',
          [diciembre]: numero + '12026-12-17',
          '2026-12-21': numero + '12026-12-18',
          '2026-12-28': numero === '04384' ? '0438412026-12-25' : '0451512026-12-26',
          [enero]: numero === '04384' ? '0438412027-01-01' : '0451512027-01-07',
        }
        const id = viajes[date]!
        expect([c.service_id, c.departure, destinos.get(id)]).toEqual([id, salida, llegada])
        const fuente = date === '2026-12-21' ? 'renfe-conxo-valfiguer-20261222' : 'renfe-conxo-valfiguer-20261220'
        expect(c.itinerary).toEqual({ line_id: 'enlace-conxo', source_id: date === '2026-11-17' ? `renfe-conxo-${numero}` : confirmado ? fuente : null })
        const detalle = await request.get(`/api/services/${id}`, { params: { date } })
        expect((await detalle.json()).itinerary).toEqual(c.itinerary)
      }
    }
  }
})

test('La 842 se confirma por día y sentido entre el 20 y el 22 de diciembre @api', async ({ request }) => {
  test.skip(estatico, 'Hace falta cotejar las tres fechas en la API.')
  for (const [date, numeros] of [['2026-12-20', ['04384']], ['2026-12-21', ['04384', '04515']], ['2026-12-22', ['04384', '04515']]] as const) {
    const params = { date }
    const respuesta = await request.get(`/api/segments/${enlace}/services`, { params })
    expect(respuesta.ok()).toBeTruthy()
    const { passes } = await respuesta.json() as SegmentServicesOut
    expect(passes.map(p => p.service.train_number).sort()).toEqual(numeros)
    for (const { service, enter, exit } of passes) {
      const fuente = date === '2026-12-22' ? `renfe-conxo-${service.train_number}-20261222` : 'renfe-conxo-valfiguer-20261222'
      expect(service.itinerary).toEqual({ line_id: 'enlace-conxo', source_id: fuente })
      const [salida, llegada] = service.train_number === '04384' ? ['18:00', '18:52'] : ['13:42', '14:39']
      expect(enter !== null && exit !== null && salida! < enter && enter <= exit && exit < llegada!).toBe(true)
    }
    const nodo = await request.get('/api/nodes/ourense/services', { params })
    expect(nodo.ok()).toBeTruthy()
    const { calls } = await nodo.json() as NodeServicesOut
    expect(calls.filter(c => c.train_number === '04515')).toHaveLength(date === '2026-12-20' ? 0 : 1)
  }
})

test('El cierre de la 842 no añade el 04515 el domingo 20 @api', async ({ page }) => {
  test.skip(estatico, 'La simulación necesita la API.')
  const panel = page.getByTestId('sim-resultado')
  for (const date of ['2026-12-20', '2026-12-21', '2026-12-22']) {
    await page.goto(`/tramo/${enlace}/cierre/${date}/13:30-19:00`)
    await expect(panel).toContainText('AVE 04384')
    if (date === '2026-12-20') await expect(panel).not.toContainText('AVE 04515')
    else await expect(panel).toContainText('AVE 04515')
    await expect(panel.getByTestId('horario-parcial')).toHaveCount(0)
  }
})

test('El cierre distingue el día observado del día sin horario suficiente @api', async ({ page }) => {
  test.skip(estatico, 'La simulación necesita la API.')
  const panel = page.getByTestId('sim-resultado')
  await page.goto(`/tramo/${enlace}/cierre/2026-12-11/13:30-19:00`)
  for (const { numero } of sentidos) await expect(panel).toContainText(`AVE ${numero}`)
  await expect(panel.getByTestId('horario-parcial')).toHaveCount(0)

  await page.goto(`/tramo/${enlace}/cierre/2026-12-14/13:30-19:00`)
  await expect(panel.getByTestId('horario-parcial')).toContainText('Horario parcial de Renfe Viajeros')
  await expect(panel).toContainText('no permiten determinar cuántos trenes')
  await expect(panel).not.toContainText('0 trenes afectados')
})
