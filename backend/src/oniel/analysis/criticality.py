"""Trenes por tramo y si la red cargada les ofrece otro camino cuando el tramo se corta.

Para cada tramo se miran los trenes que lo recorren un día. De cada tren se toma su recorrido
por las líneas cargadas, del nodo por el que entra al nodo por el que sale, y se pregunta al
grafo de rutas (``oniel.routing``) por el camino más corto entre esos dos nodos con el tramo
cerrado. Si existe y no mide más del doble que el recorrido del tren, se dice cuántos kilómetros
y minutos le añade; si no, el tren no tiene alternativa. El tope es el mismo que el del
comparador y el de los rodeos de un cierre (``DEFAULT_MAX_RATIO``): dar la vuelta a media red
no es otro camino.

«Sin alternativa» significa siempre «en las líneas que Oniel tiene cargadas», no en la red
real. El cálculo no decide si el tren podría tomar ese camino (ancho de vía, paradas, capacidad
de la vía): solo dice que el camino existe y lo que mide. El método y sus límites están en
``docs/simulacion.md``, «Tramos sin alternativa».
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from oniel.domain.schemas import (
    AlternativeRouteOut,
    SegmentAlternativesOut,
    SegmentTrainGroupOut,
)
from oniel.domain.station_closures import STATION_CLOSURES
from oniel.routing import (
    DEFAULT_MAX_RATIO,
    Edge,
    Graph,
    Route,
    Scenario,
    route_along,
    shortest_route,
)

#: Lo que el resultado dice siempre de su alcance.
SCOPE_NOTE = (
    "«Sin alternativa» quiere decir que no hay otro camino en las líneas que Oniel tiene"
    " cargadas, no que no exista en la red real. Un camino que mide más del doble que el"
    " recorrido del tren no cuenta como otro camino. Oniel solo comprueba que el camino existe y"
    " cuánto mide: no mira si el tren cabe por él (ancho de vía, paradas, sitio en la vía)."
)
#: Cómo se calcula, para quien lea el resultado sin la documentación delante.
METHOD = (
    "De cada tren que recorre el tramo un día se toma su recorrido por las líneas cargadas, del"
    " nodo por el que entra al nodo por el que sale. Con el tramo cerrado, Oniel busca en el grafo"
    " de todas las líneas cargadas el camino más corto entre esos dos nodos y lo compara con el"
    " recorrido del tren: kilómetros medidos por cada línea y minutos a la velocidad habitual de"
    " cada tramo, sin paradas. Si ese camino mide más del doble que el recorrido del tren, no"
    " cuenta. Los trenes con el mismo recorrido forman un grupo. No se aplican"
    " las interrupciones vigentes: cada tramo se cierra por separado sobre la red completa."
)


@dataclass(frozen=True)
class ServicePath:
    """Un tren de un día: su operador y los tramos cargados que recorre."""

    service_id: str
    operator_id: str
    segment_ids: frozenset[str]
    #: Tramos compartidos por dos líneas que el tren vuelve a recorrer en sentido contrario.
    shared_returns: frozenset[str] = frozenset()
    #: Tramos que el tren recorre dos veces en sentidos opuestos, incluidos los de un enlace.
    return_segments: frozenset[str] = frozenset()


def _only_access(graph: Graph, terminal: str, access: Edge) -> bool:
    """¿Es la única entrada a ese grupo de vías de la estación?

    En Alicante Terminal las vías de alta velocidad no prolongan la de la 330.
    Si hay otra entrada y falta su grupo, no se presupone que esté separada.
    """
    groups = graph.nodes[terminal].track_groups

    def tracks(edge: Edge) -> set[str]:
        return set(groups.get(edge.id, groups.get(edge.line_id or "", "")).split())

    own = tracks(access)
    for other in graph.edges_at(terminal):
        if other.id == access.id:
            continue
        adjacent = tracks(other)
        if not own or not adjacent or not own.isdisjoint(adjacent):
            return False
    return True


def _station_visit(
    graph: Graph,
    joined: dict[str, Edge],
    ends: list[str],
    shared_returns: frozenset[str],
    return_segments: frozenset[str],
) -> tuple[str, str, list[Edge]] | None:
    """Desvío de ida y vuelta desde una aguja a los andenes de una estación.

    Solo se admite si la segunda pasada consta en todos los tramos y el acceso es
    compartido en una estación término o los otros dos brazos tienen una inversión
    documentada en ese nudo. Una mera bifurcación no da por hecha la maniobra.
    """
    repeated = (return_segments | shared_returns).intersection(joined)
    if len(ends) != 3 or not repeated:
        return None
    pending = [edge for key, edge in joined.items() if key in repeated]
    terminals = [n for n in ends if any(n in (e.a, e.b) for e in pending)]
    if len(terminals) != 1 or graph.nodes[terminals[0]].kind != "estacion":
        return None
    terminal = at = terminals[0]
    back: list[Edge] = []
    while pending:
        options = [e for e in pending if at in (e.a, e.b)]
        if len(options) != 1:
            return None
        edge = options[0]
        pending.remove(edge)
        back.append(edge)
        at = edge.other(at)
    main = [e for key, e in joined.items() if key not in repeated]
    degree = Counter(n for e in main for n in (e.a, e.b))
    if degree[at] != 2 or any(d > 2 for d in degree.values()):
        return None
    arms = {e.id for e in main if at in (e.a, e.b)}
    common = (
        len(back) == 1 and back[0].id in shared_returns and _only_access(graph, terminal, back[0])
    )
    if not common and not any(arms == set(pair) for pair in graph.nodes[at].reversal_pairs):
        return None
    return terminal, at, [*reversed(back), *back]


def corridor(
    graph: Graph,
    segment_ids: Iterable[str],
    through: str,
    *,
    shared_returns: frozenset[str] = frozenset(),
    return_segments: frozenset[str] = frozenset(),
) -> tuple[str, list[Edge]]:
    """El recorrido seguido de un tren que contiene el tramo ``through``: su origen y sus tramos.

    De los tramos del tren se toman los que están unidos al tramo pedido (un tren que sale de las
    líneas cargadas y vuelve a entrar tiene dos trozos sueltos). Si forman un camino sin
    bifurcaciones, ese es el recorrido, del extremo que va antes en la red al otro. Si se bifurcan
    en una inversión acreditada, se añaden la ida y vuelta a la estación. Si se bifurcan
    por un enlace entre dos líneas, se prueba sin los tramos del enlace. Si la bifurcación sigue
    sin resolverse, el recorrido se queda en el propio tramo.
    """
    asked = graph.edge(through)
    if asked is None:
        raise ValueError(f"No hay ningún tramo con id {through}")
    wanted = set(segment_ids)
    own = {e.id: e for e in graph.edges if e.id in wanted}
    own[asked.id] = asked
    order = {node_id: i for i, node_id in enumerate(graph.nodes)}

    def joined_to_asked(edges: dict[str, Edge]) -> tuple[dict[str, Edge], list[str], bool]:
        """Los tramos unidos al pedido, sus dos extremos y si forman un camino sin bifurcaciones."""
        at_node: dict[str, list[Edge]] = {}
        for other in edges.values():
            at_node.setdefault(other.a, []).append(other)
            at_node.setdefault(other.b, []).append(other)
        joined: dict[str, Edge] = {asked.id: asked}
        frontier = [asked]
        while frontier:
            edge = frontier.pop()
            for node_id in (edge.a, edge.b):
                for other in at_node.get(node_id, []):
                    if other.id not in joined:
                        joined[other.id] = other
                        frontier.append(other)
        degree: Counter[str] = Counter()
        for edge in joined.values():
            degree[edge.a] += 1
            degree[edge.b] += 1
        ends = sorted((n for n, d in degree.items() if d == 1), key=lambda n: order[n])
        return joined, ends, len(ends) == 2 and all(d <= 2 for d in degree.values())

    joined, ends, simple = joined_to_asked(own)
    # Antes de quitar enlaces: los de Clasificación y Quintana forman parte del
    # trayecto del tren que vuelve por la misma vía desde la estación de León.
    visit = None if simple else _station_visit(graph, joined, ends, shared_returns, return_segments)
    if visit:
        terminal, _, excursion = visit
        ends.remove(terminal)
        for spur in excursion:
            joined.pop(spur.id, None)
        simple = True
    if not simple and asked.line_id not in graph.link_of:
        # Un tren que entra en una estación término y sale de ella por un enlace (los de Madrid a
        # Murcia que paran en Alicante) pasa dos veces por el mismo tramo, y sus tramos se
        # bifurcan donde empieza el enlace. Su recorrido se toma sin el enlace: hasta la estación.
        without_links = {i: e for i, e in own.items() if e.line_id not in graph.link_of}
        joined, ends, simple = joined_to_asked(without_links)
    if not simple:
        start = min((asked.a, asked.b), key=lambda n: order[n])
        return start, [asked]
    path: list[Edge] = []
    at = ends[0]
    left = dict(joined)
    while left:
        edge = next(e for e in left.values() if at in (e.a, e.b))
        del left[edge.id]
        path.append(edge)
        at = edge.other(at)
        if visit is not None and at == visit[1]:
            path.extend(visit[2])
    return ends[0], path


def _alternative(own: Route, other: Route) -> AlternativeRouteOut:
    return AlternativeRouteOut(
        length_km=other.length_km,
        time_min=other.time_min,
        extra_km=round(other.length_km - own.length_km, 1),
        extra_min=(
            other.time_min - own.time_min
            if other.time_min is not None and own.time_min is not None
            else None
        ),
        single_track_km=other.single_track_km,
        line_ids=other.line_ids,
        via=other.via,
    )


def other_way(own: Route, others: Sequence[Route], max_ratio: float | None) -> Route | None:
    """El otro camino de un recorrido: el más corto de ``others``, si no pasa del tope.

    ``others`` va del más corto al más largo. Con ``max_ratio`` se descarta el que mide más de
    esas veces lo que mide el recorrido del tren: existe, pero no es un desvío que tomar.
    """
    if not others:
        return None
    shortest = others[0]
    if max_ratio is not None and shortest.length_km > max_ratio * own.length_km:
        return None
    return shortest


def segment_alternatives(
    graph: Graph, services: Sequence[ServicePath], max_ratio: float | None = DEFAULT_MAX_RATIO
) -> list[SegmentAlternativesOut]:
    """Por cada tramo del grafo, sus trenes y la alternativa de cada grupo de trenes.

    Los trenes de un tramo se agrupan por su recorrido en las líneas cargadas: todos los de un
    grupo entran y salen por los mismos nodos y siguen el mismo camino, así que comparten
    alternativa. Los grupos van del que más trenes tiene al que menos. Un camino que mide más de
    ``max_ratio`` veces el recorrido del tren no cuenta como alternativa; con ``None``, cuenta
    cualquiera.
    """
    out: list[SegmentAlternativesOut] = []
    for edge in graph.edges:
        if edge.line_id is None or edge.id in STATION_CLOSURES:
            continue
        # Trenes del tramo por recorrido: (origen, tramos en orden) → operadores, uno por tren.
        groups: dict[tuple[str, tuple[str, ...]], list[str]] = {}
        # Muchos trenes recorren los mismos tramos: el recorrido se saca una vez por cada conjunto.
        corridors: dict[
            tuple[frozenset[str], frozenset[str], frozenset[str]], tuple[str, tuple[str, ...]]
        ] = {}
        for service in services:
            if edge.id not in service.segment_ids:
                continue
            visits = (service.segment_ids, service.shared_returns, service.return_segments)
            key = corridors.get(visits)
            if key is None:
                start, path = corridor(
                    graph,
                    service.segment_ids,
                    edge.id,
                    shared_returns=service.shared_returns,
                    return_segments=service.return_segments,
                )
                key = corridors[visits] = (start, tuple(e.id for e in path))
            groups.setdefault(key, []).append(service.operator_id)
        closed = Scenario(closures=[edge.id])
        group_outs: list[SegmentTrainGroupOut] = []
        for (start, path_ids), operators in groups.items():
            own = route_along(graph, start, path_ids)
            # El más corto, sin el descarte del comparador (que compara caminos entre sí) y sin
            # tope de cambios de línea: el tope se aplica contra el recorrido del propio tren.
            shortest = shortest_route(graph, own.from_node_id, own.to_node_id, closed)
            other = other_way(own, [shortest] if shortest is not None else [], max_ratio)
            group_outs.append(
                SegmentTrainGroupOut(
                    from_node_id=own.from_node_id,
                    from_name=own.from_name,
                    to_node_id=own.to_node_id,
                    to_name=own.to_name,
                    trains=len(operators),
                    by_operator=dict(sorted(Counter(operators).items())),
                    length_km=own.length_km,
                    time_min=own.time_min,
                    line_ids=own.line_ids,
                    alternative=_alternative(own, other) if other is not None else None,
                )
            )
        group_outs.sort(key=lambda g: (-g.trains, g.from_name, g.to_name, g.length_km))
        by_operator: Counter[str] = Counter()
        for g in group_outs:
            by_operator.update(g.by_operator)
        with_alternative = sum(g.trains for g in group_outs if g.alternative is not None)
        trains = sum(g.trains for g in group_outs)
        out.append(
            SegmentAlternativesOut(
                segment_id=edge.id,
                trains=trains,
                by_operator=dict(sorted(by_operator.items())),
                with_alternative=with_alternative,
                without_alternative=trains - with_alternative,
                groups=group_outs,
            )
        )
    return out
