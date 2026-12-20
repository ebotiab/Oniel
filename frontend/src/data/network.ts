// Compone la red que usa el visor a partir del índice y de las líneas ya cargadas. Del índice
// salen todas las líneas, nodos y tramos (el grafo entero, para buscar, enlazar y calcular
// recorridos); de cada línea cargada, los textos de sus nodos y la geometría completa.

import type { AnnotationOut, Feature, LineDetailOut, NetworkIndexOut, NetworkOut, NodeOut } from './types.ts'

export type LineDetails = Readonly<Record<string, LineDetailOut | null>>

/**
 * Las anotaciones del índice. Una API anterior a ellas solo trae `interruptions`: se leen como
 * anotaciones de ese tipo, para que el visor nuevo funcione mientras la API se actualiza.
 */
function annotationsOf(index: NetworkIndexOut): AnnotationOut[] {
  const sources = new Map<string, AnnotationOut['sources'][number]>()
  if (index.annotations) return index.annotations.map((a) => ({
    line_id: null, from_node_id: null, to_node_id: null, from_name: null, to_name: null,
    km_from: null, km_to: null, node_id: null, node_name: null, geometry: null,
    start_date: null, expected_end_date: null, expected_end_text: null, ended_on: null,
    title: null, reason: null, note: null, schedule_note: null,
    ...a,
    segment_ids: a.segment_ids.map((id) => {
      if (typeof id === 'string') return id
      const feature = index.segment_features.features[id]
      if (!feature) throw new Error(`Tramo desconocido en la anotación ${a.id}: ${id}`)
      return feature.id
    }),
    sources: a.sources.map((s) => {
      if (typeof s === 'string') {
        const source = sources.get(s)
        if (!source) throw new Error(`Fuente desconocida en la interrupción ${a.id}: ${s}`)
        return source
      }
      if (Array.isArray(s)) return { id: s[0], name: s[1], publisher: s[2], url: s[3] }
      if (a.kind === 'interrupcion') sources.set(s.id, s)
      return s
    }),
    milestones: a.milestones?.map((m) => Array.isArray(m)
      ? { date: m[0], text: m[1], source_id: m[2] }
      : m),
  }))
  return (index.interruptions ?? []).map((i) => ({
    ...i,
    kind: 'interrupcion',
    status: i.ended_on ? 'terminada' : 'vigente',
    node_id: null,
    node_name: null,
    geometry: null,
    title: null,
  }))
}

export function composeNetwork(index: NetworkIndexOut, details: LineDetails): NetworkOut {
  const loaded = Object.values(details).filter((d) => d !== null)
  // Un nodo común a varias líneas tiene los mismos textos en todas: basta con que una esté cargada.
  const full = new Map<string, NodeOut>()
  const geometry = new Map<string, GeoJSON.Geometry>()
  for (const d of loaded) {
    for (const n of d.nodes) full.set(n.id, n)
    for (const f of d.segment_features.features) geometry.set(f.id, f.geometry)
  }
  const nodes: NodeOut[] = index.nodes.map((n) => {
    const known = full.get(n.id)
    return {
      ...n,
      adif_code: n.adif_code ?? null,
      reference_pk_km: n.reference_pk_km ?? null,
      description: known?.description ?? null,
      details: known?.details ?? {},
    }
  })
  // Un nodo compartido aparece una vez por línea en `nodes` pero una sola vez en el mapa.
  const nodeFeatures: Feature[] = []
  const seen = new Set<string>()
  for (const n of index.nodes) {
    if (seen.has(n.id)) continue
    seen.add(n.id)
    const { id, ...properties } = n
    nodeFeatures.push({
      type: 'Feature',
      id,
      geometry: { type: 'Point', coordinates: [n.lon, n.lat] },
      properties: { ...properties, line_ids: index.nodes.filter((m) => m.id === id).map((m) => m.line_id) },
    })
  }
  return {
    lines: index.lines,
    nodes,
    segments: index.segment_features.features.map((f) => ({ id: f.id, ...f.properties })),
    connections: index.connections,
    // Mismo orden que el índice, con cualquier origen: el mapa numera los tramos por su posición.
    segment_features: {
      type: 'FeatureCollection',
      features: index.segment_features.features.map((f) => ({ ...f, geometry: geometry.get(f.id) ?? f.geometry })),
    },
    node_features: { type: 'FeatureCollection', features: nodeFeatures },
    connection_features: index.connection_features,
    annotations: annotationsOf(index),
    turns: index.turns ?? {},
  }
}
