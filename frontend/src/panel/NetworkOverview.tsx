import { useMemo, type ReactNode } from 'react'

import { formatCount, networkCount, sinVigencia } from '../app/state'
import type { AnnotationOut, CoverageOut, NetworkOut } from '../data/types'
import { TimetableNotice } from './TimetableNotice'
import { capasDe } from '../app/annotationLayers'
import { LineList } from './LineList'

interface Props {
  notice?: ReactNode
  network: NetworkOut
  coverage: CoverageOut | null
  /** Anotaciones vigentes hoy en cualquier línea. */
  annotations: AnnotationOut[]
  onPickLine: (id: string) => void
  /** Las líneas por las que pasa el cursor o el foco en la lista: el mapa las resalta. */
  onHighlightLines: (ids: string[] | null) => void
}

/** Vista de la red: lo que se ve cuando no hay ninguna línea elegida. Dice qué hay cargado y por dónde empezar. */
export function NetworkOverview({ notice, network, coverage, annotations, onPickLine, onHighlightLines }: Props) {
  // Qué capas tienen algún tramo anotado hoy en cada línea: su nota va junto al nombre.
  const notas = new Map(
    network.lines.map((l) => [l.id, capasDe(annotations.filter((a) => a.line_id === l.id && a.segment_ids.length > 0))] as const),
  )
  // El puntero cambia la línea resaltada, pero las paradas de las zonas siguen siendo las mismas.
  const tramos = useMemo(
    () =>
      network.segment_features.features.map((f) => ({
        line_id: String(f.properties.line_id),
        from_node_id: String(f.properties.from_node_id),
        to_node_id: String(f.properties.to_node_id),
      })),
    [network.segment_features],
  )
  const ficha = [networkCount(network.lines, network.segments), coverage ? `${formatCount(coverage.station_count)} estaciones` : null].filter((d): d is string => Boolean(d))
  return (
    <section className="vista-red" aria-labelledby="red-titulo" data-testid="vista-red">
      <div className="cabecera-linea">
        <h2 id="red-titulo" className="titulo">
          La red ferroviaria española, línea a línea
        </h2>
        <ul className="ficha-linea datos" aria-label="Lo que hay cargado" data-testid="ficha-red">
          {ficha.map((d) => (
            <li key={d}>{d}</li>
          ))}
        </ul>
        <p className="entrada">
          Toca una vía en el mapa o elige una línea de la lista, por zonas, para recorrerla estación a estación. Oniel va incorporando las líneas poco a poco.
        </p>
      </div>
      {notice}
      {coverage && <TimetableNotice ids={sinVigencia(coverage)} operators={coverage.operators} date={coverage.reference_date} />}
      <h3 className="subtitulo">Líneas</h3>
      <LineList lines={network.lines} nodes={network.nodes} segments={tramos} notes={notas} onPick={onPickLine} onHighlight={onHighlightLines} />
    </section>
  )
}
