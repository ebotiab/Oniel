import {
  type GeoJSONSource,
  GPUInitializationError,
  LngLatBounds,
  Map as MapLibreMap,
  NavigationControl,
  ScaleControl,
  type MapGeoJSONFeature,
  type MapMouseEvent,
  type StyleSpecification,
  setWorkerUrl,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useRef, useState } from 'react'

import { CAPAS_CON_TRAZO, dibujoDe } from '../app/annotationLayers'
import type { AnnotationOut, NetworkOut } from '../data/types'
import type { Selection } from '../app/state'
import { lineKind } from '../app/state'
import { IBERIA_BOUNDS, IBERIA_BOUNDS_MOVIL, SPAIN_BOUNDS } from './bounds'
import { type Cabecera, type Rect, encuadrarLinea, extremosDeLinea, nombreCorto, zoomDeTrazado } from './encuadre'
import { LAYER, SRC, TIPO_ALTA_VELOCIDAD, TIPO_CONVENCIONAL, onielLayers, rotulosDeExtremos, type Trazo } from './layers'
import baseStyle from './style/oniel-base.json'

interface Props {
  network: NetworkOut | null
  selection: Selection
  hoverId: string | null
  closedSegmentId: string | null
  /** Anotaciones vigentes hoy, por id de tramo: sus tramos se dibujan como diga la capa de su tipo. */
  annotated: Map<string, AnnotationOut[]>
  /** Anotaciones vigentes hoy: las que tienen geometría propia se dibujan como diga su capa. */
  annotations: AnnotationOut[]
  /** Trazo que resalta la leyenda: los demás se atenúan. */
  highlight?: Trazo | null
  /** Trazo que la leyenda pide encuadrar al fijarlo; `n` cambia en cada petición para repetir el encuadre. */
  frame?: { trazo: Trazo; n: number } | null
  onSelect: (sel: Selection) => void
  onHover: (id: string | null) => void
  /** Líneas con algún tramo a la vista cuando el mapa está cerca: conviene tener su geometría completa. */
  onNearLines?: (lineIds: string[]) => void
  /** Hueco (px) que ocupa el panel a la izquierda en escritorio o abajo en móvil. */
  padding: { left: number; bottom: number }
  /** Línea a la vista sin nada seleccionado: el mapa la encuadra. Sin ella, encuadra la red. */
  lineId?: string | null
  /** Comparador de recorridos abierto: qué se resalta. Nulo fuera del comparador. */
  recorridos?: RecorridosEnMapa | null
  /** Líneas que señala la lista de la vista de la red: se resaltan y el resto se atenúa. No mueve el mapa. */
  lineasResaltadas?: readonly string[] | null
}

/** Lo que el comparador de recorridos pinta en el mapa, por ids de tramo y de nodo. */
export interface RecorridosEnMapa {
  /** Tramos de todos los recorridos a la vista: el resto de la red se atenúa. */
  todos: string[]
  /** Tramos del recorrido elegido: van en el azul de la selección. */
  elegido: string[]
  /** Las estaciones elegidas. */
  extremos: string[]
  /** Tramos que el mapa encuadra; sin ellos, todos los que se enseñan. */
  encuadre?: string[]
  /** Vías supuestas del escenario: no tienen trazado, así que van como una recta entre sus dos estaciones. */
  supuestas?: { desde: [number, number]; hasta: [number, number]; elegido: boolean }[]
}

/**
 * A partir de este zoom el mapa pide el detalle de las líneas que tiene a la vista. Más lejos basta
 * la geometría simplificada del índice: su tolerancia (200 m) queda por debajo de un píxel.
 */
const ZOOM_DETALLE = 8
/** El mismo ancho con el que `App` pasa a la composición de móvil. */
const MOVIL = '(max-width: 760px)'

type Caja = [number, number, number, number]

/** Caja de cada tramo (oeste, sur, este, norte) con su línea, para saber qué líneas hay a la vista. */
function segmentBoxes(net: NetworkOut): { lineId: string; box: Caja }[] {
  const out: { lineId: string; box: Caja }[] = []
  for (const f of net.segment_features.features) {
    if (f.geometry.type !== 'LineString') continue
    const box: Caja = [Infinity, Infinity, -Infinity, -Infinity]
    for (const c of f.geometry.coordinates) {
      box[0] = Math.min(box[0], c[0]!)
      box[1] = Math.min(box[1], c[1]!)
      box[2] = Math.max(box[2], c[0]!)
      box[3] = Math.max(box[3], c[1]!)
    }
    out.push({ lineId: String(f.properties.line_id), box })
  }
  return out
}

