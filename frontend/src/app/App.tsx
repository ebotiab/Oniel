import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { apiStatus, fetchCoverage, fetchIndex, fetchLine, onApiStatus, wakeApi, type ApiStatus, type DataMode } from '../data/api'
import { composeNetwork, type LineDetails } from '../data/network'
import { useApiStatus } from '../data/useApiStatus'
import type { ClosureResult, CoverageOut, LineDetailOut, NetworkIndexOut } from '../data/types'
import type { Trazo } from '../map/layers'
import type { RecorridosEnMapa } from '../map/MapView'
import { linkId, scenarioFromCode } from '../routing/scenario'
import { buildGraph } from '../routing/graph'
import { ComparePanel } from '../panel/ComparePanel'
import { AnnotationDetail } from '../panel/AnnotationDetail'
import { CoveragePage } from '../panel/CoveragePage'
import { GuidePage, type GuidePosition } from '../panel/GuidePage'
import { GlossaryPage } from '../panel/GlossaryPage'
import { GlosarioContext } from '../panel/glosarioContexto'
import { Legend, LeyendaTrazos } from '../panel/Legend'
import { LineOverview } from '../panel/LineOverview'
import { NoAlternativePanel } from '../panel/NoAlternativePanel'
import { PieVista } from '../panel/PieVista'
import { tituloDe } from '../panel/glosario'
import { Navegacion, type Seccion } from '../panel/Navegacion'
import { NetworkOverview } from '../panel/NetworkOverview'
import { NodeDetail } from '../panel/NodeDetail'
import { SegmentDetail } from '../panel/SegmentDetail'
import { SimulationPanel } from '../panel/SimulationPanel'
import { SearchBox } from '../panel/SearchBox'
import { activeAnnotations, bySegment, isInterruption, pastInterruptions } from './annotations'
import { Marca } from './Marca'
import { aplicarMeta } from './aplicarMeta'
import {
  META_COBERTURA,
  META_GLOSARIO,
  META_GUIA,
  META_RED,
  META_SIN_OTRO_CAMINO,
  metaEntradaGlosario,
  metaLinea,
  metaNodo,
  metaProyecto,
  metaRecorridos,
  metaSimulacion,
  metaTramo,
  type Franja,
  type Meta,
} from './meta'
import { navegar } from './navegacion'
import { compararRecorridos } from './recorridos'
import type { SearchTarget } from './search'
import { legacyHashPath, parseRoute, routePath, type Comparador, type Route, type Selection } from './state'
import { useToday } from './useToday'
import './app.css'

// MapLibre pesa tres cuartas partes del JavaScript del visor: va en un fichero aparte para que el panel
// no lo espere. index.html lo precarga (vite.config.ts), así que se descarga a la vez que el resto.
const MapView = lazy(() => import('../map/MapView').then((m) => ({ default: m.MapView })))

function useMedia(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const mq = window.matchMedia(query)
    const onChange = () => setMatches(mq.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [query])
  return matches
}

/** Las vías supuestas del escenario del comparador, cada una con sus dos estaciones, para dibujarlas en el mapa. */
function supuestasEnMapa(code: string | undefined, network: { nodes: { id: string; lon: number; lat: number }[] } | null, elegido: string[]): { desde: [number, number]; hasta: [number, number]; elegido: boolean }[] {
  if (!code || !network) return []
  try {
    return scenarioFromCode(code).links.flatMap((k) => {
      const a = network.nodes.find((n) => n.id === k.from_node_id)
      const b = network.nodes.find((n) => n.id === k.to_node_id)
      return a && b ? [{ desde: [a.lon, a.lat] as [number, number], hasta: [b.lon, b.lat] as [number, number], elegido: elegido.includes(linkId(k)) }] : []
    })
  } catch {
    return []
  }
}

