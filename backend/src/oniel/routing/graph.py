"""Grafo de todas las líneas cargadas y recorridos entre dos nodos.

Los nodos del grafo son los de la red (un nodo común a dos líneas es uno solo) y las aristas son
los tramos. Sobre el grafo se aplica un escenario (``oniel.routing.scenario``) y se piden:

* ``find_routes``: los recorridos distintos entre dos nodos, del más corto al más largo.
* ``shortest_route``: solo el más corto, sin enumerar los demás.
* ``closure_detours``: los rodeos que salvan un tramo cerrado saliendo de su línea.
* ``route_along``: lo que cuesta un camino ya conocido, tramo a tramo.

Cada recorrido lleva kilómetros, tiempo estimado, kilómetros de vía única, líneas usadas y
estaciones principales intermedias. El método está en ``docs/simulacion.md``, «Grafo y
escenarios», y ``frontend/src/routing/graph.ts`` hace el mismo cálculo en el cliente: los dos
tienen que dar lo mismo (``backend/tests/test_routing.py`` y ``frontend/e2e/rutas.spec.ts``).
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from oniel.routing.scenario import Scenario, ScenarioError
from oniel.routing.turns import Turns

#: Veces que un recorrido puede pasar de una línea a otra si no se pide otra cosa: sin tope. Lo que
#: descarta recorridos es ``max_ratio``. Hasta noviembre de 2026 el tope eran cinco pasos, como
#: freno técnico; con treinta y ocho líneas dejaba sin recorrido a parejas de estaciones que lo
#: tienen (de Madrid-Puerta de Atocha a Bilbao se encadenan siete líneas).
DEFAULT_MAX_CHANGES: int | None = None
#: Un recorrido se descarta si, donde se aparta de otro más corto, su rodeo mide más de estas
#: veces lo que el otro recorre entre los mismos dos puntos (``_strays``).
DEFAULT_MAX_RATIO = 2.0
#: Tope de recorridos devueltos, para que una red más grande no dispare la lista.
MAX_ROUTES = 12
#: Nombre de un enlace esbozado cuando hace de «línea» en un recorrido.
SKETCH_NAME = "Enlace esbozado"


@dataclass(frozen=True)
class GraphNode:
    id: str
    name: str
    kind: str
    rank: str
    track_groups: dict[str, str] = field(default_factory=dict, hash=False)
    reversal_pairs: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Edge:
    """Un tramo (o un enlace esbozado, con ``line_id`` nulo) entre dos nodos."""

    id: str
    line_id: str | None
    a: str
    b: str
    length_km: float
    #: Velocidad habitual; la máxima si no hay habitual; nula si no se conoce ninguna.
    speed_kmh: float | None
    tracks: int | None
    #: En una vía mixta, el grupo de vías por el que se ha entrado. Solo en el recorrido.
    arrival_group: str = ""

    def other(self, node_id: str) -> str:
        return self.b if node_id == self.a else self.a


@dataclass(frozen=True)
class Graph:
    nodes: dict[str, GraphNode]
    edges: tuple[Edge, ...]
    line_names: dict[str, str]
    #: Kilómetro de cada nodo en cada línea a la que pertenece.
    line_km: dict[str, dict[str, float]]
    #: Los baipases: el id de cada línea que lo es y el de la línea de la que lo es. Un baipás
    #: cuenta como parte de su línea: pasar a él o volver de él no es cambiar de línea, y dos
    #: caminos que solo se distinguen por ir por él o por lo que rodea son el mismo recorrido.
    bypass_of: dict[str, str] = field(default_factory=dict)
    #: Los enlaces: el id de cada línea que lo es y el de la línea de la que cuelga. Un enlace
    #: también cuenta como parte de su línea, pero no une dos nodos de ella: va de uno de sus nodos
    #: a un nodo de otra línea, y con las dos forma un triángulo (``link_sides``).
    link_of: dict[str, str] = field(default_factory=dict)
    #: Por cada nodo que no es estación, el lado por el que sale cada uno de sus tramos
    #: (``oniel.routing.turns``). Dos tramos del mismo lado no se pueden encadenar allí: para pasar
    #: de uno a otro hay que seguir hasta una estación e invertir la marcha (``_excursion``).
    turns: Turns = field(default_factory=dict)
    link_towards: dict[str, str] = field(default_factory=dict)
    link_reversal_at: dict[str, str] = field(default_factory=dict)
    _adjacent: dict[str, list[Edge]] = field(default_factory=dict, compare=False, repr=False)
    #: Lo que se calcula la primera vez que se pide y no cambia: los lados de los triángulos de los
    #: enlaces, los tramos por id, las distancias a un nodo y el grafo del último escenario.
    _memo: dict[Any, Any] = field(default_factory=dict, compare=False, repr=False)

    def __post_init__(self) -> None:
        for edge in self.edges:
            self._adjacent.setdefault(edge.a, []).append(edge)
            self._adjacent.setdefault(edge.b, []).append(edge)

    def edges_at(self, node_id: str) -> list[Edge]:
        return self._adjacent.get(node_id, [])

    def edge(self, edge_id: str) -> Edge | None:
        by_id: dict[str, Edge] | None = self._memo.get("by_id")
        if by_id is None:
            by_id = self._memo["by_id"] = {e.id: e for e in self.edges}
        return by_id.get(edge_id)

    def distances_to(self, node_id: str) -> dict[str, float]:
        """Kilómetros del camino más corto de cada nodo a ``node_id``, sin ninguna regla de giro.

        Es lo menos que puede medir un recorrido hasta ese nodo, y solo están los nodos desde los
        que se llega: ``_shortest_walk`` lo usa para no alejarse del destino.
        """
        key = ("distances", node_id)
        found: dict[str, float] | None = self._memo.get(key)
        if found is None:
            found = {}
            queue = [(0.0, node_id)]
            while queue:
                km, at = heapq.heappop(queue)
                if at in found:
                    continue
                found[at] = km
                for edge in self.edges_at(at):
                    nxt = edge.other(at)
                    if nxt not in found:
                        heapq.heappush(queue, (km + edge.length_km, nxt))
            self._memo[key] = found
        return found

    def line_key(self, edge: Edge) -> str:
        """La línea por la que cuenta un tramo: la suya o, si es de un baipás o de un enlace, la
        línea de la que cuelga.

        Un enlace esbozado cuenta como una línea propia.
        """
        if edge.line_id is None:
            return edge.id
        return self.bypass_of.get(edge.line_id) or self.link_of.get(edge.line_id, edge.line_id)

    def link_sides(self) -> dict[str, dict[str, int]]:
        """Para cada tramo, sus enlaces y el lado que ocupa en cada uno.

        Un mismo tramo puede pertenecer a varios triángulos. Atocha–Los Gavilanes
        forma parte del de Chamartín y del de Perales del Río.

        Un enlace cierra un triángulo con las dos líneas que une: sus lados son el enlace y el
        trecho de cada línea desde un extremo del enlace hasta el nodo en el que las dos se
        juntan. El de Monforte del Cid va de la línea de Alicante a la de Murcia, que se separan
        en la bifurcación de Murcia: los lados son el enlace, el tramo de Monforte del Cid a la
        bifurcación de Murcia y el de esta a la bifurcación Vinalopó. Las vías de un triángulo así
        no dejan doblar sus esquinas: de un lado a otro solo se pasa invirtiendo la marcha, y un
        recorrido solo lo hace en la estación declarada para esos dos brazos (``_link_turn``).
        """
        sides: dict[str, dict[str, int]] | None = self._memo.get("sides")
        if sides is None:
            sides = self._memo["sides"] = self._link_sides()
        return sides

    def _link_sides(self) -> dict[str, dict[str, int]]:
        sides: dict[str, dict[str, int]] = {}
        for line_id, parent in self.link_of.items():
            own = self.line_km.get(line_id, {})
            on_parent = self.line_km.get(parent)
            if len(own) < 2 or on_parent is None:
                continue
            ends = (min(own, key=lambda n: own[n]), max(own, key=lambda n: own[n]))
            joins = [n for n in ends if n in on_parent]
            away = [n for n in ends if n not in on_parent]
            if len(joins) != 1 or len(away) != 1:
                continue
            join, far = joins[0], away[0]
            if towards := self.link_towards.get(line_id):
                # En Pinar los brazos de Pozuelo y Pitis llegan por el mismo lado.
                # Solo se puede continuar por el tramo de la principal que mira a Las Matas.
                for edge in self.edges_at(join):
                    if edge.line_id == line_id:
                        sides.setdefault(edge.id, {})[line_id] = 0
                    elif edge.line_id == parent and edge.other(join) != towards:
                        sides.setdefault(edge.id, {})[line_id] = 1
                continue
            best: tuple[float, str, str] | None = None
            for other, km in sorted(self.line_km.items()):
                if other in (line_id, parent) or far not in km:
                    continue
                if other in self.bypass_of or other in self.link_of:
                    continue
                for apex in sorted(km):
                    if apex in on_parent and apex not in (far, join):
                        around = abs(km[apex] - km[far]) + abs(on_parent[apex] - on_parent[join])
                        if best is None or around < best[0]:
                            best = (around, other, apex)
            if best is None:
                continue
            _, other, apex = best
            for edge in self.edges:
                if edge.line_id == line_id:
                    sides.setdefault(edge.id, {})[line_id] = 0
            for index, (side, a, b) in enumerate(((other, far, apex), (parent, apex, join)), 1):
                km = self.line_km[side]
                lo, hi = sorted((km[a], km[b]))
                for edge in self.edges:
                    if edge.line_id != side or edge.a not in km or edge.b not in km:
                        continue
                    near, beyond = sorted((km[edge.a], km[edge.b]))
                    # Los extremos vienen del mismo kilometraje. Ampliar el intervalo
                    # atribuiría al triángulo los tramos cortos que llegan a una aguja.
                    if lo <= near and beyond <= hi:
                        sides.setdefault(edge.id, {})[line_id] = index
        return sides

    def bypass_spans(self) -> list[tuple[str, str, str]]:
        """Por cada baipás, la línea de la que lo es y los dos nodos de esta que une."""
        spans = []
        for line_id, parent in self.bypass_of.items():
            km = self.line_km.get(line_id, {})
            if len(km) < 2 or parent not in self.line_km:
                continue
            first, last = min(km, key=lambda n: km[n]), max(km, key=lambda n: km[n])
            if first in self.line_km[parent] and last in self.line_km[parent]:
                a, b = sorted((first, last))
                spans.append((parent, a, b))
        return spans

    def apply(self, scenario: Scenario) -> Graph:
        """El grafo con las modificaciones del escenario: cierres, velocidades y enlaces.

        El del último escenario se guarda: quien pide varios recorridos con el mismo (los grupos
        de trenes de un tramo cerrado) no lo vuelve a montar.
        """
        last: tuple[Scenario, Graph] | None = self._memo.get("applied")
        if last is None or last[0] != scenario:
            last = self._memo["applied"] = (scenario.model_copy(deep=True), self._apply(scenario))
        return last[1]

    def _apply(self, scenario: Scenario) -> Graph:
        known = {e.id for e in self.edges}
        for segment_id in [*scenario.closures, *(v.segment_id for v in scenario.speeds)]:
            if segment_id not in known:
                raise ScenarioError(f"No hay ningún tramo con id {segment_id}")
        closed = set(scenario.closures)
        speed = {v.segment_id: v.speed_kmh for v in scenario.speeds}
        edges = [
            replace(e, speed_kmh=speed[e.id]) if e.id in speed else e
            for e in self.edges
            if e.id not in closed
        ]
        for link in scenario.links:
            for node_id in (link.from_node_id, link.to_node_id):
                if node_id not in self.nodes:
                    raise ScenarioError(f"No hay ningún nodo con id {node_id}")
            if link.from_node_id == link.to_node_id:
                raise ScenarioError("Un enlace tiene que unir dos nodos distintos")
            edges.append(
                Edge(
                    id=link.id,
                    line_id=None,
                    a=link.from_node_id,
                    b=link.to_node_id,
                    length_km=link.length_km,
                    speed_kmh=link.speed_kmh,
                    tracks=None,
                )
            )
        return Graph(
            self.nodes,
            tuple(edges),
            self.line_names,
            self.line_km,
            self.bypass_of,
            self.link_of,
            self.turns,
            self.link_towards,
            self.link_reversal_at,
        )


class LineLike(Protocol):
    """Lo que el grafo necesita de una línea (``LineSummary`` lo cumple)."""

    @property
    def id(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def bypass_of(self) -> str | None: ...
    @property
    def link_of(self) -> str | None: ...
    @property
    def link_towards(self) -> str | None: ...
    @property
    def link_reversal_at(self) -> str | None: ...


class NodeLike(Protocol):
    """Un nodo en una línea, con su kilómetro en ella (``NodeOut``)."""

    @property
    def id(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def kind(self) -> str: ...
    @property
    def rank(self) -> str: ...
    @property
    def line_id(self) -> str: ...
    @property
    def km(self) -> float: ...


class SegmentLike(Protocol):
    """Un tramo entre dos nodos (``SegmentOut``)."""

    @property
    def id(self) -> str: ...
    @property
    def line_id(self) -> str: ...
    @property
    def from_node_id(self) -> str: ...
    @property
    def to_node_id(self) -> str: ...
    @property
    def length_km(self) -> float: ...
    @property
    def max_speed_kmh(self) -> int | None: ...
    @property
    def typical_speed_kmh(self) -> int | None: ...
    @property
    def tracks(self) -> int | None: ...
    @property
    def status(self) -> str: ...


def build_graph(
    lines: Iterable[LineLike],
    nodes: Iterable[NodeLike],
    segments: Iterable[SegmentLike],
    turns: Turns | None = None,
) -> Graph:
    """Grafo de la red disponible. ``nodes`` trae cada nodo una vez por línea, con su km en ella.

    ``turns`` son los lados de cada nodo que no es estación (``oniel.routing.turns``); sin ellos
    el grafo no sabe qué giros permiten las vías y los deja todos.
    """
    graph_nodes: dict[str, GraphNode] = {}
    line_km: dict[str, dict[str, float]] = {}
    for n in nodes:
        graph_nodes.setdefault(
            n.id,
            GraphNode(
                n.id,
                n.name,
                n.kind,
                n.rank,
                getattr(n, "track_groups", {}),
                tuple(getattr(n, "reversal_pairs", ())),
            ),
        )
        line_km.setdefault(n.line_id, {})[n.id] = n.km
    edges = tuple(
        Edge(
            id=s.id,
            line_id=s.line_id,
            a=s.from_node_id,
            b=s.to_node_id,
            length_km=s.length_km,
            speed_kmh=s.typical_speed_kmh or s.max_speed_kmh,
            tracks=s.tracks,
        )
        for s in segments
        if s.status == "disponible"
    )
    lines = list(lines)
    return Graph(
        graph_nodes,
        edges,
        {line.id: line.name for line in lines},
        line_km,
        {line.id: line.bypass_of for line in lines if line.bypass_of is not None},
        {line.id: line.link_of for line in lines if line.link_of is not None},
        turns or {},
        {line.id: line.link_towards for line in lines if line.link_towards is not None},
        {line.id: line.link_reversal_at for line in lines if line.link_reversal_at is not None},
    )


class RouteLeg(BaseModel):
    """Trecho de un recorrido por una sola línea (o por un enlace esbozado, sin ``line_id``)."""

    line_id: str | None
    line_name: str
    from_node_id: str
    from_name: str
    to_node_id: str
    to_name: str
    length_km: float
    time_min: int | None
    single_track_km: float


class Route(BaseModel):
    """Un recorrido entre dos nodos, con lo que cuesta."""

    from_node_id: str
    from_name: str
    to_node_id: str
    to_name: str
    length_km: float
    #: Minutos a la velocidad habitual de cada tramo, sin paradas; nulo si falta alguna velocidad.
    time_min: int | None
    single_track_km: float
    line_ids: list[str]
    legs: list[RouteLeg]
    #: Estaciones principales intermedias, en el orden en que se recorren.
    via: list[str]
    node_ids: list[str]
    segment_ids: list[str]
    #: Estaciones en las que el tren vuelve por la misma vía o sale por otro brazo del mismo lado.
    reverse_node_ids: list[str] = []


class Detour(BaseModel):
    """Rodeo que salva un tramo cerrado: sale de su línea en un nodo y vuelve a ella en otro."""

    route: Route
    #: Kilómetros entre esos dos nodos por la línea del tramo cerrado.
    closed_line_length_km: float


class ClosureDetours(BaseModel):
    """Los rodeos que salvan un tramo cerrado y cuántos más largos se han dejado fuera."""

    detours: list[Detour]
    #: Rodeos que existen y no se listan, por desproporcionados o por pasar del tope.
    omitted: int


#: Un paso del camino: la arista y el nodo al que llega.
_Step = tuple[Edge, str]


def _arrival(graph: Graph, at: str, previous: Edge | None, edge: Edge) -> Edge:
    """En una vía de tres carriles se conserva el ancho hasta el otro extremo.

    Solo enlaza las asignaciones explícitas del mismo tramo en sus dos extremos.
    Los grupos que se declaran en una sola estación siguen siendo locales.
    """
    if previous is None or not previous.line_id:
        return edge
    groups = graph.nodes[at].track_groups
    if not groups or " " not in (shared := groups.get(edge.id, "")):
        return edge
    other = graph.nodes[edge.other(at)].track_groups.get(edge.id, "")
    if set(shared.split()) != set(other.split()):
        return edge
    before = previous.arrival_group or groups.get(previous.id, groups.get(previous.line_id, ""))
    selected = " ".join(k for k in shared.split() if k in before.split())
    return replace(edge, arrival_group=selected) if selected != shared else edge


def _link_turn(
    graph: Graph, node_id: str, previous: Edge, edge: Edge
) -> Literal["blocked", "reversal"] | None:
    """Al cambiar de lado del triángulo solo cabe la inversión declarada entre los dos brazos."""
    # Compartir andenes de una estación no conecta dos haces de vías independientes.
    groups = graph.nodes[node_id].track_groups
    if groups and previous.line_id and edge.line_id:
        # Un acceso puede servir a dos grupos sin conectar los otros dos brazos.
        # En Delicias solo el lado de Casetas tiene acceso al cambiador.
        # En Tardienta solo un lado de la 070 es de ancho mixto.
        before_group = previous.arrival_group or groups.get(
            previous.id, groups.get(previous.line_id, "")
        )
        after_group = groups.get(edge.id, groups.get(edge.line_id, ""))
        if before_group != after_group and set(before_group.split()).isdisjoint(
            after_group.split()
        ):
            return "blocked"
    sides = graph.link_sides()
    first, second = sides.get(previous.id), sides.get(edge.id)
    if not first or not second:
        return None
    reversal = False
    for link, before in first.items():
        after = second.get(link)
        if after is None or before == after:
            continue
        # En Villalobón la estación queda fuera del triángulo. Solo para los dos
        # brazos declarados cabe ir a ella y volver. _must_reverse obliga a hacerlo.
        if _must_reverse(graph, node_id, previous, edge) and _reversal_pair(
            graph, node_id, previous, edge
        ):
            continue
        # La inversión de un enlace no levanta la prohibición de otro.
        if (
            before == 0
            or after == 0
            or graph.link_reversal_at.get(link) != node_id
            or graph.nodes[node_id].kind != "estacion"
        ):
            return "blocked"
        reversal = True
    return "reversal" if reversal else None


def _reversal_pair(graph: Graph, node_id: str, previous: Edge, edge: Edge) -> bool:
    pairs = graph.nodes[node_id].reversal_pairs
    return (previous.id, edge.id) in pairs or (edge.id, previous.id) in pairs


def _must_reverse(graph: Graph, node_id: str, previous: Edge, edge: Edge) -> bool:
    """Si para pasar de un tramo a otro en ese nodo hay que invertir la marcha.

    En una estación nunca: allí el tren puede salir por donde quiera. En los demás nodos, cuando
    los dos tramos salen del nodo por el mismo lado (``Graph.turns``). De un tramo o de un nodo
    sin lado conocido (una vía supuesta) no se sabe, y se deja pasar.
    """
    if graph.nodes[node_id].kind == "estacion":
        return False
    sides = graph.turns.get(node_id)
    if sides is None:
        return False
    side = sides.get(previous.id)
    return side is not None and side == sides.get(edge.id)


def _excursion(
    graph: Graph,
    node_id: str,
    previous: Edge,
    edge_ok: Callable[[Edge], bool],
    node_ok: Callable[[str], bool],
) -> list[_Step] | None:
    """Ida y vuelta desde un nodo hasta la estación más cercana en la que invertir la marcha.

    Quien llega a ``node_id`` por ``previous`` y quiere seguir por un tramo del mismo lado no
    puede girar: sigue de frente, por un tramo del lado opuesto, hasta la primera estación,
    invierte la marcha allí y vuelve. Devuelve esos pasos (la ida y la vuelta), o ``None`` si por
    ese lado no hay ninguna estación a la que se llegue sin girar donde no se puede. Solo va por
    los tramos y los nodos que ``edge_ok`` y ``node_ok`` admiten: el rodeo de un cierre no toca su
    línea tampoco para invertir la marcha.
    """
    side = graph.turns[node_id][previous.id]
    # A igual distancia al andén, se evitan dos pasos innecesarios por el
    # cambiador. En Antequera los dos accesos miden 893 m desde la aguja sur.
    queue: list[tuple[float, int, tuple[str, ...], str, str]] = [(0.0, 0, (), node_id, "")]
    settled: set[tuple[str, str | None, str]] = set()
    while queue:
        length, changes, ids, at, group = heapq.heappop(queue)
        last = graph.edge(ids[-1]) if ids else None
        if group and last is not None:
            last = replace(last, arrival_group=group)
        state = (at, last.id if last is not None else None, group)
        if state in settled:
            continue
        settled.add(state)
        if ids and graph.nodes[at].kind == "estacion":
            out: list[_Step] = []
            here = node_id
            for edge_id in ids:
                taken = graph.edge(edge_id)
                assert taken is not None
                taken = _arrival(graph, here, out[-1][0] if out else previous, taken)
                here = taken.other(here)
                out.append((taken, here))
            back = [(edge, edge.other(node)) for edge, node in reversed(out)]
            return [*out, *back]
        for edge in graph.edges_at(at):
            if not edge_ok(edge):
                continue
            if last is None:
                # La salida: solo por un tramo del lado opuesto al de llegada.
                if (
                    graph.turns[node_id].get(edge.id) in (None, side)
                    or _link_turn(graph, at, previous, edge) == "blocked"
                ):
                    continue
            elif (
                edge.id == last.id
                or _link_turn(graph, at, last, edge) == "blocked"
                or _must_reverse(graph, at, last, edge)
            ):
                continue
            if node_ok(edge.other(at)):
                taken = _arrival(graph, at, last or previous, edge)
                nxt = edge.other(at)
                changes_here = int(graph.nodes[nxt].kind == "cambiador")
                heapq.heappush(
                    queue,
                    (
                        length + edge.length_km,
                        changes + changes_here,
                        (*ids, edge.id),
                        nxt,
                        taken.arrival_group,
                    ),
                )
    return None


def _main_nodes(start: str, steps: Sequence[_Step]) -> list[str]:
    """Los nodos del camino sin las idas y vueltas para invertir la marcha (``_excursion``)."""
    nodes = [start]
    i = 0
    while i < len(steps):
        # Una ida y vuelta es un trecho capicúa: los mismos tramos, primero en un sentido y
        # después en el otro. Empieza aquí si más adelante hay un tramo repetido cuyo espejo
        # llega justo hasta este paso.
        skip = 0
        for j in range(i, len(steps) - 1):
            if steps[j][0].id == steps[j + 1][0].id:
                half = j - i + 1
                mirrored = all(
                    steps[i + t][0].id == steps[i + 2 * half - 1 - t][0].id
                    for t in range(half)
                    if i + 2 * half - 1 - t < len(steps)
                )
                if i + 2 * half <= len(steps) and mirrored:
                    skip = 2 * half
                break
        if skip:
            i += skip
        else:
            nodes.append(steps[i][1])
            i += 1
    return nodes


@dataclass
class _Radius:
    km: float
    exceeded: bool = False


def _walk(
    graph: Graph,
    start: str,
    is_goal: Callable[[str], bool],
    may_pass: Callable[[str], bool],
    edge_ok: Callable[[Edge], bool],
    max_changes: int | None,
    detours: _DetourCount | None = None,
    *,
    destination: str | None = None,
    ratio: float | None = None,
    radius: _Radius | None = None,
) -> list[list[_Step]]:
    """Caminos desde ``start`` hasta un nodo meta, en profundidad.

    Un camino termina al llegar a una meta, no pasa dos veces por el mismo nodo, solo atraviesa
    los nodos que ``may_pass`` admite y no cambia de línea más de ``max_changes`` veces. Cada
    enlace esbozado cuenta como una línea, y un baipás o un enlace cargado, como parte de la suya.

    Donde las vías no dejan girar (``_must_reverse``), el camino sigue hasta la estación más
    cercana, invierte la marcha y vuelve (``_excursion``): esos pasos van dentro del camino, y son
    los únicos nodos y tramos que recorre dos veces.
    """

    # Entre dos bifurcaciones solo hay una continuación. Se conservan todos sus pasos y
    # se comprueban los giros también en los nodos intermedios. El origen y las metas
    # cortan el trecho aunque allí solo confluyan dos vías.
    @cache
    def reversal(at: str, incoming: Edge) -> list[_Step] | None:
        out = _excursion(graph, at, incoming, edge_ok, may_pass)
        if out is None or any(n == start or is_goal(n) for _, n in out):
            return None
        return out

    def follow_chain(
        at: str, incoming: Edge | None, edge: Edge
    ) -> tuple[str, list[_Step], int] | None:
        steps: list[_Step] = []
        changes = 0
        while (incoming is None or edge.id != incoming.id) and edge_ok(edge):
            if incoming is not None and _link_turn(graph, at, incoming, edge) == "blocked":
                return None
            nxt = edge.other(at)
            if nxt == start or not (is_goal(nxt) or may_pass(nxt)):
                return None
            edge = _arrival(graph, at, incoming, edge)
            added: list[_Step] = [(edge, nxt)]
            if incoming is not None and _must_reverse(graph, at, incoming, edge):
                out = reversal(at, incoming)
                if out is None or _link_turn(graph, at, out[-1][0], edge) == "blocked":
                    return None
                added = [*out, (edge, nxt)]
            if max_changes is not None:
                last = incoming
                for taken, _ in added:
                    if last is not None and graph.line_key(last) != graph.line_key(taken):
                        changes += 1
                    last = taken
            steps.extend(added)
            neighbors = graph.edges_at(nxt)
            if is_goal(nxt) or len(neighbors) > 2:
                return nxt, steps, changes
            if len(neighbors) != 2:
                return None
            at, incoming = nxt, edge
            edge = neighbors[1] if neighbors[0].id == incoming.id else neighbors[0]
        return None

    # Para comparar dos nodos tenemos una cota inferior sin restricciones.
    # Un trayecto ya encontrado da la cota superior. Al quitar un extremo
    # común la razón entre el largo y el corto nunca disminuye.
    lower = graph.distances_to(destination) if destination is not None else {}
    bound = math.inf
    if destination is not None and start not in lower:
        return []

    @cache
    def continuations(
        at: str, incoming: Edge | None
    ) -> list[tuple[str, list[_Step], int, float, float]]:
        options = []
        for edge in graph.edges_at(at):
            option = follow_chain(at, incoming, edge)
            if option is not None:
                nxt, steps, extra = option
                length = _raw_length(steps)
                options.append((nxt, steps, extra, length, length + lower.get(nxt, 0)))
        if destination is not None:
            options.sort(key=lambda o: o[-1])
        return options

    if detours is not None:
        return _count_detours(graph, start, is_goal, continuations, detours)

    found: list[list[_Step]] = []
    path: list[_Step] = []
    first: dict[tuple[str, ...], float] = {}
    spans = _bypass_spans(graph) if destination is not None and ratio is None else {}

    def record() -> None:
        nonlocal bound
        found.append(path.copy())
        if destination is None:
            # Para los cierres se necesita también el número exacto de rodeos omitidos.
            return
        length = _raw_length(path)
        if ratio is not None:
            if ratio >= 1:
                bound = min(bound, length * ratio + _TIE_KM)
            return
        # Sin filtro de rodeos basta con tener doce alternativas distintas más
        # cortas. Las dos formas de pasar por un baipás cuentan como una sola.
        key = _bypass_key(graph, start, path, spans)
        first[key] = min(length, first.get(key, math.inf))
        if len(first) > MAX_ROUTES:
            del first[max(first, key=first.__getitem__)]
        if len(first) == MAX_ROUTES:
            bound = max(first.values()) + _TIE_KM

    # Volver a un nodo interior exigiría repetir uno de los extremos del trecho.
    visited = {start}
    visits = 0
    passages: _Passages | None = None
    # Una entrada sin salida puede repetirse desde varios ramales. Basta
    # recordar qué nudos ocupados impedían pasar y cuánto se había gastado
    # en cambios y longitud. La cota de distancia solo puede disminuir.
    dead: dict[int, tuple[int, int, float]] = {}

    def visit(
        node: str, previous: Edge | None, changes: int, km: float, prior: int = 0
    ) -> int | None:
        # None indica que se encontró un camino o que no se intentó
        # demostrar el bloqueo. Una máscara de cero vale para cualquier
        # prefijo que llegue con el mismo presupuesto o uno menor.
        nonlocal visits, passages
        visits += 1
        if visits == len(graph.nodes) + 1:
            passages = _passages(start, is_goal, continuations)
        state = -1
        here = occupied = 0
        if passages is not None:
            # Al activar el índice aún quedan llamadas iniciadas sin él.
            if not prior:
                prior = sum(passages.bits[n] for n in visited if n != node)
            here = passages.bits[node]
            occupied = prior | here
            state = passages.index[node, previous]
            blocked = passages.required[state] & prior
            if blocked:
                return blocked
            failed = dead.get(state)
            if failed is not None:
                mask, count, distance = failed
                if count <= changes and distance <= km and prior & mask == mask:
                    return mask
        possible = False
        needed = 0
        for nxt, steps, extra, length, minimum in continuations(node, previous):
            if km + minimum > bound:
                break
            if radius is not None and km + minimum > radius.km + _TIE_KM:
                radius.exceeded = True
                break
            total = changes + extra
            if max_changes is not None and total > max_changes:
                continue
            if nxt in visited:
                if passages is not None:
                    needed |= passages.bits[nxt]
                continue
            path.extend(steps)
            if is_goal(nxt):
                record()
                possible = True
            else:
                visited.add(nxt)
                result = visit(nxt, steps[-1][0], total, km + length, occupied)
                if result is None:
                    possible = True
                else:
                    needed |= result
                visited.remove(nxt)
            del path[-len(steps) :]
        if possible or state == -1:
            return None
        # La entrada ocupa su propio nudo, independientemente del camino anterior.
        needed &= ~here
        dead[state] = needed, changes, km
        return needed

    visit(start, None, 0, 0.0)
    return found


def _round1(value: float) -> float:
    """Redondeo a una décima, con la misma fórmula que el cliente."""
    return math.floor(value * 10 + 0.5) / 10


def _raw_length(steps: list[_Step]) -> float:
    total = 0.0
    for edge, _ in steps:
        total += edge.length_km
    return total


def _time_min(edges: list[Edge]) -> int | None:
    hours = 0.0
    for edge in edges:
        if not edge.speed_kmh:
            return None
        hours += edge.length_km / edge.speed_kmh
    return math.floor(hours * 60 + 0.5)


def _single_track(edges: list[Edge]) -> float:
    total = 0.0
    for edge in edges:
        if edge.tracks == 1:
            total += edge.length_km
    return total


def _route(graph: Graph, start: str, steps: list[_Step]) -> Route:
    # Trechos: aristas seguidas de la misma línea, con sus baipases dentro.
    groups: list[tuple[str, list[_Step]]] = []
    at = start
    for step in steps:
        # Donde se invierte la marcha (el mismo tramo dos veces seguidas) empieza otro trecho,
        # aunque siga por la misma línea: sus kilómetros se suman, no se restan.
        last = groups[-1][1][-1][0] if groups else None
        if (
            last is not None
            and last.id != step[0].id
            and graph.line_key(last) == graph.line_key(step[0])
        ):
            groups[-1][1].append(step)
        else:
            groups.append((at, [step]))
        at = step[1]
    legs: list[RouteLeg] = []
    length = 0.0
    for leg_start, leg_steps in groups:
        edges = [e for e, _ in leg_steps]
        leg_end = leg_steps[-1][1]
        own = edges[0].line_id
        # El trecho es de la línea; si todo él va por un baipás, del baipás.
        line_id = own if all(e.line_id == own for e in edges) else graph.line_key(edges[0])
        # Por una línea, la distancia es la diferencia de sus kilómetros (lo que vaya por un
        # baipás suyo, la de los kilómetros del baipás); un enlace trae la suya.
        if own is not None:
            leg_length = 0.0
            run_line, run_start, at = own, leg_start, leg_start
            for edge, nxt in leg_steps:
                if edge.line_id is not None and edge.line_id != run_line:
                    km = graph.line_km[run_line]
                    leg_length += abs(km[at] - km[run_start])
                    run_line, run_start = edge.line_id, at
                at = nxt
            km = graph.line_km[run_line]
            leg_length += abs(km[at] - km[run_start])
        else:
            leg_length = edges[0].length_km
        length += leg_length
        legs.append(
            RouteLeg(
                line_id=line_id,
                line_name=graph.line_names[line_id] if line_id is not None else SKETCH_NAME,
                from_node_id=leg_start,
                from_name=graph.nodes[leg_start].name,
                to_node_id=leg_end,
                to_name=graph.nodes[leg_end].name,
                length_km=_round1(leg_length),
                time_min=_time_min(edges),
                single_track_km=_round1(_single_track(edges)),
            )
        )
    all_edges = [e for e, _ in steps]
    end = steps[-1][1]
    inner = [graph.nodes[n] for _, n in steps[:-1]]
    return Route(
        from_node_id=start,
        from_name=graph.nodes[start].name,
        to_node_id=end,
        to_name=graph.nodes[end].name,
        length_km=_round1(length),
        time_min=_time_min(all_edges),
        single_track_km=_round1(_single_track(all_edges)),
        line_ids=list(dict.fromkeys(leg.line_id for leg in legs if leg.line_id is not None)),
        legs=legs,
        via=list(
            dict.fromkeys(n.name for n in inner if n.kind == "estacion" and n.rank == "principal")
        ),
        node_ids=[start, *(n for _, n in steps)],
        segment_ids=[e.id for e in all_edges],
        reverse_node_ids=[
            node_id
            for (edge, node_id), (after, _) in itertools.pairwise(steps)
            if edge.id == after.id
            or _link_turn(graph, node_id, edge, after) == "reversal"
            or (
                graph.nodes[node_id].kind == "estacion"
                and _reversal_pair(graph, node_id, edge, after)
            )
        ],
    )


def route_along(graph: Graph, start: str, segment_ids: Iterable[str]) -> Route:
    """El recorrido que sale de ``start`` y sigue esos tramos en ese orden, con lo que cuesta.

    Sirve para medir un camino ya conocido (el de un tren, por ejemplo) con la misma vara que
    los que encuentra ``find_routes``.
    """
    if start not in graph.nodes:
        raise ScenarioError(f"No hay ningún nodo con id {start}")
    steps: list[_Step] = []
    at = start
    for segment_id in segment_ids:
        edge = graph.edge(segment_id)
        if edge is None:
            raise ScenarioError(f"No hay ningún tramo con id {segment_id}")
        if at not in (edge.a, edge.b):
            raise ScenarioError(f"El tramo {segment_id} no sale de {at}")
        at = edge.other(at)
        steps.append((edge, at))
    if not steps:
        raise ScenarioError("Un recorrido necesita al menos un tramo")
    return _route(graph, start, steps)


def _sorted(found: list[tuple[str, list[_Step]]]) -> list[tuple[str, list[_Step]]]:
    """Del más corto al más largo; a igual longitud, por los tramos que recorre."""
    return sorted(found, key=lambda f: (_raw_length(f[1]), [e.id for e, _ in f[1]]))


def _bypass_key(
    graph: Graph,
    start: str,
    steps: list[_Step],
    spans: dict[str, list[tuple[str, str, str]]],
) -> tuple[str, ...]:
    """La misma marca en el baipás y en el recorrido completo por su línea."""
    if not spans:
        return tuple(e.id for e, _ in steps)
    key: list[str] = []
    node = start
    i = 0
    while i < len(steps):
        edge, nxt = steps[i]
        # Solo puede empezar en una de las dos bifurcaciones. Se conserva
        # el orden de los baipases si varios comparten la misma entrada.
        for parent, far, tag in spans.get(node, ()):
            if graph.line_key(edge) != parent:
                continue
            j = i
            while j < len(steps) and steps[j][0].line_id == edge.line_id:
                if steps[j][1] == far:
                    break
                j += 1
            else:
                continue
            key.append(tag)
            node = far
            i = j + 1
            break
        else:
            key.append(edge.id)
            node = nxt
            i += 1
    return tuple(key)


def _bypass_spans(graph: Graph) -> dict[str, list[tuple[str, str, str]]]:
    spans: dict[str, list[tuple[str, str, str]]] = {}
    for parent, a, b in graph.bypass_spans():
        tag = f"~{parent}:{a}:{b}"
        spans.setdefault(a, []).append((parent, b, tag))
        spans.setdefault(b, []).append((parent, a, tag))
    return spans


def _without_bypass_twins(
    graph: Graph, ordered: list[tuple[str, list[_Step]]]
) -> Iterator[tuple[str, list[_Step]]]:
    """De los caminos que solo cambian un baipás por lo que rodea, el primero (el más corto)."""
    seen: set[tuple[str, ...]] = set()
    spans = _bypass_spans(graph)
    for start, steps in ordered:
        key = (start, *_bypass_key(graph, start, steps, spans))
        if key not in seen:
            seen.add(key)
            yield start, steps


def _station_arms(graph: Graph, own: list[_Step], direct: list[_Step]) -> bool:
    """Las partes distintas son exactamente el enlace y el paso por sus dos brazos con inversión."""
    if not direct or not graph.link_reversal_at:
        return False
    link = direct[0][0].line_id
    if (
        link is None
        or link not in graph.link_reversal_at
        or any(edge.line_id != link for edge, _ in direct)
    ):
        return False
    sides = graph.link_sides()
    return (
        all(sides.get(edge.id, {}).get(link) in (1, 2) for edge, _ in own)
        and len({edge.id for edge, _ in own}) == len(own)
        and any(
            _link_turn(graph, at, edge, after) == "reversal"
            for (edge, at), (after, _) in itertools.pairwise(own)
        )
    )


def _via_branch_station(graph: Graph, own: list[_Step], direct: list[_Step]) -> bool:
    """Dos brazos de un triángulo con ida y vuelta a una estación más allá de la aguja.

    El trayecto corto evita la aguja por el tercer lado. En el largo la inversión
    debe haberse declarado para este par de brazos y haberse recorrido de verdad.
    """
    if not direct or len(own) < 4:
        return False
    sides = graph.link_sides()
    for link, side in sides.get(direct[0][0].id, {}).items():
        if side == 0 or any(sides.get(e.id, {}).get(link) != side for e, _ in direct):
            continue
        arms = [(i, e, n) for i, (e, n) in enumerate(own) if link in sides.get(e.id, {})]
        if {sides[e.id][link] for _, e, _ in arms} != {0, 3 - side}:
            continue
        for (i, before, at), (j, after, _) in itertools.pairwise(arms):
            if j <= i + 2 or own[j - 1][1] != at or not _reversal_pair(graph, at, before, after):
                continue
            via = [e.id for e, _ in own[i + 1 : j]]
            if len(arms) + len(via) == len(own) and len(via) % 2 == 0 and via == via[::-1]:
                return True
    return False


def _via_link_station(graph: Graph, own: list[_Step], direct: list[_Step]) -> bool:
    """El enlace frente a una ida y vuelta a la estación que declara, aunque no forme triángulo.

    El de San Jerónimo sale de otro enlace y se incorpora a la línea de Huelva. Sus dos brazos se
    juntan antes de Santa Justa, así que el tren entra y sale de la estación por la misma vía.
    """
    if not direct or len({edge.line_id for edge, _ in direct}) != 1:
        return False
    station = graph.link_reversal_at.get(direct[0][0].line_id or "")
    nodes = [n for _, n in own]
    if station is None or nodes.count(station) != 1:
        return False
    at = nodes.index(station)
    reach = 0
    while at - reach > 0 and at + reach + 1 < len(nodes):
        if nodes[at - reach - 1] != nodes[at + reach + 1]:
            break
        reach += 1
    return reach > 0 and len(set(nodes)) == len(nodes) - reach


def _strays(
    steps: list[_Step],
    shorter: list[_Step],
    max_ratio: float,
    comparison_graph: Graph | None = None,
) -> bool:
    """Si un camino se aparta de otro más corto y da un rodeo desproporcionado hasta reencontrarlo.

    Se quitan los tramos que los dos comparten al principio y al final y se compara lo que queda
    de cada uno: el camino se descarta si su parte propia mide más de ``max_ratio`` veces la del
    corto. Sin tramos comunes es la comparación de las dos longitudes enteras. Vale igual en los
    dos sentidos. Si el comparador enfrenta el enlace a su estación con inversión, mide el viaje
    completo; en los rodeos de cierre se sigue midiendo siempre la parte distinta.
    """
    shared = min(len(steps), len(shorter))
    head = 0
    while head < shared and steps[head][0].id == shorter[head][0].id:
        head += 1
    tail = 0
    while tail < shared - head and steps[-1 - tail][0].id == shorter[-1 - tail][0].id:
        tail += 1
    own_steps = steps[head : len(steps) - tail]
    other_steps = shorter[head : len(shorter) - tail]
    if _raw_length(own_steps) <= _raw_length(other_steps) * max_ratio:
        return False
    if comparison_graph is not None and (
        _station_arms(comparison_graph, own_steps, other_steps)
        or _via_branch_station(comparison_graph, own_steps, other_steps)
        or _via_link_station(comparison_graph, own_steps, other_steps)
    ):
        # Al comparar el enlace con su estación, se conserva el tope sobre el viaje completo.
        return _raw_length(steps) > _raw_length(shorter) * max_ratio
    return True


def find_routes(
    graph: Graph,
    from_node_id: str,
    to_node_id: str,
    scenario: Scenario | None = None,
    *,
    max_changes: int | None = DEFAULT_MAX_CHANGES,
    max_ratio: float | None = DEFAULT_MAX_RATIO,
) -> list[Route]:
    """Recorridos distintos entre dos nodos con la red del escenario, del más corto al más largo.

    Son los caminos que no pasan dos veces por el mismo nodo (salvo la ida y vuelta a una estación
    para invertir la marcha donde las vías no dejan girar, ``_excursion``), cambian de línea como mucho
    ``max_changes`` veces (``None``, sin tope) y no dan un rodeo de más de ``max_ratio`` veces
    respecto a otro más corto, medido donde se apartan de él (``_strays``; ``None``, sin descartar
    ninguno por largo). Un baipás es parte de su línea: de los caminos que solo se distinguen por
    ir por él o por la estación que rodea queda el más corto, y cuenta como un recorrido. Un
    enlace también es parte de su línea. Puede admitir una inversión declarada en la estación
    que une los dos brazos de su triángulo.
    """
    for node_id in (from_node_id, to_node_id):
        if node_id not in graph.nodes:
            raise ScenarioError(f"No hay ningún nodo con id {node_id}")
    if from_node_id == to_node_id:
        return []
    g = graph.apply(scenario) if scenario is not None else graph
    # Empezar cerca evita que una primera rama muy larga consuma toda la memoria.
    # Cada pasada enumera todos los candidatos hasta el radio, incluidos los empates.
    # Los posteriores no afectan a los ya aceptados. Si faltan, ampliamos sin tope.
    lower = g.distances_to(to_node_id)
    # La salida de Plasencia de Jalón multiplica los caminos largos por el Ebro.
    # Probar primero un 25 % de margen sobre la cota inferior. Cuando no basta,
    # retomar los mismos radios de búsqueda, sin cambiar el límite de rodeo.
    minimum = lower.get(from_node_id, 0.0)
    regular = max(1.0, minimum * 2)
    radius = _Radius(max(1.0, minimum * 1.25))
    while True:
        radius.exceeded = False
        found = [
            (from_node_id, steps)
            for steps in _walk(
                g,
                from_node_id,
                lambda n: n == to_node_id,
                lambda n: True,
                lambda e: True,
                max_changes,
                destination=to_node_id,
                ratio=max_ratio,
                radius=radius,
            )
        ]
        kept: list[tuple[str, list[_Step]]] = []
        for start, steps in _without_bypass_twins(g, _sorted(found)):
            if max_ratio is not None and any(
                _strays(steps, other, max_ratio, g) for _, other in kept
            ):
                continue
            kept.append((start, steps))
            # Un candidato posterior solo se compara con los anteriores. Ya no puede cambiar la lista.
            if len(kept) == MAX_ROUTES:
                break
        if not radius.exceeded or len(kept) == MAX_ROUTES:
            break
        if (
            kept
            and max_ratio is not None
            and max_ratio >= 1
            and _raw_length(kept[0][1]) * max_ratio <= radius.km
        ):
            break
        radius.km = regular if radius.km < regular else radius.km * 2
    return [_route(g, start, steps) for start, steps in kept]


#: Holgura, en kilómetros, con la que dos caminos se dan por igual de largos al buscar el más
#: corto: muy por encima del error de sumar decimales y muy por debajo de cualquier tramo.
_TIE_KM = 1e-9


def _shortest_walk(
    graph: Graph,
    start: str,
    goal: str,
    max_changes: int | None,
    lower: dict[str, float],
) -> list[_Step] | None:
    """El camino más corto de ``start`` a ``goal`` con las reglas de ``_walk``, sin enumerar los demás.

    Es una búsqueda del camino más corto sobre el par (nodo, tramo por el que se llega), porque lo
    que un camino puede hacer en un nodo depende del tramo por el que llegó (el triángulo de un
    enlace); con ``max_changes`` el estado lleva además los cambios de línea hechos. ``lower`` es
    lo menos que queda desde cada nodo hasta el destino (``Graph.distances_to``): con ello la
    búsqueda va hacia el destino en vez de abrirse en todas direcciones. El orden es el de ``_sorted``: la longitud y, a igualdad, la lista de tramos. Lo
    único que no impide es pasar dos veces por un nodo: quien la llama lo comprueba
    (``shortest_route``).
    """
    #: Longitud más lo que queda como mínimo, tramos recorridos (la lista es única), longitud,
    #: cambios de línea hechos (solo se cuentan si hay tope) y el nodo al que se ha llegado.
    queue: list[tuple[float, tuple[str, ...], float, int, str, str]] = [
        (0.0, (), 0.0, 0, start, "")
    ]
    settled: dict[tuple[str, str | None, int, str], tuple[float, tuple[str, ...]]] = {}
    best: tuple[float, tuple[str, ...]] | None = None
    while queue:
        reach, ids, length, changes, node_id, group = heapq.heappop(queue)
        if best is not None and reach > best[0] + _TIE_KM:
            break
        previous = graph.edge(ids[-1]) if ids else None
        if previous is not None and group:
            previous = replace(previous, arrival_group=group)
        state = (node_id, previous.id if previous is not None else None, changes, group)
        # Sumar la cota hasta el destino puede hacer que dos prefijos con
        # distancias distintas empaten en la cola. En Montijo la diferencia
        # es de una unidad del último decimal. Se conserva el mejor prefijo
        # según el mismo orden que usa la enumeración completa.
        candidate = (length, ids)
        earlier = settled.get(state)
        if earlier is not None and earlier <= candidate:
            continue
        settled[state] = candidate
        if node_id == goal and ids:
            # No se para en la primera llegada: otra igual de larga puede ir antes por sus tramos.
            if best is None or (length, ids) < best:
                best = (length, ids)
            continue
        for edge in graph.edges_at(node_id):
            added: Sequence[_Step] = ((edge, edge.other(node_id)),)
            if previous is not None:
                if (
                    edge.id == previous.id
                    or _link_turn(graph, node_id, previous, edge) == "blocked"
                ):
                    continue
                if _must_reverse(graph, node_id, previous, edge):
                    key = ("excursion", node_id, previous.id, group)
                    if key not in graph._memo:
                        graph._memo[key] = _excursion(
                            graph, node_id, previous, lambda e: True, lambda n: True
                        )
                    excursion: list[_Step] | None = graph._memo[key]
                    if (
                        excursion is None
                        or _link_turn(graph, node_id, excursion[-1][0], edge) == "blocked"
                    ):
                        continue
                    added = (*excursion, *added)
            total = changes
            km = length
            more: list[str] = []
            before = previous
            for taken, _ in added:
                if (
                    max_changes is not None
                    and before is not None
                    and graph.line_key(before) != graph.line_key(taken)
                ):
                    total += 1
                before = taken
                km += taken.length_km
                more.append(taken.id)
            if max_changes is not None and total > max_changes:
                continue
            nxt = added[-1][1]
            arrival = _arrival(graph, node_id, previous, edge)
            heapq.heappush(
                queue, (km + lower[nxt], (*ids, *more), km, total, nxt, arrival.arrival_group)
            )
    if best is None:
        return None
    steps: list[_Step] = []
    at = start
    for edge_id in best[1]:
        walked = graph.edge(edge_id)
        assert walked is not None
        at = walked.other(at)
        steps.append((walked, at))
    return steps


def shortest_route(
    graph: Graph,
    from_node_id: str,
    to_node_id: str,
    scenario: Scenario | None = None,
    *,
    max_changes: int | None = DEFAULT_MAX_CHANGES,
) -> Route | None:
    """El recorrido más corto entre dos nodos con la red del escenario, o ``None`` si no hay ninguno.

    Es el primero de ``find_routes`` con ``max_ratio=None``, sin enumerar los demás: sirve a quien
    solo quiere el más corto y lo pide miles de veces (``oniel.analysis.criticality``).
    """
    for node_id in (from_node_id, to_node_id):
        if node_id not in graph.nodes:
            raise ScenarioError(f"No hay ningún nodo con id {node_id}")
    if from_node_id == to_node_id:
        return None
    g = graph.apply(scenario) if scenario is not None else graph

    def simple(steps: list[_Step]) -> bool:
        nodes = _main_nodes(from_node_id, steps)
        return len(set(nodes)) == len(nodes)

    def changes(steps: list[_Step]) -> int:
        return sum(g.line_key(a) != g.line_key(b) for (a, _), (b, _) in itertools.pairwise(steps))

    # Lo menos que queda hasta el destino desde cada nodo, sin reglas de giro. Si el origen no
    # está, no hay camino de ninguna clase y no hace falta buscarlo.
    lower = g.distances_to(to_node_id)
    if from_node_id not in lower:
        return None
    # Sin tope primero: si el más corto de todos cumple el tope, es también el más corto con tope.
    steps = _shortest_walk(g, from_node_id, to_node_id, None, lower)
    if steps is None:
        return None
    if max_changes is not None and simple(steps) and changes(steps) > max_changes:
        steps = _shortest_walk(g, from_node_id, to_node_id, max_changes, lower)
        if steps is None:
            return None
    if not simple(steps):
        # Al cerrar un brazo de un enlace, la vuelta más corta puede repetir un nudo.
        # Entre los caminos simples basta el primero por longitud e identificadores.
        # Acotar en la mejor distancia conserva los empates sin buscar doce variantes.
        candidates = _walk(
            g,
            from_node_id,
            lambda n: n == to_node_id,
            lambda n: True,
            lambda e: True,
            max_changes,
            destination=to_node_id,
            ratio=1.0,
        )
        if not candidates:
            return None
        steps = min(candidates, key=lambda path: (_raw_length(path), [e.id for e, _ in path]))
    return _route(g, from_node_id, steps)


def _along(graph: Graph, line_id: str, a: str, b: str) -> list[_Step]:
    """Los tramos de la línea entre dos de sus nodos, en el sentido en que crecen sus kilómetros."""
    km = graph.line_km[line_id]
    lo, hi = km[a], km[b]
    steps: list[tuple[float, _Step]] = []
    for edge in graph.edges:
        if edge.line_id != line_id or edge.a not in km or edge.b not in km:
            continue
        near, far = sorted((edge.a, edge.b), key=lambda n: km[n])
        if km[near] >= lo and km[far] <= hi:
            steps.append((km[near], (edge, far)))
    return [step for _, step in sorted(steps, key=lambda s: s[0])]


def _reachable_from_reentry(graph: Graph, line_id: str, after: set[str]) -> set[str]:
    """Nodos conectados con alguna vuelta posterior al cierre sin atravesar su línea.

    Desde cada posible vuelta se recorren las vías exteriores. Al tocar la línea se marca
    el nodo como posible salida y se detiene ese ramal. Los giros se comprueban en _walk.
    """
    km = graph.line_km[line_id]
    reachable = set(after)
    pending = list(after)
    while pending:
        node = pending.pop()
        for edge in graph.edges_at(node):
            if edge.line_id == line_id:
                continue
            neighbor = edge.other(node)
            if neighbor not in reachable:
                reachable.add(neighbor)
                if neighbor not in km:
                    pending.append(neighbor)
    return reachable


@dataclass(frozen=True)
class _DetourSelection:
    line_id: str
    departures: list[str]
    arrivals: set[str]
    scenario: Scenario
    ratio: float | None
    limited: list[tuple[str, list[_Step]]]
    shortest: list[tuple[str, list[_Step]]]
    total: int


def closure_detours(
    graph: Graph,
    segment_id: str,
    scenario: Scenario | None = None,
    *,
    max_ratio: float | None = DEFAULT_MAX_RATIO,
) -> ClosureDetours:
    """Rodeos que salvan el tramo ``segment_id`` cerrado, del más corto al más largo.

    Un rodeo sale de la línea del tramo en un nodo situado antes del cierre, no vuelve a tocarla
    hasta un nodo situado después y no usa ninguno de sus tramos. Al no pasar por nodos
    intermedios de la línea, cada rodeo es el más ceñido al tramo de los que siguen su camino.
    El resto del escenario (otros cierres, enlaces, velocidades) se aplica también.

    Como en ``find_routes``, se descarta el rodeo desproporcionado respecto a otro más corto
    (``max_ratio``; ``None``, sin descartar ninguno). Dos rodeos pueden salir de la línea y
    volver a ella en nodos distintos, así que para compararlos se completa cada uno con los
    tramos de la propia línea hasta cubrir el mismo trecho, del nodo de salida más temprano al
    de vuelta más tardío, y se les aplica la misma regla (``_strays``). El más corto se conserva
    siempre, mida lo que mida: que exista otro camino es parte de la respuesta. ``omitted`` cuenta
    los que se dejan fuera, para que quien consulta sepa que los hay.
    """
    closed = graph.edge(segment_id)
    if closed is None or closed.line_id is None:
        raise ScenarioError(f"No hay ningún tramo con id {segment_id}")
    line_id = closed.line_id
    km = graph.line_km[line_id]
    lo, hi = sorted((km[closed.a], km[closed.b]))
    current = scenario or Scenario()
    g = graph.apply(current.with_closures([segment_id]))
    after = {n for n in km if km[n] >= hi}
    reachable = _reachable_from_reentry(g, line_id, after)
    # Las salidas conectadas a alguna vuelta, de la más cercana al cierre a la más lejana.
    before = sorted((n for n in km if n in reachable and km[n] <= lo), key=lambda n: -km[n])
    outside = reachable.difference(km)
    # El rodeo no usa ningún tramo de la línea cerrada, ni para invertir la
    # marcha. Si las salidas y las vueltas posibles son las mismas, da igual
    # en qué tramo intermedio esté el corte. Una vuelta exige una vía exterior.
    arrivals = {n for n in after if any(e.line_id != line_id for e in g.edges_at(n))}
    selection: _DetourSelection | None = graph._memo.get("detours")
    if (
        selection is None
        or selection.line_id != line_id
        or selection.departures != before
        or selection.arrivals != arrivals
        or selection.scenario != current
        or (max_ratio is not None and selection.ratio != max_ratio)
    ):
        selection = _select_detours(
            graph, g, line_id, before, arrivals, outside, current, max_ratio
        )
        # Solo la última selección y como máximo dos listas de MAX_ROUTES.
        # Las respuestas se construyen de nuevo para que no compartan objetos mutables.
        graph._memo["detours"] = selection
    listed = selection.shortest if max_ratio is None else selection.limited
    return ClosureDetours(
        detours=[
            Detour(
                route=_route(g, start, steps),
                closed_line_length_km=_round1(km[steps[-1][1]] - km[start]),
            )
            for start, steps in listed
        ],
        omitted=selection.total - len(listed),
    )


@dataclass
class _DetourCount:
    """Límites comunes a todas las salidas posibles de la línea cerrada."""

    limit: float | None
    line_length: float
    total: int = 0
    shortest: float = math.inf
    bound: float = math.inf
    first: list[float] = field(default_factory=list)
    choices: list[tuple[float, str, Callable[[], list[list[_Step]]]]] = field(default_factory=list)

    def consider(self, km: float, new: bool) -> bool:
        if km > self.bound:
            return False
        self.shortest = min(self.shortest, km)
        if new:
            if len(self.first) < MAX_ROUTES:
                heapq.heappush(self.first, -km)
            elif km < -self.first[0]:
                heapq.heapreplace(self.first, -km)
        if len(self.first) == MAX_ROUTES:
            # El más corto siempre se conserva. Al completar las rutas hasta
            # los mismos extremos, solo puede crecer en la longitud de la línea.
            # Quitar un prefijo o sufijo compartido solo aumenta la razón.
            # Se guardan también los doce primeros para la vista sin filtro.
            upper = (
                0.0
                if self.limit is None
                else max(1.0, self.limit) * (self.shortest + self.line_length)
            )
            # Los trechos se suman por grupos. En el margen se compara de
            # nuevo tramo a tramo con el mismo orden y precisión de siempre.
            bound = max(-self.first[0], upper)
            self.bound = bound + max(1.0, bound) * _TIE_KM
        return True


# Un carácter identifica un paso dirigido, incluidos los que vuelven por la
# misma vía. Se puede concatenar un trecho entero sin copiar la lista de tramos.
class _DetourCodes:
    def __init__(self, graph: Graph):
        self.steps = [(e, n) for e in graph.edges for n in (e.a, e.b)]
        # El ancho de llegada decide qué salida tomar. El mismo tramo recorrido
        # en el mismo sentido conserva su código con cualquiera de los dos anchos.
        self.symbols = {(edge.id, nxt): chr(i) for i, (edge, nxt) in enumerate(self.steps)}
        spans = _bypass_spans(graph)
        self.starts: dict[str, list[tuple[str, str]]] = {}
        tags: dict[str, str] = {}
        for index, (edge, nxt) in enumerate(self.steps):
            symbol = chr(index)
            for parent, far, tag in spans.get(edge.other(nxt), ()):
                if graph.line_key(edge) == parent:
                    token = tags.setdefault(tag, chr(len(self.steps) + len(tags)))
                    self.starts.setdefault(symbol, []).append((far, token))

    def twin(self, path: str, entries: list[int]) -> str:
        """La misma clave que en _bypass_key. Solo guarda las que sustituyen un paso completo."""
        key = ""
        after = 0
        for i in entries:
            if i < after:
                continue
            line = self.steps[ord(path[i])][0].line_id
            for far, token in self.starts[path[i]]:
                for j in range(i, len(path)):
                    edge, node = self.steps[ord(path[j])]
                    if edge.line_id != line:
                        break
                    if node == far:
                        key += path[after:i] + token
                        after = j + 1
                        break
                if after > i:
                    break
        return key + path[after:] if after else ""


# Índice de llegada (−1 para una meta), pasos, longitud y entradas de baipás.
_Option = tuple[int, str, float, list[int]]


_Entry = tuple[str, Edge | None]
_Continuations = Callable[[str, Edge | None], list[tuple[str, list[_Step], int, float, float]]]


@dataclass
class _Passages:
    index: dict[_Entry, int]
    bits: dict[str, int]
    required: list[int]


def _passages(
    start: str, is_goal: Callable[[str], bool], continuations: _Continuations
) -> _Passages:
    """Bifurcaciones por las que es forzoso pasar para llegar a una meta.

    Cada entrada puede tener giros distintos. Todas las entradas al mismo
    nodo comparten un bit para que no se vuelva por una rama diferente.
    En cada entrada se cruzan los conjuntos de sus posibles continuaciones.
    La meta no exige pasar por otra bifurcación. Los ciclos sin salida
    conservan todos los bits a uno y se descartan en la primera visita.
    """
    states: list[_Entry] = [(start, None)]
    index = {states[0]: 0}
    paths: list[list[int]] = []
    bits: dict[str, int] = {}
    for node, previous in states:
        bits.setdefault(node, 1 << len(bits))
        outgoing = []
        for nxt, steps, _, _, _ in continuations(node, previous):
            if is_goal(nxt):
                outgoing.append(-1)
                continue
            entry = (nxt, steps[-1][0])
            if entry not in index:
                index[entry] = len(states)
                states.append(entry)
            outgoing.append(index[entry])
        paths.append(outgoing)
    required = [-1] * len(paths) + [0]
    # Una rama que solo puede llegar si vuelve por el nudo de partida no
    # pertenece a ningún camino simple. Al excluirla puede hacerse forzoso
    # otro nudo más atrás. El filtro solo se aplica tras estabilizar las máscaras.
    while True:
        changed = True
        while changed:
            changed = False
            for state in reversed(range(len(paths))):
                mask = -1
                for target in paths[state]:
                    mask &= required[target]
                mask |= bits[states[state][0]]
                if required[state] != mask:
                    required[state] = mask
                    changed = True
        removed = False
        for state, (node, _) in enumerate(states):
            choices = paths[state]
            viable = [target for target in choices if not required[target] & bits[node]]
            if len(viable) != len(choices):
                paths[state] = viable
                removed = True
        if not removed:
            break
        required = [-1] * len(paths) + [0]
    return _Passages(index, bits, required)


class _Languages:
    """Un nodo de prefijos por conjunto distinto de continuaciones.

    El vacío (0) no admite nada y la hoja (1) admite la cadena vacía.
    Las ramas con igual primer paso se unen recursivamente. Los itinerarios
    gemelos quedan en una sola hoja, sin guardar todas sus cadenas completas.
    """

    def __init__(self, codes: _DetourCodes):
        self.codes = codes
        self.values: list[tuple[tuple[str, int], ...]] = [(), (("", 1),)]
        self.ids = {x: i for i, x in enumerate(self.values)}
        self.size = [0, 1]
        self.combined: dict[tuple[int, int], int] = {}
        self.emissions: dict[tuple[str, bool], tuple[str, str]] = {}

    def pack(self, items: tuple[tuple[str, int], ...]) -> int:
        if (existing := self.ids.get(items)) is not None:
            return existing
        key = len(self.values)
        self.values.append(items)
        self.ids[items] = key
        self.size.append(sum(self.size[child] for _, child in items))
        return key

    def union(self, a: int, b: int) -> int:
        if not a or a == b:
            return b
        if not b:
            return a
        key = (a, b) if a < b else (b, a)
        if key in self.combined:
            return self.combined[key]
        items = dict(self.values[a])
        for token, other in self.values[b]:
            items[token] = self.union(items.get(token, 0), other)
        result = self.pack(tuple(sorted(items.items())))
        self.combined[key] = result
        return result

    def prepend(self, chunk: str, tail: int) -> int:
        for token in reversed(chunk):
            tail = self.pack(((token, tail),))
        return tail

    def emit(self, chunk: str, final: bool) -> tuple[str, str]:
        key = chunk, final
        if key in self.emissions:
            return self.emissions[key]
        result = self._emit(chunk, final)
        self.emissions[key] = result
        return result

    def _emit(self, chunk: str, final: bool) -> tuple[str, str]:
        # La entrada a un baipás puede estar en un trecho y la salida en otro.
        # Se espera hasta saber si se sustituye el paso por la misma marca.
        prefix = ""
        i = 0
        while i < len(chunk):
            first = chunk[i]
            for far, token in self.codes.starts.get(first, ()):
                line = self.codes.steps[ord(first)][0].line_id
                j = i
                while j < len(chunk) and self.codes.steps[ord(chunk[j])][0].line_id == line:
                    if self.codes.steps[ord(chunk[j])][1] == far:
                        break
                    j += 1
                else:
                    if j == len(chunk) and not final:
                        return prefix, chunk[i:]
                    continue
                prefix += token
                i = j + 1
                break
            else:
                prefix += first
                i += 1
        return prefix, ""


# Índice de la continuación, pasos dirigidos, longitud y entradas de baipás.
_Suffix = tuple[tuple[int, str, float, list[int]], ...]


def _suffixes(
    paths: list[list[_Option]], here: list[int], required: list[int]
) -> tuple[list[_Suffix], int]:
    """Reúne las continuaciones idénticas de varios prefijos.

    Cada estado guarda solo los nudos del prefijo que pueden impedir una
    continuación. Si no hay salida, basta recordar qué ocupaciones la impiden.
    Una rama ya resuelta no depende del baipás ni de la distancia del prefijo.
    """
    stack: list[_Suffix] = [()]
    lookup: dict[tuple[int, tuple[int, ...]], int] = {}
    states: list[list[tuple[int, int, int]]] = [[] for _ in paths]
    dead = [-1] * len(paths)

    def build(state: int, used: int) -> tuple[int, int]:
        used |= here[state]
        memo = states[state]
        for mask, value, index in memo:
            if used & mask == value:
                return mask, index
        needed = 0
        children: list[int] = []
        any_child = False
        for target, _, _, _ in paths[state]:
            child = -1
            blocked = used & required[target]
            if blocked:
                # Un solo nudo ocupado ya impide la continuación.
                needed |= blocked & -blocked
                child = 0
            elif target != -1:
                if used & dead[target] == dead[target]:
                    needed |= dead[target]
                    child = 0
                else:
                    interest, child = build(target, used)
                    needed |= interest
                    if child:
                        needed |= required[target]
            children.append(child)
            any_child |= child != 0
        needed &= ~here[state]
        if not any_child:
            dead[state] = needed
            return needed, 0
        key = state, tuple(children)
        if key not in lookup:
            lookup[key] = len(stack)
            stack.append(
                tuple(
                    (child, chunk, length, marks)
                    for child, (_, chunk, length, marks) in zip(children, paths[state], strict=True)
                    if child
                )
            )
        index = lookup[key]
        memo.insert(0, (needed, used & needed, index))
        if len(memo) > 12:
            memo.pop()
        return needed, index

    _, root = build(0, 0)
    return stack, root


def _all_detours(codes: _DetourCodes, suffixes: list[_Suffix], root: int) -> int:
    lang = _Languages(codes)
    memo: dict[tuple[int, str], int] = {}

    def visit(state: int, pending: str) -> int:
        key = state, pending
        if key in memo:
            return memo[key]
        result = 0
        for target, chunk, _, _ in suffixes[state]:
            prefix, partial = lang.emit(pending + chunk, target == -1)
            child = 1 if target == -1 else visit(target, partial)
            result = lang.union(result, lang.prepend(prefix, child))
        memo[key] = result
        return result

    return lang.size[visit(root, "")]


def _count_detours(
    graph: Graph,
    start: str,
    is_goal: Callable[[str], bool],
    continuations: _Continuations,
    tally: _DetourCount,
) -> list[list[_Step]]:
    """Cuenta todos los rodeos. Materializa solo los que aún podrían mostrarse."""
    codes = _DetourCodes(graph)
    passages = _passages(start, is_goal, continuations)
    paths: list[list[_Option]] = []
    here: list[int] = []
    for node, previous in passages.index:
        here.append(passages.bits[node])
        outgoing: list[_Option] = []
        for nxt, steps, _, length, _ in continuations(node, previous):
            target = -1 if is_goal(nxt) else passages.index[nxt, steps[-1][0]]
            chunk = "".join(codes.symbols[edge.id, end] for edge, end in steps)
            marks = [i for i, c in enumerate(chunk) if c in codes.starts]
            outgoing.append((target, chunk, length, marks))
        paths.append(outgoing)
    suffixes, root = _suffixes(paths, here, passages.required)
    if not root:
        return []
    size = _all_detours(codes, suffixes, root)
    # Los hijos se construyen antes que sus padres, con la meta en -1.
    lower = [math.inf] * len(suffixes) + [0.0]
    ordered: list[list[_Option]] = [[]]
    for index in range(1, len(suffixes)):
        options = sorted(suffixes[index], key=lambda t: t[2] + lower[t[0]])
        ordered.append(options)
        lower[index] = options[0][2] + lower[options[0][0]]
    seen: set[str] = set()
    entries: list[int] = []
    found: list[list[_Step]] = []
    tally.total += size

    def visit(state: int, km: float, path: str) -> None:
        for target, chunk, length, marks in ordered[state]:
            cost = km + length
            if cost + lower[target] > tally.bound:
                break
            if marks:
                for index in marks:
                    entries.append(len(path) + index)
            if target == -1:
                raw = path + chunk
                key = codes.twin(raw, entries) if entries else ""
                new = not key or key not in seen
                if key:
                    seen.add(key)
                if tally.consider(cost, new):
                    found.append([codes.steps[ord(c)] for c in raw])
            else:
                visit(target, cost, path + chunk)
            if marks:
                del entries[-len(marks) :]

    def collect() -> list[list[_Step]]:
        visit(root, 0.0, "")
        return found

    # La salida más próxima al cierre puede exigir un rodeo de más de
    # mil kilómetros. Antes de materializarla se comparan todas las salidas.
    tally.choices.append((lower[root], start, collect))
    return []


def _select_detours(
    graph: Graph,
    g: Graph,
    line_id: str,
    before: list[str],
    arrivals: set[str],
    outside: set[str],
    current: Scenario,
    max_ratio: float | None,
) -> _DetourSelection:
    km = graph.line_km[line_id]
    tally = _DetourCount(max_ratio, sum(e.length_km for e in graph.edges if e.line_id == line_id))
    for start in before:
        _walk(
            g,
            start,
            lambda n: n in arrivals,
            lambda n: n in outside,
            lambda e: e.line_id != line_id,
            None,
            tally,
        )
    found = [
        (origin, steps)
        for _, origin, collect in sorted(tally.choices, key=lambda item: item[0])
        for steps in collect()
    ]
    tally.choices.clear()
    found = list(_without_bypass_twins(g, _sorted(found)))
    ordered = found
    if max_ratio is not None:

        @cache
        def along(a: str, b: str) -> list[_Step]:
            return _along(graph, line_id, a, b)

        def whole(start: str, steps: list[_Step], first: str, last: str) -> list[_Step]:
            end = steps[-1][1]
            return [
                *along(first, start),
                *steps,
                *along(end, last),
            ]

        kept: list[tuple[str, list[_Step]]] = []
        for start, steps in ordered:
            end = steps[-1][1]
            strays = False
            for other_start, other_steps in kept:
                first = min(start, other_start, key=lambda n: km[n])
                last = max(end, other_steps[-1][1], key=lambda n: km[n])
                if _strays(
                    whole(start, steps, first, last),
                    whole(other_start, other_steps, first, last),
                    max_ratio,
                ):
                    strays = True
                    break
            if not strays:
                kept.append((start, steps))
                if len(kept) == MAX_ROUTES:
                    break
        ordered = kept
    return _DetourSelection(
        line_id,
        before,
        arrivals,
        current.model_copy(deep=True),
        max_ratio,
        ordered[:MAX_ROUTES],
        found[:MAX_ROUTES],
        tally.total,
    )
