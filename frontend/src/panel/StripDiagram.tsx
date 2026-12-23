import type { AnnotationOut, NetworkOut, NodeOut, SegmentOut } from '../data/types'
import { trazoDe } from '../app/annotationLayers'
import { bySegment } from '../app/annotations'
import type { Selection } from '../app/state'
import { formatKm, formatLength, lineKind } from '../app/state'
import { spreadLabels } from './layout'

interface Props {
  network: NetworkOut
  lineId: string
  selection: Selection
  hoverId: string | null
  closedSegmentId: string | null
  /** Anotaciones vigentes hoy: sus tramos llevan la vía como en el mapa (en rojo, las interrupciones). */
  annotations?: AnnotationOut[]
  counts: Record<string, number> | null
  /** Recuento que llena la barra: el mayor de toda la red. Sin él, el mayor de `counts`. */
  countsMax?: number | null
  /** Rótulo de la columna de barras («trenes el 13 nov»); sin él no se rotula. */
  countsLabel?: string | null
  onSelect: (sel: Selection) => void
  onHover: (id: string | null) => void
  compact?: boolean
}

const X = 78
// Caja de un rótulo en función de su cuerpo: lo que sobresale por encima y por debajo de la línea base,
// más un margen entre rótulos consecutivos (medido con Archivo en Chrome).
const LABEL_ASCENT = 0.88
const LABEL_DESCENT = 0.21
const LABEL_PADDING = 3

function label(n: NodeOut): string {
  return n.name
    .replace('Villanueva de Córdoba-Los Pedroches', 'Villanueva de Córdoba')
    .replace('Almuradiel-Viso del Marqués', 'Almuradiel')
    .replace('Campus Universitario de Rabanales', 'Rabanales')
    .replace('Bifurcación ', 'Bif. ')
}