// El worker de MapLibre se sirve como fichero propio para que funcione igual en desarrollo y en producción.
setWorkerUrl(workerUrl)

/** Tipo de la línea de un tramo, para dibujar su trazo. */
function segmentKind(net: NetworkOut, lineId: unknown): string {
  const line = net.lines.find((l) => l.id === lineId)
  return line && lineKind(line) === 'alta velocidad' ? TIPO_ALTA_VELOCIDAD : TIPO_CONVENCIONAL
}

/**
 * Márgenes para encuadrar algo en lo que el panel deja a la vista. En el móvil (panel abajo) son más
 * justos: el hueco es pequeño y, con poco zoom, el límite sur del mapa impide subir lo encuadrado.
 */
function framePadding(padding: { left: number; bottom: number }) {
  return padding.left === 0
    ? { top: 64, right: 24, bottom: padding.bottom + 12, left: 24 }
    : { top: 80, right: 60, bottom: padding.bottom + 40, left: padding.left + 60 }
}

/** Asigna ids numéricos para feature-state y guarda la correspondencia. */
function withNumericIds<P extends Record<string, unknown>>(fc: { features: { id: string; geometry: GeoJSON.Geometry; properties: P }[] }) {
  const index = new Map<string, number>()
  const features = fc.features.map((f, i) => {
    index.set(f.id, i + 1)
    return { type: 'Feature' as const, id: i + 1, geometry: f.geometry, properties: { ...f.properties, oniel_id: f.id } }
  })
  return { data: { type: 'FeatureCollection' as const, features }, index }
}

