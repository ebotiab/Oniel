import { useEffect, useRef, useState, type FormEvent } from 'react'

import { ApiError, simulateClosure } from '../data/api'
import { useApiStatus } from '../data/useApiStatus'
import type { ClosureAlternative, ClosureResult, NetworkOut, ClosureStatus, InterruptionOut, Operator, RouteLeg, SegmentOut } from '../data/types'
import { TimetableNotice } from './TimetableNotice'
import { formatDateLong, mainSourceLabel } from '../app/annotations'
import type { Franja } from '../app/meta'
import { horarioIncompleto, formatLength, shortStop, todayIso } from '../app/state'
import { StatusBadge } from './KindBadge'
import { StationClosureLinks } from './StationClosureLinks'
import { STATUS } from './labels'
import { Termino } from './Termino'

interface Props {
  network: NetworkOut
  segment: SegmentOut
  operators: Operator[]
  referenceDate: string | null
  feedStart: string | null
  feedEnd: string | null
  /** Interrupciones del servicio vigentes hoy en el tramo que se va a cerrar. */
  interruptions: InterruptionOut[]
  /** Escenario abierto desde la URL (cadena corta): sus modificaciones cuentan al buscar la alternativa. */
  scenario?: string
  /** El día y la franja que trae la dirección: rellenan el formulario y, al llegar por un enlace, se calculan solos. */
  franja?: Franja | null
  /** El día o la franja han cambiado: van a la dirección, para que el enlace a la vista los lleve. */
  onFranja: (f: Franja) => void
  result: ClosureResult | null
  onResult: (r: ClosureResult | null) => void
  onBack: () => void
}

const lowerFirst = (text: string) => text.charAt(0).toLowerCase() + text.slice(1)
/** «a, b y c». */
const joinList = (items: string[]) => (items.length > 1 ? `${items.slice(0, -1).join(', ')} y ${items.at(-1)}` : (items[0] ?? ''))

const legName = (leg: RouteLeg) => (leg.line_id ? lowerFirst(leg.line_name) : 'un enlace esbozado')

const ORDER: ClosureStatus[] = ['afectado_publicado', 'afectado_estimado', 'indeterminado', 'no_afectado']

// Dos desvíos pueden medir lo mismo y pasar por distintas entradas de León.
function porCambiadores(network: NetworkOut, alternativa: ClosureAlternative, todas: ClosureAlternative[]): string {
  if (!alternativa.segment_ids?.length || !todas.some((otra) =>
    otra !== alternativa && otra.from_node_id === alternativa.from_node_id &&
    otra.to_node_id === alternativa.to_node_id && otra.length_km === alternativa.length_km
  )) return ''
  const tramos = new Map(network.segments.map((s) => [s.id, s]))
  const nodos = new Map(network.nodes.filter((n) => n.kind === 'cambiador').map((n) => [n.id, n.name]))
  const nombres = new Set<string>()
  for (const id of alternativa.segment_ids) {
    const tramo = tramos.get(id)
    if (!tramo) continue
    for (const extremo of [tramo.from_node_id, tramo.to_node_id]) {
      const nombre = nodos.get(extremo)
      if (nombre) nombres.add('el ' + lowerFirst(nombre))
    }
  }
  return nombres.size ? '. Pasa por ' + joinList([...nombres]) : ''
}

export function SimulationPanel(props: Props) {
  const journey = props.segment.station_closure
  if (journey) return (
    <section className="detalle">
      <button type="button" className="enlace volver" onClick={props.onBack}>← Volver al tramo</button>
      <StationClosureLinks journey={journey} scenario={props.scenario} />
    </section>
  )
  return <TimedSimulation {...props} />
}