/** Esquema vertical de una línea: estaciones, puestos y bifurcaciones sobre una escala de kilómetros. */
export function StripDiagram({ network, lineId, selection, hoverId, closedSegmentId, annotations = [], counts, countsMax = null, countsLabel = null, onSelect, onHover, compact = false }: Props) {
  const annotated = bySegment(annotations)
  const nodes = network.nodes.filter((n) => n.line_id === lineId)
  const line = network.lines.find((l) => l.id === lineId)
  const nodeById = new Map(nodes.map((node) => [node.id, node]))
  const segments = network.segments.flatMap((segment) => {
    if (segment.line_id === lineId) return [segment]
    if (!line?.shared_segment_ids?.includes(segment.id)) return []
    // El esquema recorre la ficha de arriba abajo aunque el titular mida el tramo al revés.
    const a = nodeById.get(segment.from_node_id)!
    const b = nodeById.get(segment.to_node_id)!
    return [{ ...segment, seq: Math.min(a.seq, b.seq), km_from: Math.min(a.km, b.km), km_to: Math.max(a.km, b.km) }]
  }).sort((a, b) => a.km_from - b.km_from)
  const highSpeed = line ? lineKind(line) === 'alta velocidad' : false
  const withConnections = new Set(network.connections.flatMap((c) => (c.to_node_id ? [c.node_id, c.to_node_id] : [c.node_id])))
  const kmMax = Math.max(...nodes.map((n) => n.km))
  const top = 22
  const principal = nodes.filter((n) => n.rank === 'principal').length
  const height = compact ? 300 : Math.max(420, principal * 52 + (nodes.length - principal) * 26)
  const y = (km: number) => top + (km / kmMax) * height
  const width = 404
  const maxCount = counts ? (countsMax ?? Math.max(0, ...Object.values(counts))) : 0
  const isSelSeg = (s: SegmentOut) => selection?.type === 'tramo' && selection.id === s.id
  const isSelNode = (n: NodeOut) => selection?.type === 'nodo' && selection.id === n.id
  const principalStation = (n: NodeOut) => n.kind === 'estacion' && n.rank !== 'secundario'
  const fontSize = (n: NodeOut) => (principalStation(n) ? (compact ? 12 : 13.5) : 11.5)
  const baseline = (n: NodeOut) => (principalStation(n) ? 4.5 : 4)

  // Rótulos: cada uno quiere la altura de su nodo, pero dos consecutivos han de distar al menos lo que
  // ocupan sus letras (descendentes del de arriba, ascendentes del de abajo) y un margen. Los que no
  // caben se reparten centrados en torno a sus nodos; el esquema compacto no rotula los secundarios,
  // salvo los dos extremos de la línea: sin ellos no se sabría de dónde sale ni a dónde llega (el
  // ramal de Jaén empieza en Espelúy, que es una estación menor de la línea de la que sale).
  const kms = nodes.map((n) => n.km)
  const isEnd = (n: NodeOut) => n.km === Math.min(...kms) || n.km === Math.max(...kms)
  // Un enlace corto también puede tener una salida intermedia. Rotularla
  // permite distinguir en Majarabique el desvío a San Jerónimo del cambiador.
  const exitOnLink = (n: NodeOut) => line?.link_of && n.kind === 'bifurcacion'
    && (withConnections.has(n.id) || network.nodes.some((m) => m.id === n.id && m.line_id !== lineId))
  const unlabelled = (n: NodeOut) => compact && n.rank === 'secundario' && !isEnd(n) && !exitOnLink(n)
  const labelled = nodes.filter((n) => !unlabelled(n)).sort((a, b) => a.km - b.km)
  const anchors = labelled.map((n) => y(n.km) + baseline(n))
  const gaps = labelled.slice(1).map((n, i) => LABEL_DESCENT * fontSize(labelled[i]!) + LABEL_ASCENT * fontSize(n) + LABEL_PADDING)
  const labelShift = new Map<string, number>()
  spreadLabels(anchors, gaps).forEach((ly, i) => labelShift.set(labelled[i]!.id, ly - anchors[i]!))

  // Un tramo de pocos metros puede quedar entero bajo los dos símbolos de estación.
  // Dale otra zona de pulsación en la columna libre entre los recuentos y los nombres.
  const cortos = segments.filter((s) => s.length_km < 0.5)
  const centros = cortos.map((s) => (y(s.km_from) + y(s.km_to)) / 2)
  const posiciones = spreadLabels(centros, cortos.slice(1).map(() => 34))
  const subir = Math.max(0, (posiciones.at(-1) ?? 0) - y(kmMax))
  const metros = new Map(cortos.map((s, i) => [s.id, posiciones[i]! - subir]))
  const precisos = new Set(cortos.filter((s) => s.length_km < 0.1).flatMap((s) => [s.from_node_id, s.to_node_id]))
  const columnaMetros = X + (compact ? 27 : 63)
  const inicioRotulo = compact && !cortos.length ? X + 14 : columnaMetros + 45

  return (
    <svg
      className="esquema"
      viewBox={`0 0 ${width} ${height + top + 26}`}
      width="100%"
      role="img"
      aria-label="Esquema de la línea con sus estaciones y tramos"
      data-testid="esquema"
    >
      {/* qué cuentan las barras, encima de su columna */}
      {!compact && countsLabel && maxCount > 0 && (
        <text x={X + 9} y={10} fontSize={10} fill="var(--tinta-3)" className="datos" data-testid="esquema-rotulo-trenes">
          {countsLabel}
        </text>
      )}
      {/* la vía, con el dibujo del mapa: alta velocidad gruesa con un filete claro, convencional con trazos
          blancos y vía única fina con los trazos más espaciados; en rojo donde hoy no hay circulación */}
      {segments.map((s) => {
        const single = s.tracks === 1
        const trazo = single ? 'via-unica' : highSpeed ? 'alta-velocidad' : 'convencional'
        const w = single ? 2 : highSpeed ? 5 : 3
        return (
          <g key={`via-${s.id}`} data-trazo={trazo}>
            <line x1={X} y1={y(s.km_from)} x2={X} y2={y(s.km_to)} stroke={trazoDe(annotated.get(s.id))?.colorCss ?? 'var(--tinta)'} strokeWidth={w} />
            {trazo === 'alta-velocidad' ? (
              <line x1={X} y1={y(s.km_from)} x2={X} y2={y(s.km_to)} stroke="var(--papel)" strokeWidth={1.5} />
            ) : (
              <line x1={X} y1={y(s.km_from)} x2={X} y2={y(s.km_to)} stroke="var(--papel)" strokeWidth={single ? 1 : 1.4} strokeDasharray={single ? '1.5 12' : '1.5 5'} strokeDashoffset={-4} />
            )}
          </g>
        )
      })}
      {Array.from({ length: Math.floor(kmMax / 10) + 1 }, (_, i) => i * 10).map((km) => (
        <g key={km}>
          <line x1={X - (km % 50 ? 4 : 7)} y1={y(km)} x2={X} y2={y(km)} stroke="var(--tinta)" strokeWidth={km % 50 ? 1 : 1.5} />
          {km % 50 === 0 && (
            <text x={X - 12} y={y(km) + 3.5} textAnchor="end" fontSize={10} fill="var(--tinta-3)" className="datos">
              {km}
            </text>
          )}
        </g>
      ))}

      {segments.map((s) => {
        const y1 = y(s.km_from)
        const y2 = y(s.km_to)
        const sel = isSelSeg(s)
        const closed = closedSegmentId === s.id
        const hov = hoverId === s.id
        const trazo = trazoDe(annotated.get(s.id))
        const color = closed ? 'var(--senal-roja)' : sel ? 'var(--senal-azul)' : (trazo?.colorCss ?? 'var(--tinta)')
        const n = counts?.[s.id]
        const centro = metros.get(s.id)
        const inset = Math.min(6, Math.max(2, (y2 - y1) / 4))
        return (
          <g
            key={s.id}
            className="esquema-tramo"
            role="button"
            tabIndex={0}
            aria-label={`Tramo ${s.from_name} – ${s.to_name}, ${formatLength(s.length_km)}${s.tracks === 1 ? ', vía única' : ''}${trazo ? `, ${trazo.descripcion}` : ''}`}
            aria-pressed={sel}
            data-testid={`esquema-tramo-${s.seq}`}
            {...(trazo ? { [`data-${trazo.propiedad}`]: 'true' } : {})}
            onClick={() => onSelect({ type: 'tramo', id: s.id })}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onSelect({ type: 'tramo', id: s.id })
              }
            }}
            onMouseEnter={() => onHover(s.id)}
            onMouseLeave={() => onHover(null)}
            style={{ cursor: 'pointer', pointerEvents: 'all' }}
          >
            {/* zona sensible: la vía y, si el tramo lleva su barra de trenes, hasta la cifra. Sin ello queda
                un hueco muerto entre una barra corta y su número, que crece cuando otra línea sube el máximo */}
            <rect
              x={X - 14}
              y={y1 + inset}
              width={!compact && n !== undefined && maxCount > 0 && y2 - y1 > 14 ? 72 : 28}
              height={Math.max(4, y2 - y1 - 2 * inset)}
              fill="transparent"
              pointerEvents="all"
            />
            {centro !== undefined && (
              <g aria-hidden="true" className="esquema-metros">
                <rect x={columnaMetros} y={centro - 16} width={44} height={32} rx={3} fill={color} opacity={sel || hov ? 0.16 : 0.06} />
                <text x={columnaMetros + 22} y={centro + 3.5} textAnchor="middle" fontSize={10} fill={color} className="datos">
                  {formatLength(s.length_km)}
                </text>
              </g>
            )}
            {(sel || closed || hov) && (
              <line x1={X} y1={y1 + inset} x2={X} y2={y2 - inset} stroke={color} strokeWidth={sel || closed ? 7 : 5} opacity={sel || closed ? 1 : 0.35} strokeLinecap="round" />
            )}
            {/* seleccionado e interrumpido: el rojo de la vía sigue a la vista dentro del azul de la selección */}
            {sel && trazo && !closed && <line x1={X} y1={y1 + inset} x2={X} y2={y2 - inset} stroke={trazo.colorCss} strokeWidth={3} strokeLinecap="round" />}
            {!compact && n !== undefined && maxCount > 0 && y2 - y1 > 14 && (
              <g className="esquema-conteo" aria-hidden="true">
                <rect x={X + 9} y={y1 + inset + 2} width={n > 0 ? Math.max(2, (n / maxCount) * 26) : 0} height={Math.max(2, y2 - y1 - 2 * inset - 4)} rx={1} fill={closed ? 'var(--senal-roja)' : sel ? 'var(--senal-azul)' : 'var(--tinta)'} opacity={sel || closed ? 0.22 : 0.1} />
                <text x={X + 40} y={(y1 + y2) / 2 + 3.5} fontSize={10} fill={sel ? 'var(--senal-azul)' : 'var(--tinta-3)'} className="datos">
                  {n}
                </text>
              </g>
            )}
          </g>
        )
      })}

      {nodes.map((n) => {
        const yy = y(n.km)
        const dy = labelShift.get(n.id) ?? 0
        const sel = isSelNode(n)
        const stroke = sel ? 'var(--senal-azul)' : 'var(--tinta)'
        const station = n.kind === 'estacion'
        const secondary = n.rank === 'secundario'
        const hideLabel = unlabelled(n)
        const hasStub = n.kind === 'bifurcacion' || withConnections.has(n.id)
        return (
          <g
            key={n.id}
            className="esquema-nodo"
            role="button"
            tabIndex={0}
            aria-label={`${label(n)}, kilómetro ${formatKm(n.km, precisos.has(n.id))}`}
            aria-pressed={sel}
            data-testid={`esquema-nodo-${n.id}`}
            onClick={() => onSelect({ type: 'nodo', id: n.id })}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onSelect({ type: 'nodo', id: n.id })
              }
            }}
            style={{ cursor: 'pointer' }}
          >
            <rect x={X - 14} y={yy - 11} width={28} height={22} fill="transparent" />
            {!hideLabel && <rect x={inicioRotulo} y={yy + dy - 7} width={width - inicioRotulo} height={14} fill="transparent" />}
            {hasStub && <path d={`M${X} ${yy} l 22 -14`} stroke={sel ? 'var(--senal-azul)' : 'var(--tinta-3)'} strokeWidth={2.5} strokeDasharray="3 3" fill="none" />}
            {station ? (
              <circle cx={X} cy={yy} r={secondary ? 4.5 : 6.5} fill="var(--papel)" stroke={stroke} strokeWidth={sel ? 3.5 : secondary ? 2 : 3} />
            ) : n.kind === 'bifurcacion' ? (
              <circle cx={X} cy={yy} r={3.5} fill={stroke} />
            ) : (
              <rect x={X - 4.5} y={yy - 4.5} width={9} height={9} fill={stroke} transform={`rotate(45 ${X} ${yy})`} />
            )}
            {!hideLabel && (
              <text
                x={inicioRotulo + (compact && !cortos.length ? 0 : 4)}
                y={yy + dy + baseline(n)}
                fontSize={fontSize(n)}
                fontWeight={station && !secondary ? 600 : 400}
                fill={sel ? 'var(--senal-azul)' : station && !secondary ? 'var(--tinta)' : 'var(--tinta-2)'}
              >
                {label(n)}
              </text>
            )}
            {!compact && (
              <text x={width - 6} y={yy + dy + 4} textAnchor="end" fontSize={10} fill="var(--tinta-3)" className="datos">
                km {formatKm(n.km, precisos.has(n.id))}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
}
