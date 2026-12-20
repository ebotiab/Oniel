import { readFileSync } from 'node:fs'

import { expect, test } from '@playwright/test'

import { ANNOTATION_LAYERS, CAPAS_CON_TRAZO, annotationLayer, capasDe, trazoDe } from '../src/app/annotationLayers.ts'
import { activeAnnotations, activeInterruptions, bySegment, isActive, isInterruption } from '../src/app/annotations.ts'
import { composeNetwork } from '../src/data/network.ts'
import type { AnnotationOut, NetworkIndexOut } from '../src/data/types.ts'

// Las anotaciones de red sin navegador: qué trae la instantánea, cómo se leen las de una API
// anterior y qué dice el registro de capas. Lo que se ve está en interrupciones.spec.ts.

const leer = <T>(ruta: string) => JSON.parse(readFileSync(new URL(ruta, import.meta.url), 'utf-8')) as T
const indice = leer<NetworkIndexOut>('../public/data/index.json')
const red = composeNetwork(indice, {})
const HOY = '2026-11-10'

test.describe('Anotaciones de red: datos y registro de capas', () => {
  test('el índice conserva las interrupciones sin duplicarlas y el visor las lee completas', () => {
    expect(indice.annotations!.length).toBeGreaterThanOrEqual(2)
    expect(indice.interruptions).toBeUndefined()
    const cortes = indice.annotations!.filter((a) => a.kind === 'interrupcion')
    expect(cortes.map((a) => a.id)).toContain('les-borges-la-plana-2026-07-28')
    const completos = red.annotations.filter((a) => a.kind === 'interrupcion')
    for (const corte of cortes) expect(Object.values(corte)).not.toContain(null)
    for (const a of indice.annotations!) {
      expect(a.segment_ids.every(Number.isInteger)).toBe(true)
      const tramos = a.segment_ids.map((i) => indice.segment_features.features[Number(i)].id)
      expect(red.annotations.find((n) => n.id === a.id)!.segment_ids).toEqual(tramos)
    }
    const fuentes = new Map(cortes.flatMap((corte) => corte.sources.flatMap((s) =>
      typeof s === 'string' || Array.isArray(s) ? [] : [[s.id, s] as const])))
    expect(cortes.some((corte) => corte.sources.some((s) => typeof s === 'string'))).toBe(true)
    expect(() => composeNetwork({ ...indice, annotations: [{ ...cortes[0]!, sources: ['fuente-futura'] }] }, {})).toThrow('Fuente desconocida')
    expect(completos).toEqual(cortes.map((corte) => ({
      line_id: null, from_node_id: null, to_node_id: null, from_name: null, to_name: null,
      km_from: null, km_to: null, node_id: null, node_name: null, geometry: null,
      start_date: null, expected_end_date: null, expected_end_text: null, ended_on: null,
      title: null, reason: null, note: null, schedule_note: null,
      ...corte,
      sources: corte.sources.map((s) => typeof s === 'string' ? fuentes.get(s) : s),
      segment_ids: corte.segment_ids.map((i) => indice.segment_features.features[Number(i)].id),
    })))
    const anteriores = composeNetwork({ ...indice, annotations: completos }, {})
    expect(anteriores.annotations).toEqual(completos)
    for (const a of indice.annotations!) {
      expect(a.status, a.id).toBeTruthy()
      expect(a.sources.length, a.id).toBeGreaterThan(0)
      expect(a.checked_on, a.id).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    }
  })

  test('una posición fuera del índice no puede pasar por un tramo válido', () => {
    const corte = indice.annotations!.find((a) => a.kind === 'interrupcion')!
    for (const i of [-1, 0.5, indice.segment_features.features.length]) {
      const annotations = [{ ...corte, segment_ids: [i] }]
      expect(() => composeNetwork({ ...indice, annotations }, {})).toThrow(/Tramo desconocido/)
    }
  })

  test('los proyectos conservan fechas y geometrías al reponer los nulos del índice', () => {
    const proyectos = indice.annotations!.filter((a) => a.kind === 'proyecto')
    expect(proyectos.length).toBeGreaterThan(0)
    for (const p of proyectos) {
      expect(p).not.toHaveProperty('schedule_note')
      const ficha = red.annotations.find((a) => a.id === p.id)!
      expect(ficha.schedule_note).toBeNull()
      expect(ficha.geometry).toEqual(p.geometry ?? null)
      expect(ficha.expected_end_date).toEqual(p.expected_end_date ?? null)
      // La comparación incluye todos los campos al volver a compactar las filas.
      const fuentes = ficha.sources.map(({ id, name, publisher, url }) => [id, name, publisher, url])
      const hitos = ficha.milestones!.map(({ date, text, source_id }) => [date, text, source_id])
      const tramos = ficha.segment_ids.map((id) => indice.segment_features.features.findIndex((f) => f.id === id))
      const compacto = { ...ficha, segment_ids: tramos, sources: fuentes, milestones: hitos }
      expect(Object.fromEntries(Object.entries(compacto).filter(([, v]) => v !== null))).toEqual(p)
      // El índice de la API sigue enviando objetos y debe dar exactamente la misma ficha.
      const indiceApi = { ...indice, annotations: [ficha] }
      expect(composeNetwork(indiceApi, {}).annotations).toEqual([ficha])
    }
  })

  test('cada tipo que trae la instantánea tiene su capa en el registro', () => {
    for (const a of red.annotations) expect(annotationLayer(a.kind), a.kind).toBeDefined()
    // sin tipos repetidos ni propiedades de trazo repetidas: cada capa marca sus tramos con la suya
    expect(new Set(ANNOTATION_LAYERS.map((l) => l.kind)).size).toBe(ANNOTATION_LAYERS.length)
    expect(new Set(CAPAS_CON_TRAZO.map((c) => c.propiedad)).size).toBe(CAPAS_CON_TRAZO.length)
  })

  test('un índice de una API anterior, que solo trae interruptions, se lee igual', () => {
    const interrupciones = red.annotations.filter(isInterruption)
    const anterior: NetworkIndexOut = { ...indice, annotations: undefined, interruptions: interrupciones }
    const leida = composeNetwork(anterior, {})
    // El formato anterior deducía el estado de la fecha de fin.
    expect(leida.annotations).toEqual(interrupciones.map((a) => ({
      ...a, status: a.ended_on ? 'terminada' : 'vigente',
    })))
    expect(activeInterruptions(leida, HOY)).toEqual(activeInterruptions(red, HOY))
  })

  test('una anotación sin fecha de inicio está vigente hasta que termina', () => {
    const base = red.annotations[0]!
    const sinInicio: AnnotationOut = { ...base, start_date: null, ended_on: '2026-03-08' }
    expect(isActive(sinInicio, '2020-01-01')).toBe(true)
    expect(isActive(sinInicio, '2026-03-08')).toBe(false)
  })

  test('un tipo sin capa se sirve pero no cambia el dibujo ni la leyenda', () => {
    const base = activeAnnotations(red, HOY)[0]!
    const otra: AnnotationOut = { ...base, id: 'otra', kind: 'tipo-sin-capa' }
    expect(capasDe([otra])).toEqual([])
    expect(trazoDe([otra])).toBeNull()
    // junto a una interrupción, manda la capa que sí tiene trazo
    const tramo = base.segment_ids[0]!
    const marcas = bySegment([otra, base])
    expect(marcas.get(tramo)!.map((a) => a.id)).toEqual(['otra', base.id])
    expect(trazoDe(marcas.get(tramo))?.propiedad).toBe('interrumpido')
    expect(capasDe(marcas.get(tramo)).map((l) => l.kind)).toEqual(['interrupcion'])
  })

  test('la capa de las interrupciones dice las fechas como antes', () => {
    const ficha = annotationLayer('interrupcion')!.ficha
    const obras = red.annotations.find((a) => a.id === 'convencional-obras-autopista-ferroviaria-2026-09-06')!
    expect(ficha.fechas(obras)).toBe('Desde el 6 de septiembre de 2026. Reanudación prevista: otoño de 2027.')
    expect(ficha.fechas({ ...obras, expected_end_text: null })).toBe('Desde el 6 de septiembre de 2026. Sin fecha prevista de reanudación.')
    expect(ficha.fechas({ ...obras, ended_on: '2027-10-01' })).toBe('Desde el 6 de septiembre de 2026. La circulación se reanudó el 1 de octubre de 2027.')
  })
})