export function MapView({ network, selection, hoverId, closedSegmentId, annotated, annotations, highlight = null, frame = null, onSelect, onHover, onNearLines, padding, lineId = null, recorridos = null, lineasResaltadas = null }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  // El navegador no puede crear el lienzo WebGL2 que necesita MapLibre: en su lugar se explica por qué.
  const [sinWebgl, setSinWebgl] = useState(false)
  const mapRef = useRef<MapLibreMap | null>(null)
  const idsRef = useRef<{ segments: Map<string, number>; nodes: Map<string, number>; annotations: Map<string, number> }>({ segments: new Map(), nodes: new Map(), annotations: new Map() })
  const readyRef = useRef(false)
  const izquierdaRef = useRef<string | undefined>(undefined)
  // Lo último que encuadró el mapa: 'red', una línea o una selección. De entrada, la red.
  const framedRef = useRef('red')
  const callbacks = useRef({ onSelect, onHover, onNearLines })
  callbacks.current = { onSelect, onHover, onNearLines }
  const boxesRef = useRef<{ lineId: string; box: Caja }[]>([])
  const networkRef = useRef<NetworkOut | null>(network)
  networkRef.current = network
  // Se deduce de la red, así que cambia a la vez que ella: addNetwork lo lee de aquí.
  const annotatedRef = useRef(annotated)
  annotatedRef.current = annotated
  const annotationsRef = useRef(annotations)
  annotationsRef.current = annotations
  const highlightRef = useRef(highlight)
  highlightRef.current = highlight
  const marcasRef = useRef(new Map<string, Set<number>>())
  const lineasRef = useRef(lineasResaltadas)
  lineasRef.current = lineasResaltadas
  const stateRef = useRef({ selection, hoverId, closedSegmentId, recorridos })
  stateRef.current = { selection, hoverId, closedSegmentId, recorridos }

  // Crear el mapa una sola vez
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let map: MapLibreMap
    try {
      map = new MapLibreMap({
        container: containerRef.current,
        style: baseStyle as unknown as StyleSpecification,
        bounds: SPAIN_BOUNDS,
        // en el móvil los márgenes laterales son más justos, para que quepa todo el ancho que deja el zoom mínimo
        fitBoundsOptions: {
          padding: padding.left === 0 ? { top: 70, right: 20, bottom: 40, left: 20 } : { top: 70, right: 40, bottom: 40, left: padding.left + 40 },
        },
        // El mapa no sale de la península y sus vecinos: el lienzo entero se queda dentro de la caja,
        // así que el zoom mínimo efectivo depende de la pantalla (docs/diseno.md, «Encuadre»).
        // en el móvil la caja es más alta y el zoom mínimo más bajo, para que quepa la península a lo ancho
        maxBounds: padding.left === 0 ? IBERIA_BOUNDS_MOVIL : IBERIA_BOUNDS,
        minZoom: padding.left === 0 ? 4.1 : 4.5,
        maxZoom: 15,
        // Siempre con el norte arriba y sin inclinar, como una hoja de mapa.
        dragRotate: false,
        pitchWithRotate: false,
        maxPitch: 0,
        attributionControl: { compact: true },
        fadeDuration: reduced ? 0 : 200,
      })
    } catch (err) {
      // Sin WebGL2 (equipos antiguos, aceleración gráfica desactivada) MapLibre no puede crear el mapa. Es un
      // límite del navegador de quien visita, no un fallo de Oniel: no se relanza ni llega a Logfire como error.
      if (err instanceof GPUInitializationError) {
        setSinWebgl(true)
        return
      }
      throw err
    }
    map.touchZoomRotate.disableRotation()
    map.keyboard.disableRotation()
    map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    map.addControl(new ScaleControl({ unit: 'metric' }), 'bottom-right')
    // La red se añade en cuanto el estilo está listo ('style.load'), sin esperar a 'load', que no salta
    // hasta que llegan las teselas y los rótulos del mapa base: con una conexión lenta eran varios segundos.
    map.once('style.load', () => {
      readyRef.current = true
      if (networkRef.current) addNetwork(map, networkRef.current)
    })
    map.on('moveend', () => reportNearLines(map))
    mapRef.current = map
    if (import.meta.env.DEV) (window as unknown as { __onielMap?: MapLibreMap }).__onielMap = map
    map.on('error', (e) => console.error('[oniel mapa]', e.error?.message ?? e))
    // En el móvil la atribución desplegada ocupa un renglón entero de un mapa muy bajo. MapLibre la pliega al
    // arrastrar el mapa; aquí se pliega con cualquier toque fuera de ella, también en el panel. Queda tras el
    // botón «i» y en «Cobertura y fuentes».
    const fold = (event: PointerEvent) => {
      if (!window.matchMedia(MOVIL).matches) return
      const attrib = map.getContainer().querySelector('.maplibregl-ctrl-attrib')
      if (attrib && !(event.target instanceof Node && attrib.contains(event.target))) attrib.classList.remove('maplibregl-compact-show')
    }
    window.addEventListener('pointerdown', fold)
    return () => {
      window.removeEventListener('pointerdown', fold)
      map.remove()
      mapRef.current = null
      marcasRef.current = new Map()
      readyRef.current = false
      // Si el mapa se vuelve a crear (en desarrollo React monta dos veces), el nuevo arranca en la red entera:
      // lo que encuadró el anterior ya no vale.
      framedRef.current = 'red'
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // La caja y el zoom mínimo dependen de si el panel va a la izquierda (escritorio) o abajo (móvil):
  // si la ventana pasa de un caso al otro con el mapa ya creado, se cambian con él.
  const movil = padding.left === 0
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    map.setMinZoom(movil ? 4.1 : 4.5)
    map.setMaxBounds(movil ? IBERIA_BOUNDS_MOVIL : IBERIA_BOUNDS)
  }, [movil])

  // Cargar la red cuando llegue
  useEffect(() => {
    const map = mapRef.current
    if (!map || !network || !readyRef.current) return
    addNetwork(map, network)
  }, [network])

  /** Avisa de las líneas con algún tramo dentro del encuadre cuando el mapa está lo bastante cerca. */
  function reportNearLines(map: MapLibreMap) {
    // Si llega el índice o un detalle en mitad del viaje, esta vista es transitoria.
    // El evento moveend avisará de las vecinas en el destino, también si se interrumpe el vuelo.
    if (map.isMoving()) return
    if (map.getZoom() < ZOOM_DETALLE || !callbacks.current.onNearLines) return
    const view = map.getBounds()
    const [w, s, e, n] = [view.getWest(), view.getSouth(), view.getEast(), view.getNorth()]
    const near = new Set<string>()
    for (const { lineId, box } of boxesRef.current) if (box[0] <= e && box[2] >= w && box[1] <= n && box[3] >= s) near.add(lineId)
    if (near.size) callbacks.current.onNearLines([...near])
  }

  function addNetwork(map: MapLibreMap, net: NetworkOut) {
    boxesRef.current = segmentBoxes(net)
    // Cada capa con trazo marca sus tramos con su propiedad (`interrumpido`, la de las interrupciones).
    const marcas = (id: string) => {
      const kinds = new Set(annotatedRef.current.get(id)?.map((a) => a.kind))
      return Object.fromEntries(CAPAS_CON_TRAZO.map((capa) => [capa.propiedad, kinds.has(capa.kind)]))
    }
    const segs = withNumericIds({
      features: net.segment_features.features.map((f) => ({
        ...f,
        properties: {
          ...f.properties,
          tipo: segmentKind(net, f.properties.line_id),
          vias: f.properties.tracks === 1 ? 1 : 2,
          ...marcas(f.id),
        },
      })),
    })
    const nodes = withNumericIds({
      features: net.node_features.features.map((f) => ({
        ...f,
        properties: { ...f.properties, short_name: nombreCorto(String(f.properties.name)) },
      })),
    })
    const conns = withNumericIds(net.connection_features)
    // Las anotaciones con geometría propia y capa que las dibuje: una línea de puntos o de trazos con su nombre.
    const notes = withNumericIds({
      features: annotationsRef.current.flatMap((a) => {
        const dibujo = dibujoDe(a)
        return dibujo && a.geometry ? [{ id: a.id, geometry: a.geometry, properties: { kind: a.kind, dibujo, name: a.title ?? '' } }] : []
      }),
    })
    idsRef.current = { segments: segs.index, nodes: nodes.index, annotations: notes.index }
    const existing = map.getSource(SRC.segments) as GeoJSONSource | undefined
    if (existing) {
      // La red ya está dibujada: la geometría completa de una línea recién cargada, o la red de la API,
      // sustituyen a lo anterior sin recrear capas ni eventos.
      // `setData` devuelve una promesa que se cumple cuando el mapa ha cargado los datos; aquí no se espera.
      void existing.setData(segs.data)
      void (map.getSource(SRC.nodes) as GeoJSONSource).setData(nodes.data)
      void (map.getSource(SRC.connections) as GeoJSONSource).setData(conns.data)
      void (map.getSource(SRC.annotations) as GeoJSONSource).setData(notes.data)
      applyStates(map)
      applyHighlight(map)
      reportNearLines(map)
      return
    }
    map.addSource(SRC.segments, { type: 'geojson', data: segs.data })
    map.addSource(SRC.nodes, { type: 'geojson', data: nodes.data })
    map.addSource(SRC.connections, { type: 'geojson', data: conns.data })
    map.addSource(SRC.annotations, { type: 'geojson', data: notes.data })
    map.addSource(SRC.supuestas, { type: 'geojson', data: supuestasData() })
    for (const layer of onielLayers()) {
      try {
        map.addLayer(layer)
      } catch (err) {
        console.error('[oniel mapa] no se pudo añadir la capa', layer.id, err)
      }
    }

    if (stateRef.current.recorridos?.extremos.length) rotulosDeExtremos(map, stateRef.current.recorridos.extremos, izquierdaRef.current)
    const pick = (features: MapGeoJSONFeature[]): string | null => {
      const f = features[0]
      return f ? String(f.properties.oniel_id) : null
    }
    map.on('click', (e: MapMouseEvent) => {
      const nodeHits = map.queryRenderedFeatures(e.point, { layers: [LAYER.nodesStations, LAYER.nodesMinor] })
      const nodeId = pick(nodeHits)
      if (nodeId) return callbacks.current.onSelect({ type: 'nodo', id: nodeId })
      const segHits = map.queryRenderedFeatures(e.point, { layers: [LAYER.segmentsHit] })
      const segId = pick(segHits)
      if (segId) return callbacks.current.onSelect({ type: 'tramo', id: segId })
      // Debajo de la vía: una anotación con geometría propia solo se toca donde no hay red cargada.
      const note = map.queryRenderedFeatures(e.point, { layers: [LAYER.annotationsHit] })[0]
      if (note) return callbacks.current.onSelect({ type: 'anotacion', kind: String(note.properties.kind), id: String(note.properties.oniel_id) })
      callbacks.current.onSelect(null)
    })
    map.on('mousemove', (e: MapMouseEvent) => {
      const hits = map.queryRenderedFeatures(e.point, { layers: [LAYER.nodesStations, LAYER.nodesMinor, LAYER.segmentsHit, LAYER.annotationsHit] })
      const id = pick(hits)
      map.getCanvas().style.cursor = id ? 'pointer' : ''
      const segHit = hits.find((h: MapGeoJSONFeature) => h.layer.id === LAYER.segmentsHit)
      callbacks.current.onHover(segHit ? String(segHit.properties.oniel_id) : null)
    })
    map.on('mouseout', () => callbacks.current.onHover(null))
    applyStates(map)
    applyHighlight(map)
    reportNearLines(map)
  }

  // Las marcas se mantienen por fuente y por id numérico, igual que en MapLibre.
  // Al cambiar de tramo con el puntero basta con actualizar el anterior y el nuevo.
  function marcar(map: MapLibreMap, source: string, propiedad: string, ahora: Set<number>) {
    const clave = source + ':' + propiedad
    const antes = marcasRef.current.get(clave)
    if (antes) {
      for (const id of antes) if (!ahora.has(id)) map.setFeatureState({ source, id }, { [propiedad]: false })
    }
    for (const id of ahora) if (!antes?.has(id)) map.setFeatureState({ source, id }, { [propiedad]: true })
    marcasRef.current.set(clave, ahora)
  }

  function applyHighlight(map: MapLibreMap) {
    const net = networkRef.current
    if (!net) return
    const recorrido = new Set(stateRef.current.recorridos?.todos)
    const lineas = new Set(recorrido.size ? [] : lineasRef.current)
    const trazo = highlightRef.current
    const resaltados = new Set<number>()
    const atenuados = new Set<number>()
    const segmentos = idsRef.current.segments
    if (lineas.size) {
      for (const f of net.segment_features.features) {
        if (!lineas.has(String(f.properties.line_id))) continue
        const id = segmentos.get(f.id)
        if (id !== undefined) resaltados.add(id)
      }
    }
    // El comparador tiene prioridad sobre la lista y la lista sobre la leyenda.
    if (recorrido.size || resaltados.size || trazo) {
      for (const f of net.segment_features.features) {
        const id = segmentos.get(f.id)
        if (id === undefined) continue
        let visible: boolean
        if (recorrido.size) visible = recorrido.has(f.id)
        else if (resaltados.size) visible = resaltados.has(id)
        else visible = (f.properties.tracks === 1 ? 'via-unica' : segmentKind(net, f.properties.line_id)) === trazo
        if (!visible) atenuados.add(id)
      }
    }
    marcar(map, SRC.segments, 'resaltado', resaltados)
    marcar(map, SRC.segments, 'atenuado', atenuados)
  }

  const lineasKey = lineasResaltadas?.join('|') ?? null
  // Resaltar el trazo que señala la leyenda, o las líneas que señala la lista
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getSource(SRC.segments)) return
    applyHighlight(map)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [highlight, recorridos, lineasKey])

  function applyStates(map: MapLibreMap) {
    const { selection, hoverId, closedSegmentId, recorridos } = stateRef.current
    const { segments, nodes, annotations: notes } = idsRef.current
    const idSet = (index: Map<string, number>, ids: (string | null | undefined)[]) => {
      const result = new Set<number>()
      for (const key of ids) {
        const id = key && index.get(key)
        if (typeof id === 'number') result.add(id)
      }
      return result
    }
    marcar(map, SRC.segments, 'seleccionado', idSet(segments, [selection?.type === 'tramo' ? selection.id : null]))
    marcar(map, SRC.segments, 'hover', idSet(segments, [hoverId]))
    marcar(map, SRC.segments, 'cerrado', idSet(segments, [closedSegmentId]))
    marcar(map, SRC.segments, 'recorrido', idSet(segments, recorridos?.todos ?? []))
    marcar(map, SRC.segments, 'elegido', idSet(segments, recorridos?.elegido ?? []))
    marcar(map, SRC.annotations, 'seleccionado', idSet(notes, [selection?.type === 'anotacion' ? selection.id : null]))
    marcar(map, SRC.nodes, 'seleccionado', idSet(nodes, [selection?.type === 'nodo' ? selection.id : null, ...(recorridos?.extremos ?? [])]))
  }

  // Cambiar los filtros solo al elegir otros extremos, nunca al pasar el ratón por la vía.
  const desde = recorridos?.extremos[0]
  const hasta = recorridos?.extremos[1]
  useEffect(() => {
    const map = mapRef.current
    if (map?.getLayer(LAYER.endpointLabels)) rotulosDeExtremos(map, [desde, hasta].filter((id): id is string => !!id), izquierdaRef.current)
  }, [desde, hasta])

  // Estados visuales
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getSource(SRC.segments)) return
    applyStates(map)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selection, hoverId, closedSegmentId, recorridos])

  /** Las vías supuestas del comparador, como rectas entre sus dos estaciones. */
  function supuestasData(): GeoJSON.FeatureCollection {
    return {
      type: 'FeatureCollection',
      features: (stateRef.current.recorridos?.supuestas ?? []).map((v) => ({
        type: 'Feature',
        properties: { elegido: v.elegido },
        geometry: { type: 'LineString', coordinates: [v.desde, v.hasta] },
      })),
    }
  }
  const supuestasKey = JSON.stringify(recorridos?.supuestas ?? [])
  useEffect(() => {
    const source = mapRef.current?.getSource(SRC.supuestas) as GeoJSONSource | undefined
    void source?.setData(supuestasData())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [supuestasKey])

  // Encuadrar la selección. La red se lee de la referencia: que llegue el detalle de una línea cambia
  // la red, pero no debe volver a mover el mapa.
  const hasNetwork = network !== null
  const recorridosKey = recorridos ? (recorridos.encuadre ?? recorridos.todos).join('|') : null
  useEffect(() => {
    const map = mapRef.current
    const network = networkRef.current
    if (!map || !network) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const pad = framePadding({ left: padding.left, bottom: padding.bottom })
    // Al pasar de móvil a escritorio el margen cambia antes de que MapLibre haya medido el lienzo nuevo:
    // con el ancho antiguo el margen del panel no cabe y el encuadre se descarta. Se mide antes de encuadrar.
    const caja = map.getContainer()
    const lienzo = map.getCanvas()
    if (caja.clientWidth !== lienzo.clientWidth || caja.clientHeight !== lienzo.clientHeight) map.resize()
    const encuadrar = (b: LngLatBounds, extremos: string[], comparar = false) => {
      // Tanto al abrir una línea como al comparar dos estaciones, dejar sus nombres fuera del panel,
      // de la cabecera, la leyenda y los controles (docs/diseno.md, «Encuadre»): lo que estorba se mide en la página.
      const marco = caja.getBoundingClientRect()
      const estrecho = padding.left === 0
      const borde = estrecho ? 10 : 16
      const rect = (sel: string) => document.querySelector(sel)?.getBoundingClientRect()
      // Abajo a la derecha van la escala y la atribución, que se despliega sola al cargar y en el móvil sube la
      // escala a un segundo renglón: se reserva la franja entera, uno o dos renglones, y no lo que midan ahora.
      const hoja = comparar && estrecho ? rect('.panel') : undefined
      const dosFilas = estrecho && !(hoja && caja.closest('.hoja-abierta'))
      const pie = (rect('.maplibregl-ctrl-bottom-right')?.bottom ?? marco.bottom) - marco.top - (dosFilas ? 76 : 40)
      const fin = hoja ? hoja.top - marco.top : marco.height - padding.bottom
      const libre: Rect = {
        left: padding.left + borde,
        top: (rect('.cabecera')?.bottom ?? marco.top) - marco.top + borde,
        right: marco.width - borde,
        bottom: Math.min(fin - borde, pie),
      }
      const estorbos: Rect[] = [...document.querySelectorAll('.leyenda, .maplibregl-ctrl-top-right .maplibregl-ctrl')]
        .map((el) => el.getBoundingClientRect())
        .filter((r) => r.width > 0 && r.height > 0)
        .map((r) => ({ left: r.left - marco.left - 6, top: r.top - marco.top - 6, right: r.right - marco.left + 6, bottom: r.bottom - marco.top + 6 }))
      const cabeceras: Cabecera[] = extremos.flatMap((id) => {
        const n = network.nodes.find((x) => x.id === id)
        return n ? [{ lon: n.lon, lat: n.lat, rotulo: nombreCorto(n.name), estacion: n.kind === 'estacion', secundario: !comparar && n.rank === 'secundario', comparar }] : []
      })
      const trazado = b.toArray() as [[number, number], [number, number]]
      const vista = encuadrarLinea({
        ancho: marco.width,
        alto: marco.height,
        libre,
        estorbos,
        caja: trazado,
        cabeceras,
        limites: estrecho ? IBERIA_BOUNDS_MOVIL : IBERIA_BOUNDS,
        zoomMin: map.getMinZoom(),
        zoomMax: zoomDeTrazado(trazado),
      })
      if (comparar) {
        const izquierda = vista.izquierda === undefined ? undefined : extremos[vista.izquierda]
        if (izquierdaRef.current !== izquierda) {
          izquierdaRef.current = izquierda
          if (map.getLayer(LAYER.endpointLabels)) rotulosDeExtremos(map, extremos, izquierda)
        }
      }
      map.easeTo({ center: vista.center, zoom: vista.zoom, duration: reduced ? 0 : 700 })
    }
    if (!selection && recorridosKey !== null) {
      // Comparando recorridos, el mapa encuadra los que se enseñan; mientras se eligen estaciones, no se mueve.
      const ids = new Set(stateRef.current.recorridos?.encuadre ?? stateRef.current.recorridos?.todos)
      const extremos = stateRef.current.recorridos?.extremos ?? []
      const key = `recorridos:${recorridosKey}:${padding.left}:${padding.bottom}`
      if (!ids.size || framedRef.current === key) return
      framedRef.current = key
      const b = new LngLatBounds()
      for (const f of network.segment_features.features)
        if (ids.has(f.id) && f.geometry.type === 'LineString') for (const c of f.geometry.coordinates) b.extend([c[0]!, c[1]!])
      if (b.isEmpty()) return
      if (extremos.length === 2) encuadrar(b, extremos, true)
      else map.fitBounds(b, { padding: pad, maxZoom: 10, duration: reduced ? 0 : 700 })
      return
    }
    if (!selection) {
      const key = lineId ? `linea:${lineId}` : 'red'
      if (framedRef.current === key) return
      framedRef.current = key
      const b = new LngLatBounds()
      const shared = network.lines.find((line) => line.id === lineId)?.shared_segment_ids
      const tramos = lineId ? network.segment_features.features.filter((f) => f.properties.line_id === lineId || shared?.includes(f.id)) : []
      for (const f of tramos) if (f.geometry.type === 'LineString') for (const c of f.geometry.coordinates) b.extend([c[0]!, c[1]!])
      if (b.isEmpty()) {
        map.fitBounds(SPAIN_BOUNDS, { padding: pad, maxZoom: 10, duration: reduced ? 0 : 700 })
        return
      }
      encuadrar(b, extremosDeLinea(tramos.map((f) => ({ from_node_id: String(f.properties.from_node_id), to_node_id: String(f.properties.to_node_id) }))))
      return
    }
    framedRef.current = `${selection.type}:${selection.id}`
    if (selection.type === 'anotacion') {
      // Una anotación se encuadra entera: su geometría propia o, si va de nodo a nodo, sus tramos.
      const a = annotationsRef.current.find((x) => x.id === selection.id)
      if (!a) return
      const b = new LngLatBounds()
      const extend = (coords: unknown): void => {
        if (!Array.isArray(coords)) return
        if (typeof coords[0] === 'number' && typeof coords[1] === 'number') b.extend([coords[0], coords[1]])
        else for (const part of coords) extend(part)
      }
      if (a.geometry && 'coordinates' in a.geometry) extend(a.geometry.coordinates)
      const ids = new Set(a.segment_ids)
      for (const f of network.segment_features.features) if (ids.has(f.id) && 'coordinates' in f.geometry) extend(f.geometry.coordinates)
      const n = a.node_id ? network.nodes.find((x) => x.id === a.node_id) : undefined
      if (n) b.extend([n.lon, n.lat])
      if (!b.isEmpty()) map.fitBounds(b, { padding: pad, maxZoom: 10, duration: reduced ? 0 : 700 })
      return
    }
    if (selection.type === 'tramo') {
      const f = network.segment_features.features.find((x) => x.id === selection.id)
      if (!f || f.geometry.type !== 'LineString') return
      const b = new LngLatBounds()
      for (const c of f.geometry.coordinates) b.extend([c[0]!, c[1]!])
      const trazado = b.toArray() as [[number, number], [number, number]]
      map.fitBounds(b, { padding: pad, maxZoom: zoomDeTrazado(trazado), duration: reduced ? 0 : 700 })
    } else {
      const n = network.nodes.find((x) => x.id === selection.id)
      if (!n) return
      // offset desplaza el punto hacia el centro del hueco que deja el panel
      map.easeTo({
        center: [n.lon, n.lat],
        zoom: Math.max(map.getZoom(), 9),
        offset: [padding.left / 2, -padding.bottom / 2],
        duration: reduced ? 0 : 700,
      })
    }
  }, [selection, lineId, recorridosKey, hasNetwork, padding.left, padding.bottom])

  // Encuadrar el trazo que se fija en la leyenda: todos los tramos de ese tipo, en toda la red.
  useEffect(() => {
    const map = mapRef.current
    const network = networkRef.current
    if (!map || !network || !frame) return
    const b = new LngLatBounds()
    for (const f of network.segment_features.features) {
      if (f.geometry.type !== 'LineString') continue
      const unica = f.properties.tracks === 1
      const tipo = unica ? 'via-unica' : segmentKind(network, f.properties.line_id)
      if (tipo === frame.trazo) for (const c of f.geometry.coordinates) b.extend([c[0]!, c[1]!])
    }
    if (b.isEmpty()) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    framedRef.current = `trazo:${frame.trazo}`
    map.fitBounds(b, { padding: framePadding(padding), maxZoom: 10, duration: reduced ? 0 : 700 })
    // Solo al pedirlo: que cambie el hueco del panel no vuelve a mover el mapa.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [frame])

  if (sinWebgl) return <SinWebgl padding={padding} />

  return <div ref={containerRef} className="mapa" role="region" aria-label="Mapa de la red ferroviaria" data-testid="mapa" data-comparando={(!selection && recorridos?.extremos.length === 2 && recorridos.todos.length > 0) || undefined} data-resaltado={highlight ?? undefined} data-lineas-resaltadas={lineasKey ?? undefined} data-recorrido-elegido={recorridos?.elegido.length || undefined} data-vias-supuestas={recorridos?.supuestas?.length || undefined} />
}

/**
 * Lo que ocupa el hueco del mapa cuando el navegador no puede dibujarlo. Va en la parte que el panel deja
 * a la vista; el resto del visor (buscador, panel, fichas, glosario) no depende del mapa y sigue igual.
 */
function SinWebgl({ padding }: { padding: { left: number; bottom: number } }) {
  return (
    <div className="mapa mapa-sin-webgl" role="region" aria-label="Mapa de la red ferroviaria" data-testid="mapa-sin-webgl" style={{ paddingLeft: padding.left, paddingBottom: padding.bottom }}>
      <div className="mapa-sin-webgl-texto">
        <p className="mapa-sin-webgl-titulo">Este navegador no puede dibujar el mapa</p>
        <p>
          El mapa necesita WebGL2, una función con la que el navegador usa la tarjeta gráfica del equipo. Aquí no está
          disponible o está desactivada: no es nada que hayas hecho mal.
        </p>
        <p>Lo demás funciona igual: el buscador, las líneas, las fichas de estaciones y tramos y el glosario.</p>
        <p>
          Para ver el mapa, prueba con otro navegador o actualiza el que usas. También puedes activar en sus ajustes la
          aceleración por hardware (a veces se llama «usar la aceleración gráfica cuando esté disponible»).
        </p>
      </div>
    </div>
  )
}