export default function App() {
  // La red llega por partes: el índice al arrancar y el detalle de cada línea cuando hace falta.
  const [loaded, setLoaded] = useState<{ index: NetworkIndexOut; source: DataMode } | null>(null)
  const [details, setDetails] = useState<LineDetails>({})
  const [near, setNear] = useState<readonly string[]>([])
  const latestLine = useRef(new Map<string, { key: string; pending: Promise<LineDetailOut> }>())
  const [coverage, setCoverage] = useState<CoverageOut | null>(null)
  const [coverageError, setCoverageError] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [highlight, setHighlight] = useState<Trazo | null>(null)
  // Trazo que la leyenda pide encuadrar en el mapa al fijarlo.
  const [frame, setFrame] = useState<{ trazo: Trazo; n: number } | null>(null)
  const pinTrazo = useCallback((trazo: Trazo) => setFrame((f) => ({ trazo, n: (f?.n ?? 0) + 1 })), [])
  const [route, setRoute] = useState(() => parseRoute(window.location.pathname, window.location.search))
  const [hoverId, setHoverId] = useState<string | null>(null)
  // Las líneas que señala la lista de la vista de la red: el mapa las resalta mientras dura.
  const [lineasResaltadas, setLineasResaltadas] = useState<string[] | null>(null)
  const [result, setResult] = useState<ClosureResult | null>(null)
  const [showCoverage, setShowCoverage] = useState(() => Boolean(route.cobertura))
  const guidePosition = useRef<GuidePosition>({ scrollTop: 0, linkIndex: null, open: [] })
  const [sheetOpen, setSheetOpen] = useState(() => Boolean(route.recorridos ?? route.glosario ?? route.guia ?? route.sinOtroCamino))
  const [elegidoKey, setElegidoKey] = useState<string | null>(null)
  const [activeLineId, setActiveLineId] = useState<string | null>(() => route.linea ?? null)
  const mobile = useMedia('(max-width: 760px)')
  const status = useApiStatus()

  // Arranque: el índice de la instantánea estática pinta la red enseguida; el de la API, cuando responde, lo sustituye.
  useEffect(() => {
    let cancelled = false
    let fromApi = false
    let coverageFromApi = false
    let staticFailed = false
    const fail = () => setLoadError('No se ha podido cargar la red. Comprueba la conexión o el servidor de Oniel.')
    const apply = (index: NetworkIndexOut, source: DataMode) => {
      setLoaded({ index, source })
      setLoadError(null)
    }
    // La cobertura complementa las fichas; nunca bloquea el índice ni su error.
    // Cada recurso conserva por separado la prioridad de la API frente a una instantánea tardía.
    const loadCoverage = (source: DataMode) => {
      void fetchCoverage(source)
        .then((cov) => {
          if (cancelled || (source === 'estatico' && coverageFromApi)) return
          if (source === 'api') coverageFromApi = true
          setCoverage(cov)
          setCoverageError(false)
        })
        .catch(() => {
          if (!cancelled && source === 'estatico' && !coverageFromApi) setCoverageError(true)
        })
    }
    loadCoverage('estatico')
    fetchIndex('estatico')
      .then((index) => {
        if (!cancelled && !fromApi) apply(index, 'estatico')
      })
      .catch(() => {
        staticFailed = true
        if (!cancelled && apiStatus() === 'ausente') fail()
      })
    const onStatus = (s: ApiStatus) => {
      if (cancelled) return
      if (s === 'disponible') {
        loadCoverage('api')
        fetchIndex('api')
          .then((index) => {
            if (cancelled) return
            fromApi = true
            apply(index, 'api')
          })
          .catch(() => {
            if (!cancelled && staticFailed) fail()
          })
      } else if (s === 'ausente' && staticFailed) fail()
    }
    const off = onApiStatus(onStatus)
    if (apiStatus() === 'disponible') onStatus('disponible')
    else void wakeApi()
    return () => {
      cancelled = true
      off()
    }
  }, [])

  const network = useMemo(() => (loaded ? composeNetwork(loaded.index, details) : null), [loaded, details])

  // Sincronizar la dirección con la selección: atrás y adelante del navegador, y los enlaces del propio visor
  // (`navegar`), llegan como `popstate`.
  useEffect(() => {
    const onRoute = () => {
      const r = parseRoute(window.location.pathname, window.location.search)
      setRoute(r)
      setShowCoverage(Boolean(r.cobertura))
      if (r.recorridos || r.glosario || r.guia || r.sinOtroCamino) setSheetOpen(true)
      // Sin selección manda la URL: / es la vista de la red. Con selección, la línea sale de lo seleccionado.
      if (!r.selection && !r.cobertura && !r.glosario && !r.guia) setActiveLineId(r.linea ?? null)
    }
    // Un enlace antiguo, con almohadilla, pegado en la barra con el visor ya abierto: no recarga la página.
    const onHash = () => {
      const limpia = legacyHashPath(window.location.hash)
      if (limpia === null) return
      window.history.replaceState(null, '', limpia)
      onRoute()
    }
    window.addEventListener('popstate', onRoute)
    window.addEventListener('hashchange', onHash)
    return () => {
      window.removeEventListener('popstate', onRoute)
      window.removeEventListener('hashchange', onHash)
    }
  }, [])
  // La línea a la vista y el panel de cobertura también van en la URL: toda vista se puede enlazar.
  const ruta = useMemo(() => routePath({ ...route, linea: activeLineId, cobertura: showCoverage }, window.location.search), [route, activeLineId, showCoverage])
  useEffect(() => {
    if (window.location.pathname + window.location.search !== ruta) window.history.replaceState(null, '', ruta)
  }, [ruta])
  // El día y la franja de la simulación van en la dirección, para que su enlace reproduzca la vista.
  const setFranja = useCallback((franja: Franja) => {
    setRoute((r) => (r.simulacion && (r.franja?.date !== franja.date || r.franja.start !== franja.start || r.franja.end !== franja.end) ? { ...r, franja } : r))
  }, [])

  const select = useCallback(
    (sel: Selection) => {
      setRoute({ selection: sel, simulacion: false })
      setResult(null)
      setShowCoverage(false)
        if (sel) setSheetOpen(true)
      if (sel && network) {
        const line = sel.type === 'tramo' ? network.segments.find((s) => s.id === sel.id)?.line_id : undefined
        const lines = sel.type === 'nodo' ? network.nodes.filter((n) => n.id === sel.id).map((n) => n.line_id) : []
        setActiveLineId((cur) => line ?? (lines.length ? (cur && lines.includes(cur) ? cur : lines[0]!) : cur))
      }
    },
    [network],
  )

  // El buscador lleva a un punto de la red, como al tocarlo en el mapa, o pone una línea en el panel.
  const showLine = useCallback((id: string | null) => {
    setActiveLineId(id)
    setRoute({ selection: null, simulacion: false })
    setResult(null)
    setShowCoverage(false)
    setSheetOpen(true)
  }, [])
  // El glosario es una página entera, sin mapa, que se abre encima de lo que se estaba viendo; «Volver al mapa»
  // lo devuelve: la ficha de la que salió el término, la línea o la vista de la red.
  const vuelta = useRef<{ route: Route; cobertura: boolean } | null>(null)
  const openGlossary = useCallback(
    (entrada: string | null) => {
      if (!route.glosario && !route.guia) vuelta.current = { route, cobertura: showCoverage }
      setRoute({ selection: null, simulacion: false, glosario: { entrada } })
      setShowCoverage(false)
      setSheetOpen(true)
    },
    [route, showCoverage],
  )
  const pick = useCallback(
    (target: SearchTarget) => (target.type === 'nodo' ? select(target) : target.type === 'glosario' ? openGlossary(target.id) : showLine(target.id)),
    [select, showLine, openGlossary],
  )

  // El comparador de recorridos: abrirlo y cambiar sus estaciones son cambios de ruta.
  const compare = useCallback((next: Comparador) => {
    setRoute({ selection: null, simulacion: false, recorridos: next })
    setResult(null)
    setShowCoverage(false)
    setSheetOpen(true)
  }, [])

  const selection = route.selection
  const segment = useMemo(
    () => (selection?.type === 'tramo' ? network?.segments.find((s) => s.id === selection.id) ?? null : null),
    [network, selection],
  )
  const node = useMemo(
    () => (selection?.type === 'nodo' ? network?.nodes.find((n) => n.id === selection.id) ?? null : null),
    [network, selection],
  )

  // El esquema del panel sigue a la selección: un tramo o un nodo de otra línea muestran esa línea.
  // Un nodo común a varias líneas (Madrid, Córdoba) conserva la línea que ya estaba a la vista.
  const nodeLines = useMemo(() => (node && network ? network.nodes.filter((n) => n.id === node.id).map((n) => n.line_id) : []), [network, node])
  const lineId =
    segment?.line_id ??
    (nodeLines.length ? (activeLineId && nodeLines.includes(activeLineId) ? activeLineId : nodeLines[0]!) : null) ??
    (activeLineId && (!network || network.lines.some((l) => l.id === activeLineId)) ? activeLineId : null)
  // Líneas que el mapa tiene cerca: se añaden a las que ya se han pedido.
  const wantNear = useCallback((ids: string[]) => {
    setNear((cur) => {
      const extra = ids.filter((id) => !cur.includes(id))
      return extra.length ? [...cur, ...extra] : cur
    })
  }, [])

  const referenceDate = coverage?.reference_date ?? null
  const loadLine = useCallback((id: string, nearby = false) => {
    if (!loaded?.index.lines.some((l) => l.id === id)) return
    const key = `${loaded.source}@${referenceDate}`
    if (nearby && latestLine.current.get(id)?.key === key) return
    const pending = fetchLine(id, loaded.source, referenceDate ?? undefined)
    latestLine.current.set(id, { key, pending })
    const apply = (detail: LineDetailOut | null) => {
      if (latestLine.current.get(id)?.pending !== pending) return
      setDetails((cur) => {
        const previous = cur[id]
        if (previous === detail || (previous && !detail)) return cur
        if (referenceDate && previous?.date === referenceDate && detail?.date !== referenceDate) return cur
        return { ...cur, [id]: detail }
      })
    }
    void pending.then(apply, () => apply(null))
  }, [loaded, referenceDate])

  // Volver a una línea permite recuperar la API. Las vecinas solo se anticipan una vez por consulta.
  useEffect(() => { if (lineId) loadLine(lineId) }, [lineId, loadLine])
  useEffect(() => {
    for (const id of near) loadLine(id, true)
  }, [near, loadLine])
  const lineDetail = lineId ? details[lineId] : undefined
  const closedSegmentId = result && route.simulacion ? result.segment.id : null
  // Una anotación con ficha propia (un proyecto). Se busca entre todas: su ficha vale aunque ya no esté vigente.
  const annotation = useMemo(
    () => (selection?.type === 'anotacion' ? (network?.annotations.find((a) => a.id === selection.id && a.kind === selection.kind) ?? null) : null),
    [network, selection],
  )
  // Anotaciones vigentes hoy: cada tipo se marca en el mapa y en el esquema y se explica en el panel
  // como diga su capa (annotationLayers.ts). Las interrupciones, además, cortan recorridos y avisan
  // en la simulación.
  const today = useToday()
  const annotations = useMemo(() => activeAnnotations(network, today), [network, today])
  const annotated = useMemo(() => bySegment(annotations), [annotations])
  const interrupted = useMemo(() => bySegment(annotations.filter(isInterruption)), [annotations])
  const pasadas = useMemo(() => bySegment(pastInterruptions(network, today)), [network, today])

  // Comparador de recorridos. Una estación de la URL que no existe cuenta como sin elegir.
  const graph = useMemo(() => (network ? buildGraph(network) : null), [network])
  const comparador = useMemo<Comparador | null>(() => {
    if (!route.recorridos) return null
    const known = (id: string | null) => (id && (!graph || graph.nodes.has(id)) ? id : null)
    return { ...route.recorridos, from: known(route.recorridos.from), to: known(route.recorridos.to) }
  }, [route.recorridos, graph])
  const comparacion = useMemo(() => {
    if (!comparador?.from || !comparador.to || comparador.from === comparador.to || !graph || !network) return null
    return compararRecorridos(graph, network, comparador.from, comparador.to, interrupted, comparador.escenario, comparador.maxRatio)
  }, [comparador, graph, network, interrupted])
  const elegido = comparacion ? ([...comparacion.recorridos, ...comparacion.supuestos].find((r) => r.key === elegidoKey) ?? comparacion.recorridos[0] ?? null) : null
  // «Tramos sin otro camino» resalta en el mapa con el mismo recurso que el comparador: atenúa el resto de la
  // red y pinta en azul lo que se está mirando en la lista.
  const [sinCamino, setSinCamino] = useState<{ todos: string[]; mirados: string[]; encuadre: string[] } | null>(null)
  const recorridosEnMapa = useMemo<RecorridosEnMapa | null>(() => {
    if (route.sinOtroCamino) return sinCamino ? { todos: sinCamino.todos, elegido: sinCamino.mirados, extremos: [], encuadre: sinCamino.encuadre } : null
    if (!comparador) return null
    return {
      todos: [...new Set([...(comparacion?.recorridos ?? []), ...(comparacion?.supuestos ?? [])].flatMap((r) => r.route.segment_ids))],
      elegido: elegido?.route.segment_ids ?? [],
      supuestas: supuestasEnMapa(comparador.escenario, network, elegido?.route.segment_ids ?? []),
      extremos: [comparador.from, comparador.to].filter((id): id is string => Boolean(id)),
    }
  }, [comparador, comparacion, elegido, network, route.sinOtroCamino, sinCamino])
  // En el comparador, tocar una estación en el mapa la pone en el extremo que falte; lo demás no hace nada.
  const pickOnMap = useCallback(
    (sel: Selection) => {
      if (!comparador || sel?.type !== 'nodo') return
      if (!comparador.from) compare({ ...comparador, from: sel.id })
      else if (!comparador.to) compare({ ...comparador, to: sel.id })
    },
    [comparador, compare],
  )
  // La hoja del móvil mide 66vh abierta y 150 px plegada (app.css): el mapa encuadra en lo que queda a la vista.
  const padding = useMemo(() => (mobile ? { left: 0, bottom: sheetOpen ? Math.round(window.innerHeight * 0.66) : 150 } : { left: 440, bottom: 0 }), [mobile, sheetOpen])

  // «Toda la línea» vuelve a la línea que se estaba viendo, también si se llegó por un enlace directo.
  const backToLine = () => {
    if (lineId) setActiveLineId(lineId)
    select(null)
  }

  // En el móvil la leyenda de los trazos va dentro del panel, sobre el esquema de la línea.
  const leyendaMovil =
    mobile && network ? (
      <LeyendaTrazos lines={network.lines} singleTrack={network.segments.some((s) => s.tracks === 1)} highlight={highlight} onHighlight={setHighlight} onPin={pinTrazo} />
    ) : null
  const coverageNotice = !coverage ? (
    <p className={coverageError ? 'aviso' : 'suave'} role="status" data-testid="estado-cobertura">
      {coverageError ? 'No se han podido cargar la cobertura y las fuentes.' : 'Cargando la cobertura y las fuentes…'}{' '}
      Faltan las fuentes, la información de los operadores y la vigencia de los horarios. Puedes seguir explorando la red y sus fichas.
    </p>
  ) : null
  // La lista de líneas solo existe en la vista de la red: fuera de ella no queda nada resaltado.
  const enVistaRed = Boolean(network) && !comparador && !segment && !node && !annotation && !lineId
  let panel: React.ReactNode = null
  if (loadError) panel = <p className="aviso">{loadError}</p>
  else if (!network) panel = <p className="suave cargando">Cargando la red…</p>
  else if (comparador)
    panel = (
      <ComparePanel
        network={network}
        comparador={comparador}
        comparacion={comparacion}
        elegido={elegido}
        operators={coverage?.operators ?? []}
        sources={coverage?.sources ?? []}
        referenceDate={referenceDate}
        onChange={compare}
        onElegir={setElegidoKey}
        onBack={() => showLine(null)}
      />
    )
  else if (route.sinOtroCamino)
    panel = (
      <NoAlternativePanel
        key={referenceDate}
        network={network}
        coverage={coverage}
        referenceDate={referenceDate}
        onSelectSegment={(id) => select({ type: 'tramo', id })}
        onSimulate={(id) => {
          select({ type: 'tramo', id })
          setRoute({ selection: { type: 'tramo', id }, simulacion: true })
        }}
        onMapa={setSinCamino}
      />
    )
  else if (segment && route.simulacion)
    panel = (
      <SimulationPanel
        network={network}
        segment={segment}
        referenceDate={referenceDate}
        operators={coverage?.operators ?? []}
        feedStart={coverage?.history_start ?? coverage?.feed_start ?? null}
        feedEnd={coverage?.history_end ?? coverage?.feed_end ?? null}
        interruptions={interrupted.get(segment.id) ?? []}
        scenario={route.escenario}
        franja={route.franja ?? null}
        onFranja={setFranja}
        result={result}
        onResult={setResult}
        onBack={() => setRoute({ selection, simulacion: false })}
      />
    )
  else if (segment)
    panel = (
      <SegmentDetail
        key={segment.id}
        notice={coverageNotice}
        segment={segment}
        network={network}
        sources={coverage?.sources ?? []}
        operators={coverage?.operators ?? []}
        referenceDate={referenceDate}
        annotations={annotated.get(segment.id) ?? []}
        past={pasadas.get(segment.id) ?? []}
        onSimulate={() => setRoute({ selection, simulacion: true })}
        onSelectNode={(id) => select({ type: 'nodo', id })}
        onBack={backToLine}
      />
    )
  else if (node)
    panel = (
      <NodeDetail
        key={node.id}
        node={node}
        notice={coverageNotice}
        network={network}
        sources={coverage?.sources ?? []}
        operators={coverage?.operators ?? []}
        referenceDate={referenceDate}
        annotated={annotated}
        onSelectSegment={(id) => select({ type: 'tramo', id })}
        onSelectNode={(id) => select({ type: 'nodo', id })}
        onGoLine={showLine}
        onCompare={() => compare({ from: node.id, to: null })}
        onBack={backToLine}
      />
    )
  else if (annotation)
    panel = <AnnotationDetail key={annotation.id} annotation={annotation} onSelectSegment={(id) => select({ type: 'tramo', id })} onBack={() => showLine(null)} />
  else if (!lineId)
    panel = <NetworkOverview network={network} coverage={coverage} notice={coverageNotice} annotations={annotations} onPickLine={showLine} onHighlightLines={setLineasResaltadas} />
  else
    panel = (
      <LineOverview
        notice={coverageNotice}
        network={network}
        coverage={coverage}
        detail={lineDetail}
        lineId={lineId}
        onShowNetwork={() => showLine(null)}
        selection={selection}
        hoverId={hoverId}
        closedSegmentId={closedSegmentId}
        annotations={annotations}
        onSelect={select}
        onHover={setHoverId}
        compact={mobile}
        leyenda={leyendaMovil}
      />
    )

  // La navegación de la cabecera. «Mapa» devuelve desde una página a lo que se estaba viendo; desde el propio
  // mapa lleva a la vista de la red. Entre páginas se conserva a qué vista del mapa hay que volver.
  const seccion: Seccion = route.guia ? 'guia' : route.glosario ? 'glosario' : showCoverage ? 'cobertura' : route.sinOtroCamino ? 'sin-otro-camino' : comparador ? 'recorridos' : 'mapa'
  const ir = (destino: Seccion) => {
    const debajo: Route = route.glosario || route.guia ? (vuelta.current?.route ?? { selection: null, simulacion: false }) : route
    if (destino === 'guia') {
      if (!route.guia) {
        vuelta.current = { route: debajo, cobertura: false }
        navegar(routePath({ selection: null, simulacion: false, guia: true }))
      }
      return
    }
    if (destino === 'glosario') {
      if (route.glosario) return
      vuelta.current = { route: debajo, cobertura: false }
      setRoute({ selection: null, simulacion: false, glosario: { entrada: null } })
      setShowCoverage(false)
      return
    }
    vuelta.current = null
    if (destino === 'cobertura') {
      setRoute(debajo)
      setShowCoverage(true)
    } else if (destino === 'sin-otro-camino') {
      setRoute({ selection: null, simulacion: false, sinOtroCamino: true })
      setResult(null)
      setShowCoverage(false)
      setSheetOpen(true)
    } else if (destino === 'recorridos') {
      if (debajo.recorridos) {
        setRoute(debajo)
        setShowCoverage(false)
      } else compare({ from: null, to: null })
    } else if (seccion === 'guia' || seccion === 'glosario' || seccion === 'cobertura') {
      setRoute(debajo)
      setShowCoverage(false)
    } else showLine(null)
  }
  // La marca lleva siempre a la vista de la red, con una entrada en el historial: «atrás» devuelve a lo que se veía.
  const inicio = () => {
    vuelta.current = null
    setResult(null)
    navegar('/')
  }

  // El título de la pestaña y la descripción dicen qué vista es: lo lee quien guarda el enlace o lo comparte.
  const meta = useMemo<Meta | null>(() => {
    if (route.guia) return META_GUIA
    if (route.glosario) {
      const nombre = route.glosario.entrada ? tituloDe(route.glosario.entrada) : null
      return nombre ? metaEntradaGlosario(nombre) : META_GLOSARIO
    }
    if (showCoverage) return META_COBERTURA
    if (route.sinOtroCamino) return META_SIN_OTRO_CAMINO
    // Lo demás se titula con nombres de la red: hasta que carga, se queda el título con el que llegó la página.
    if (!network) return null
    if (comparador) {
      const nombre = (id: string | null) => network.nodes.find((n) => n.id === id)?.name ?? null
      return metaRecorridos(nombre(comparador.from), nombre(comparador.to))
    }
    if (segment) return route.simulacion ? metaSimulacion(segment, route.franja) : metaTramo(segment, network.lines.find((l) => l.id === segment.line_id))
    if (node) return metaNodo(node)
    if (annotation) return annotation.title ? metaProyecto(annotation.title) : META_RED
    const linea = network.lines.find((l) => l.id === lineId)
    return linea ? metaLinea(linea) : META_RED
  }, [route, showCoverage, network, comparador, segment, node, annotation, lineId])
  useEffect(() => {
    if (meta) aplicarMeta(document, meta, ruta)
  }, [meta, ruta])

  const pie = network && !loadError ? <PieVista key={ruta} coverage={coverage} ruta={ruta} dia={route.simulacion ? (route.franja?.date ?? null) : null} /> : null

  const lines = network?.lines ?? []
  // Quien llega por un enlace al glosario no descarga el mapa hasta que vuelve a él; después se queda montado.
  const enPagina = Boolean(route.guia || route.glosario) || showCoverage
  const [mapaMontado, setMapaMontado] = useState(!enPagina)
  if (!enPagina && !mapaMontado) setMapaMontado(true)

  return (
    <GlosarioContext value={openGlossary}>
    <div className={`app ${mobile ? 'movil' : 'escritorio'} ${sheetOpen ? 'hoja-abierta' : ''} ${enPagina ? 'en-pagina' : ''}`}>
      <a className={route.guia ? 'salto-guia' : 'visually-hidden'} href={route.guia ? '#guia-contenido' : '#panel'}>
        {route.guia ? 'Ir a la guía' : 'Ir al panel de la línea'}
      </a>
      <Suspense fallback={<div className="mapa" aria-hidden="true" />}>
        {mapaMontado && <MapView
          network={network}
          selection={selection}
          hoverId={hoverId}
          closedSegmentId={closedSegmentId}
          annotated={annotated}
          annotations={annotations}
          highlight={highlight}
          frame={frame}
          onSelect={comparador ? pickOnMap : select}
          onHover={setHoverId}
          onNearLines={wantNear}
          padding={padding}
          lineId={selection || annotation || route.sinOtroCamino ? null : lineId}
          recorridos={recorridosEnMapa}
          lineasResaltadas={enVistaRed ? lineasResaltadas : null}
        />}
      </Suspense>
      <header className="cabecera" data-estado={status}>
        <div className="cabecera-inicio">
          <Marca onInicio={inicio} />
          <SearchBox
            network={network}
            label="Buscar una estación o una línea"
            placeholder="Buscar estación o línea"
            onPick={pick}
            shortcut
            compact={mobile}
            testId="buscador"
          />
        </div>
        <Navegacion actual={seccion} onIr={ir} mobile={mobile} status={network ? status : null} />
      </header>
      <aside id="panel" className="panel" aria-label="Panel de la línea">
        {mobile && (
          <button type="button" className="asa" aria-label={sheetOpen ? 'Reducir el panel' : 'Ampliar el panel'} onClick={() => setSheetOpen(!sheetOpen)}>
            <span />
          </button>
        )}
        <div className="panel-contenido">
          {network && !loadError && (comparador || route.sinOtroCamino || route.simulacion || annotation) && coverageNotice}
          {panel}
          {pie}
        </div>
      </aside>
      {!mobile && (
        <Legend
          closed={closedSegmentId !== null}
          annotations={annotations}
          lines={lines}
          singleTrack={network?.segments.some((s) => s.tracks === 1) ?? false}
          viaSupuesta={Boolean(recorridosEnMapa?.supuestas?.length)}
          highlight={highlight}
          onHighlight={setHighlight}
          onPin={pinTrazo}
        />
      )}
      {route.guia && <GuidePage position={guidePosition} />}
      {route.glosario && <GlossaryPage entrada={route.glosario.entrada} sources={coverage?.sources ?? []} />}
      {showCoverage && !route.glosario && (!coverage || !network) && (
        <div className="pagina" data-testid="pagina-cobertura">
          <main className="pagina-columna cobertura" aria-labelledby="cob-titulo">
            <h1 id="cob-titulo" className="pagina-titulo">Cobertura y fuentes</h1>
            {loadError ? <p className="aviso">{loadError}</p> : coverageNotice ?? <p className="suave">Cargando la red…</p>}
          </main>
        </div>
      )}
      {showCoverage && !route.glosario && coverage && network && (
        <CoveragePage
          today={today}
          coverage={coverage}
          network={network}
          annotations={annotations}
          status={status}
          onPickLine={showLine}
        />
      )}
    </div>
    </GlosarioContext>
  )
}