function TimedSimulation({ network, segment, operators, referenceDate, feedStart, feedEnd, interruptions, scenario, franja, onFranja, result, onResult, onBack }: Props) {
  const [date, setDateState] = useState(() => result?.request.date ?? franja?.date ?? referenceDate ?? todayIso())
  const [start, setStartState] = useState(result?.request.start.slice(0, 5) ?? franja?.start ?? '08:00')
  const [end, setEndState] = useState(result?.request.end.slice(0, 5) ?? franja?.end ?? '09:00')
  // Cada cambio del formulario va a la dirección: el enlace a la vista lleva el día y la franja que se ven.
  const setDate = (v: string) => (setDateState(v), onFranja({ date: v, start, end }))
  const setStart = (v: string) => (setStartState(v), onFranja({ date, start: v, end }))
  const setEnd = (v: string) => (setEndState(v), onFranja({ date, start, end: v }))
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [openMethod, setOpenMethod] = useState(false)
  const [open, setOpen] = useState<Record<string, boolean>>({ afectado_publicado: true, afectado_estimado: true, indeterminado: true })
  const status = useApiStatus()

  async function calcular() {
    setLoading(true)
    setError(null)
    onFranja({ date, start, end })
    try {
      onResult(await simulateClosure({ segment_id: segment.id, date, start, end, ...(scenario ? { scenario } : {}) }))
    } catch (err) {
      onResult(null)
      setError(err instanceof ApiError ? err.message : 'No se pudo calcular la simulación.')
    } finally {
      setLoading(false)
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    void calcular()
  }

  // Quien llega por un enlace con el día y la franja ve el resultado sin tocar nada; quien vuelve a una
  // simulación ya calculada recupera su franja en la dirección.
  const alLlegar = useRef<{ franja: Props['franja']; result: Props['result']; calcular: () => Promise<void>; onFranja: Props['onFranja'] } | null>({ franja, result, calcular, onFranja })
  useEffect(() => {
    if (!alLlegar.current) return
    const { franja, result, calcular, onFranja } = alLlegar.current
    alLlegar.current = null
    if (result) onFranja({ date: result.request.date, start: result.request.start.slice(0, 5), end: result.request.end.slice(0, 5) })
    else if (franja) void calcular()
  }, [])

  const affected = result ? result.counts.afectado_publicado + result.counts.afectado_estimado : 0
  const omitted = result?.omitted_alternatives ?? 0
  const soloAcreditados = network.lines.find((l) => l.id === segment.line_id)?.observed_passes_only
  const sinPasos = soloAcreditados && result?.items.length === 0

  return (
    <section className="detalle simulacion" aria-labelledby="sim-titulo" data-testid="panel-simulacion">
      <button type="button" className="enlace volver" onClick={onBack}>
        ← Volver al tramo
      </button>
      <p className="sobre">
        <Termino id="cierre-hipotetico">Cierre hipotético</Termino> · {formatLength(segment.length_km)}
      </p>
      <h2 id="sim-titulo" className="titulo">
        {segment.from_name} – {segment.to_name}
      </h2>
      <p className="texto suave">
        Elige un día y una franja. Oniel compara la ventana con la hora en que cada tren recorre el tramo y distingue{' '}
        <Termino id="paso-publicado">horarios publicados</Termino>, <Termino id="paso-estimado">pasos estimados</Termino> y{' '}
        <Termino id="paso-indeterminado">casos indeterminados</Termino>.
      </p>
      {/* antes de calcular: el tramo ya está interrumpido hoy; con resultado, lo dice el propio resultado */}
      {!result &&
        interruptions.map((i) => (
          <p key={i.id} className="nota-horario" data-testid="sim-interrumpido">
            Este tramo ya está sin circulación desde el {formatDateLong(i.start_date)} ({mainSourceLabel(i)}). La simulación se calcula sobre el
            horario publicado.
          </p>
        ))}

      <form className="formulario" onSubmit={submit}>
        <label>
          <span>Día</span>
          <input type="date" value={date} min={feedStart ?? undefined} max={feedEnd ?? undefined} onChange={(e) => setDate(e.target.value)} required data-testid="sim-fecha" />
        </label>
        <div className="fila">
          <label>
            <span>Desde</span>
            <input type="time" value={start} onChange={(e) => setStart(e.target.value)} required data-testid="sim-inicio" />
          </label>
          <label>
            <span>Hasta</span>
            <input type="time" value={end} onChange={(e) => setEnd(e.target.value)} required data-testid="sim-fin" />
          </label>
        </div>
        <button type="submit" className="boton primario" disabled={loading} data-testid="sim-calcular">
          {loading ? 'Calculando…' : 'Calcular el efecto del cierre'}
        </button>
      </form>
      {status === 'buscando' && (
        <p className="suave" role="status">
          El servidor de Oniel se está despertando; la simulación se calculará en cuanto responda.
        </p>
      )}
      {error && (
        <p className="aviso" role="alert">
          {error}
        </p>
      )}

      {result && (
        <div className="resultado" data-testid="sim-resultado" aria-live="polite">
          <TimetableNotice ids={result.missing_operator_ids} partial={result.partial_operator_ids} operators={operators} />
          {soloAcreditados && result.items.length > 0 && (
            <p className="suave" data-testid="sim-pasos-acreditados">
              El cálculo solo incluye los trenes cuyo paso por este tramo está acreditado.
            </p>
          )}
          {horarioIncompleto(result) && !affected ? (
            <p className="resumen">
              Los horarios disponibles no permiten determinar cuántos trenes se verían afectados en total.
              {result.items.length > 0 && (
                <>
                  {result.items.length === 1
                    ? ' El único tren considerado no figura como afectado'
                    : ` De los ${result.items.length} trenes considerados, ninguno figura como afectado`} por el cierre del {result.window_label}.
                  {result.counts.indeterminado ? ` Quedan ${result.counts.indeterminado} ${result.counts.indeterminado === 1 ? 'caso indeterminado' : 'casos indeterminados'}.` : ''}
                </>
              )}
            </p>
          ) : sinPasos ? (
            <p className="resumen" data-testid="sim-pasos-acreditados">
              No hay pasos acreditados por este tramo para el cierre del {result.window_label}.
              Con los datos disponibles no se puede determinar cuántos trenes se verían afectados.
            </p>
          ) : <p className="resumen">
            <strong>{affected}</strong> {affected === 1 ? 'tren afectado' : 'trenes afectados'} de {result.items.length} considerados en el cierre del{' '}
            {result.window_label}
            {result.counts.indeterminado ? `, y ${result.counts.indeterminado} ${result.counts.indeterminado === 1 ? 'indeterminado' : 'indeterminados'}` : ''}.
          </p>}
          {result.interruptions?.map((i) => (
            <p key={i.id} className="nota-horario" data-testid="sim-resultado-interrumpido">
              Ese día el tramo ya está interrumpido. {i.schedule_note}
            </p>
          ))}
          {result.alternatives.length > 0 && (
            <aside className="alternativa" aria-label="Recorrido alternativo" data-testid="sim-alternativa">
              <p className="sobre">Recorrido alternativo cargado en Oniel</p>
              {result.alternatives.map((a) => (
                <p key={`${a.from_node_id}>${a.to_node_id}>${(a.segment_ids?.length ? a.segment_ids : a.line_ids ?? [a.line_id]).join('+')}>${a.length_km}`} className="texto">
                  Entre <strong>{a.from_name}</strong> y <strong>{a.to_name}</strong>{' '}
                  {a.legs && a.legs.length > 1
                    ? `existe otro recorrido que encadena ${a.legs.length} ${a.legs.every((leg) => leg.line_id) ? 'líneas' : 'trechos'}: ${joinList(a.legs.map((leg) => `${legName(leg)} hasta ${leg.to_name}`))}`
                    : a.legs?.[0] && !a.legs[0].line_id
                      ? 'el escenario añade un enlace esbozado'
                      : `existe otra línea: ${lowerFirst(a.line_name)}${a.via.length ? `, por ${a.via.join(', ')}` : ''}`}
                  {porCambiadores(network, a, result.alternatives)}
                  . Son {formatLength(a.length_km)} frente a {formatLength(a.closed_line_length_km)} por la línea cerrada
                  {a.single_track_km > 0 && (
                    <>
                      , con {formatLength(a.single_track_km)} de <Termino id="via-unica">vía única</Termino>
                    </>
                  )}
                  . Oniel no reasigna los trenes afectados; solo señala que la alternativa existe.
                  {a.interruptions?.map((i) => (
                    <span key={i.id} data-testid="sim-alternativa-interrumpida">
                      {' '}
                      Ese día no está disponible: no hay circulación entre {i.from_name} y {i.to_name} desde el {formatDateLong(i.start_date)} (
                      {mainSourceLabel(i)}).
                    </span>
                  ))}
                </p>
              ))}
              {omitted > 0 && (
                <p className="texto suave" data-testid="sim-alternativa-omitidas">
                  {omitted === 1
                    ? 'Existe otro recorrido más largo, que no se enseña: da un rodeo de más del doble respecto a otro más corto.'
                    : `Existen otros ${omitted} recorridos más largos, que no se enseñan: dan un rodeo de más del doble respecto a otro más corto.`}
                </p>
              )}
            </aside>
          )}
          {!sinPasos && (!horarioIncompleto(result) || result.items.length > 0) && <ul className="contadores">
            {ORDER.map((s) => (
              <li key={s} className={STATUS[s].cls}>
                <strong className="datos">{result.counts[s]}</strong> {STATUS[s].plural.toLowerCase()}
              </li>
            ))}
          </ul>}
          {ORDER.map((status) => {
            const items = result.items.filter((i) => i.status === status)
            if (!items.length) return null
            const isOpen = open[status] ?? false
            return (
              <div key={status} className="grupo">
                <button type="button" className="grupo-cabecera" aria-expanded={isOpen} onClick={() => setOpen({ ...open, [status]: !isOpen })}>
                  <StatusBadge status={status} />
                  <span className="datos">{items.length}</span>
                  <span className="chevron" aria-hidden="true">
                    {isOpen ? '−' : '+'}
                  </span>
                </button>
                {isOpen && (
                  <ol className="lista-servicios">
                    {items.map((i) => (
                      <li key={`${i.service.id}-${i.from_previous_day ? 'ayer' : i.from_next_day ? 'mañana' : 'hoy'}`}>
                        <span className="hora datos">
                          {i.enter ?? '—'}
                          {i.exit ? `–${i.exit}` : ''}
                        </span>
                        <span className="tren">
                          <strong>
                            {i.service.product} {i.service.train_number}
                          </strong>{' '}
                          <span className="suave">
                            {shortStop(i.service.origin_name)} → {shortStop(i.service.destination_name)}
                            {i.service.regional_number && ` · también como ${i.service.regional_product ?? 'Regional'} ${i.service.regional_number} en este tramo`}
                            {i.from_previous_day && ' · salió el día anterior'}
                            {i.from_next_day && ' · sale el día siguiente'}
                          </span>
                          <details className="porque">
                            <summary>Por qué</summary>
                            <p>{i.explanation}</p>
                          </details>
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            )
          })}
          <button type="button" className="enlace" aria-expanded={openMethod} onClick={() => setOpenMethod(!openMethod)}>
            {openMethod ? 'Ocultar el método' : 'Cómo se calcula'}
          </button>
          {openMethod && (
            <div className="metodo">
              <p className="texto">{result.method}</p>
              <ul className="lista-simple">
                {result.caveats.map((c) => (
                  <li key={c} className="suave">
                    {c}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
