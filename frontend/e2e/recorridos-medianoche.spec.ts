import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

import { minutosEntre, trenesDirectos } from '../src/app/recorridos.ts'
import type { NodeCall, NodeServicesOut } from '../src/data/types.ts'
import { cobertura } from './instantanea.ts'

function parada(id: string, hora: string): NodeCall {
  return {
    service_id: id, train_number: id, arrival: hora, departure: hora,
    product: 'Regional', origin_name: null, destination_name: null,
  }
}

test('la marca del día siguiente también cuenta al restar y ordenar las horas', () => {
  expect(minutosEntre('22:51', '00:01 (+1)')).toBe(70)
  expect(minutosEntre('00:01 (+1)', '00:06 (+1)')).toBe(5)
  expect(minutosEntre('00:01 (+1)', '22:51')).toBe(-70)
  expect(minutosEntre('22:51', '00:01')).toBeLessThan(0)
  const a = [parada('1', '00:04 (+1)'), parada('2', '22:51'), parada('3', '23:40'), parada('3', '23:50')]
  const b = [parada('1', '00:20 (+1)'), parada('2', '00:01 (+1)'), parada('3', '00:05 (+1)'), parada('3', '23:58')]
  expect(trenesDirectos(a, b).map((t) => [t.train_number, t.minutes])).toEqual([['2', 70], ['3', 8], ['1', 16]])
  expect(trenesDirectos(b, a)).toEqual([])
  expect(trenesDirectos([{ ...a[1]!, boards: false }], b)).toEqual([])
  expect(trenesDirectos(a, [{ ...b[1]!, alights: false }])).toEqual([])
})

const calders = 'sant-vicenc-de-calders'
const sants = 'barcelona-sants'
const datos = (id: string) =>
  JSON.parse(readFileSync(new URL('../public/data/nodes/' + id + '.json', import.meta.url), 'utf8')) as NodeServicesOut

test('el comparador de Sant Vicenç y Sants coincide en ambos sentidos con la ficha de destinos', async ({ page }) => {
  for (const [from, to] of [[calders, sants], [sants, calders]] as const) {
    const origen = datos(from)
    const destino = datos(to)
    const directos = trenesDirectos(origen.calls, destino.calls)
    const n = origen.destinations?.find((d) => d.node_id === to)?.trains ?? 0
    expect(directos).toHaveLength(n)
    if (cobertura.reference_date === '2026-12-18' || cobertura.reference_date === '2026-12-21') {
      expect(n).toBe(4)
      const ultimo = directos.find((t) => t.train_number === '18096')
      if (from === calders) expect(ultimo).toMatchObject({ departure: '22:51', arrival: '00:01 (+1)', minutes: 70 })
      else expect(ultimo).toBeUndefined()
    }
    if (cobertura.reference_date === '2026-12-28' || cobertura.reference_date === '2027-01-15') {
      const diciembre = cobertura.reference_date === '2026-12-28'
      expect(n).toBe((from === calders ? 37 : 36) + Number(diciembre))
      const ultimo = directos.find((t) => t.train_number === '18096')
      if (from === calders) expect(ultimo).toMatchObject({ departure: '22:50', arrival: '23:37', minutes: 47 })
      else expect(ultimo).toBeUndefined()
    }
    await page.goto('/recorridos/' + from + '/' + to)
    const texto = n === 0 ? /No (hay|constan) trenes directos/ : n === 1 ? 'Hay 1 tren directo' : `Hay ${n} trenes directos`
    await expect(page.getByTestId('recorridos-resumen')).toContainText(texto)
  }
})
