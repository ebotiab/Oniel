import { expect, test } from '@playwright/test'
import type { NodeServicesOut, SegmentServicesOut } from '../src/data/types.ts'

const monzon = 'miraflores-tardienta-lleida'
const huesca = 'lav-zaragoza-huesca'
const monegros = monzon + ':tardienta:granen'
const almacelles = monzon + ':binefar:almacelles'
const mixta = huesca + ':tardienta:bif-hoya-de-huesca'

test('los regionales de Lleida y Huesca comparten la ruta por Portillo y se separan en Tardienta', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-12-18T10:00:00+01:00'))
  await page.goto('/linea/' + monzon)
  await expect(page.getByRole('heading', { name: 'Línea convencional Zaragoza-Miraflores – Tardienta – Lleida' })).toBeVisible()
  const esquema = page.getByTestId('esquema')
  await expect(esquema).toContainText('Sariñena')
  await expect(esquema).toContainText('Monzón')
  await expect(page.getByTestId('esquema-tramo-15')).toBeAttached()
  await page.goto('/tramo/' + monegros)
  const lista = page.getByTestId('lista-servicios')
  await expect(lista.locator('li')).toHaveCount(6)
  await expect(lista).toContainText('15650')
  await page.goto('/tramo/' + almacelles)
  await expect(lista.locator('li')).toHaveCount(4)
  await expect(lista).not.toContainText('15650')
  await page.goto('/recorridos/zaragoza-delicias/huesca')
  const rutas = page.getByTestId('recorrido')
  await expect(rutas).toHaveCount(2)
  await expect(rutas.filter({ hasText: 'Zaragoza-Portillo' })).toHaveCount(1)
  await expect(rutas.filter({ hasText: 'Tardienta' })).toHaveCount(2)
})

test('los regionales de Binéfar cambian de destino y las lagunas de enero no afectan a la vía mixta @api', async ({ request, page }) => {
  test.skip(Boolean(process.env.ONIEL_E2E_STATIC), 'Compara el calendario de seis fechas en la API.')
  for (const [date, comun, porMonzon, aLleida, porHuesca] of [
    ['2026-12-18',18,6,4,16], ['2026-12-19',14,4,2,14], ['2026-12-20',14,4,4,14],
    ['2026-12-24',16,5,3,13], ['2027-01-06',16,6,6,14], ['2027-01-07',16,4,2,16],
  ] as const) {
    const parcial = date === '2027-01-07'
    const pasos = async (id: string) => {
      const r = await request.get('/api/segments/' + id + '/services', {params: {date}})
      expect(r.ok()).toBeTruthy()
      const tramo = await r.json() as SegmentServicesOut
      expect(tramo.partial_operator_ids ?? []).toEqual(parcial && id.startsWith(monzon + ':') ? ['renfe'] : [])
      return tramo.passes.map(p => p.service.train_number).sort()
    }
    const zaragoza = await pasos(monzon + ':almudevar:tardienta')
    const granen = await pasos(monegros)
    const lleida = await pasos(almacelles)
    const ave = await pasos(huesca + ':bif-huesca:tardienta')
    const todos = await pasos(mixta)
    expect([zaragoza.length, granen.length, lleida.length, todos.length]).toEqual([comun,porMonzon,aLleida,porHuesca])
    expect(todos).toEqual([...ave, ...zaragoza.filter(n => !granen.includes(n))].sort())
    expect(lleida.filter(n => !granen.includes(n))).toEqual([])
    if (date === '2026-12-19') expect(granen.filter(n => !lleida.includes(n))).toEqual(['15657','17052'])
    if (date === '2026-12-20') expect(lleida).toContain('15657')
    for (const id of ['sarinena', 'tardienta', 'huesca']) {
      const r = await request.get('/api/nodes/' + id + '/services', {params: {date}})
      expect(r.ok()).toBeTruthy()
      const s = await r.json() as NodeServicesOut
      expect(s.partial_operator_ids ?? []).toEqual(parcial && id !== 'huesca' ? ['renfe'] : [])
      if (id === 'sarinena') expect(s.calls.map(c=>c.train_number).sort()).toEqual(granen)
    }
  }
  await page.goto('/tramo/' + monegros + '/cierre/2027-01-07/06:30-07:30')
  const simu=page.getByTestId('sim-resultado')
  await expect(simu).toContainText('15650')
  await expect(simu.getByTestId('horario-parcial')).toContainText('Renfe Viajeros')
})
