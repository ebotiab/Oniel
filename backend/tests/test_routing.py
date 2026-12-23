"""Grafo de rutas y escenarios, sobre la red de la instantánea del visor (la misma que importa la base)."""

from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from oniel.domain.schemas import LineSummary, NetworkIndexOut, NodeIndexOut, SegmentOut
from oniel.routing import (
    DEFAULT_MAX_CHANGES,
    DEFAULT_MAX_RATIO,
    Graph,
    Route,
    Scenario,
    ScenarioError,
    SketchLink,
    SpeedChange,
    build_graph,
    closure_detours,
    find_routes,
    shortest_route,
)
from oniel.routing.graph import MAX_ROUTES, Detour, Edge, GraphNode, _walk
from oniel.sim.closure import alternatives

REPO = Path(__file__).resolve().parents[2]
#: El índice de la instantánea lleva todas las líneas, nodos y tramos: el grafo entero.
SNAPSHOT = REPO / "frontend" / "public" / "data" / "index.json"
#: Casos que el cliente (``frontend/e2e/rutas.spec.ts``) tiene que resolver igual que el servidor.
SAN_JERONIMO = "enlace-san-jeronimo:bif-san-jeronimo-cambiador:bif-san-jeronimo"
PARITY = REPO / "frontend" / "e2e" / "fixtures" / "rutas-paridad.json"
#: Los trenes de cada tramo el día de referencia, con los extremos de cada grupo de trenes.
ALTERNATIVES = REPO / "frontend" / "public" / "data" / "alternatives.json"

LAV, CONV, MZCR = (
    "lav-madrid-sevilla",
    "convencional-madrid-alcazar-cordoba",
    "manzanares-ciudad-real",
)
#: El lazo que cierran la convencional de Moreda y las dos de alta velocidad de Córdoba a Granada.
LBMG, LAV_GRANADA, LAV_MALAGA = (
    "linares-baeza-moreda-granada",
    "lav-antequera-granada",
    "lav-cordoba-malaga",
)
BY_GRANADA = [CONV, LBMG, LAV_GRANADA, LAV_MALAGA]
#: La alta velocidad de Barcelona y sus dos baipases, que cuentan como parte de ella.
BCN, BARCELONA, ZARAGOZA = "lav-madrid-barcelona", "barcelona-sants", "zaragoza-delicias"
AROUND_ZARAGOZA = "baipas-zaragoza:bif-moncasi:bif-canal-imperial"
AROUND_LLEIDA = "baipas-lleida:bif-les-torres-de-sanui:bif-artesa-de-lleida"
#: La línea de València a Camp de Tarragona y la de Tarragona a Barcelona por la costa.
MED, COSTA = "valencia-castello-tarragona", "tarragona-barcelona"
#: Los dos caminos de Madrid a Albacete: el convencional por Alcázar y el de alta velocidad por Cuenca.
ALBACETE, LAV_VALENCIA, LAV_ALICANTE = (
    "alcazar-albacete",
    "lav-madrid-valencia",
    "lav-albacete-alicante",
)
#: La alta velocidad que sigue hasta Murcia desde la bifurcación de Murcia, antes de Alicante.
LAV_MURCIA, MURCIA = "lav-monforte-murcia", "murcia-del-carmen"
#: El enlace por el que los trenes de Alicante entran en la línea de Murcia.
LINK = "enlace-monforte-del-cid:monforte-del-cid-av:bif-vinalopo"
MADRID, CIUDAD_REAL, MANZANARES, CORDOBA = (
    "madrid-puerta-de-atocha",
    "ciudad-real",
    "manzanares",
    "cordoba",
)
URDA_CIUDAD_REAL = f"{LAV}:urda:ciudad-real"


@dataclass(frozen=True)
class Red:
    """Lo que el grafo necesita de la red, leído del índice de la instantánea."""

    lines: list[LineSummary]
    nodes: list[NodeIndexOut]
    segments: list[SegmentOut]
    turns: dict[str, dict[str, int]]


@pytest.fixture(scope="module")
def network() -> Red:
    index = NetworkIndexOut.model_validate(json.loads(SNAPSHOT.read_text(encoding="utf-8")))
    segments = [SegmentOut(id=f.id, **f.properties) for f in index.segment_features.features]
    return Red(lines=index.lines, nodes=index.nodes, segments=segments, turns=index.turns)


@pytest.fixture(scope="module")
def graph(network: Red) -> Graph:
    return build_graph(network.lines, network.nodes, network.segments, network.turns)


def test_dos_caminos_que_confluyen_solo_comprueban_una_vez_la_salida_compartida() -> None:
    # A-B-D y A-C-D llegan a E por el mismo tramo. El destino F está en mitad de E-F-H.
    nodes = {n: GraphNode(n, n, "estacion", "principal") for n in "ABCDEFGH"}
    edges = tuple(
        Edge(a + b, "linea", a, b, 1, None, None)
        for a, b in ("AB", "AC", "BD", "CD", "DE", "EF", "EG", "FH")
    )
    network = Graph(nodes, edges, {}, {})
    shared_checks = 0

    def allowed(edge: Edge) -> bool:
        nonlocal shared_checks
        if edge.id == "EF":
            shared_checks += 1
        return True

    paths = _walk(network, "A", lambda n: n == "F", lambda n: True, allowed, None)
    assert [[e.id for e, _ in path] for path in paths] == [
        ["AB", "BD", "DE", "EF"],
        ["AC", "CD", "DE", "EF"],
    ]
    assert shared_checks == 1


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("changes", [None, 1])
def test_las_salidas_obligadas_conservan_los_desvios_validos(
    monkeypatch: pytest.MonkeyPatch, reverse: bool, changes: int | None
) -> None:
    from itertools import product

    from oniel.routing import graph as routing

    # Tres decisiones de cuatro ramales. Para salir del lazo en H habría
    # que volver a H. En cambio, llegar a H por otra rama sí da un camino.
    points = "AHKZ"
    pairs = [
        (a, b, f"{i}-{j}", str(j % 2))
        for i, (a, b) in enumerate(zip(points[:-1], points[1:], strict=True))
        for j in range(4)
    ]
    edges = tuple(
        Edge(x + y, line, x, y, 1, None, None)
        for a, b, mid, line in pairs
        for x, y in [(a, mid), (mid, b)]
    ) + tuple(Edge(a + b, "0", a, b, 1, None, None) for a, b in ("HB", "BC", "CH", "BD", "DC"))
    nodes = {n: GraphNode(n, n, "estacion", "principal") for e in edges for n in (e.a, e.b)}
    g = Graph(nodes, edges, {}, {})
    origin, goal = ("Z", "A") if reverse else ("A", "Z")
    expected = []
    for x, y, z in product(range(4), repeat=3):
        if changes is not None and x % 2 != y % 2 and y % 2 != z % 2:
            continue
        path = ["A", f"0-{x}", "H", f"1-{y}", "K", f"2-{z}", "Z"]
        expected.append(list(reversed(path)) if reverse else path)
    calls = 0
    original = routing._passages

    def track(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(routing, "_passages", track)
    paths = _walk(g, origin, lambda n: n == goal, lambda n: True, lambda e: True, changes)
    assert sorted([[origin, *(n for _, n in steps)] for steps in paths]) == sorted(expected)
    assert calls == 1


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("ratio", [None, 1.0, 2.0, 100.0])
@pytest.mark.parametrize("con_enlaces", [False, True])
def test_el_recuento_compacto_coincide_con_la_enumeracion_completa(
    reverse: bool,
    con_enlaces: bool,
    ratio: float | None,
) -> None:
    from oniel.routing.graph import _sorted, _strays, _without_bypass_twins

    # Dos baipases consecutivos y un enlace que usa solo un trozo de cada uno.
    # Hay un ciclo sin salida, empates y más caminos que plazas en la lista.
    start, end = ("B", "A") if reverse else ("A", "B")
    lines = {
        "corte": [start, end],
        "principal": list("ACDEFB"),
        "uno": list("CE"),
        "dos": list("EB"),
        "otro": list("DTF"),
        "ciclo": list("DXYZD"),
    }
    lines.update({f"via-{i}": ["A", f"n{i}", "B"] for i in range(25)})
    if con_enlaces:
        # Los caminos largos se reúnen en H y luego alcanzan el primer
        # baipás por C. Según por dónde llegaron, el enlace de K a n24
        # les da otra salida o les hace repetir un nudo ya visitado.
        lines.update({f"brazo-{i}": [f"n{i}", "H"] for i in (20, 21, 22, 23, 24)})
        lines["enlace"] = ["H", "K", "C"]
        lines["retorno"] = ["K", "n24"]
    nodes = {n: GraphNode(n, n, "estacion", "principal") for line in lines.values() for n in line}
    edges = tuple(
        Edge(f"{line}:{a}:{b}", line, a, b, length, 60, 1)
        for line, ns in lines.items()
        for length in [float(int(line[4:]) // 2 + 1) if line.startswith("via-") else 1.0]
        for a, b in zip(ns[:-1], ns[1:], strict=True)
    )
    network = Graph(
        nodes,
        edges,
        {line: line for line in lines},
        {line: {n: float(i) for i, n in enumerate(ns)} for line, ns in lines.items()},
        bypass_of={"uno": "principal", "dos": "principal"},
    )
    paths = _walk(
        network, start, lambda n: n == end, lambda n: True, lambda e: e.line_id != "corte", None
    )
    distinct = list(_without_bypass_twins(network, _sorted([(start, p) for p in paths])))
    assert len(paths) > len(distinct) > MAX_ROUTES
    wanted: list[list[tuple[Edge, str]]] = []
    for _, path in distinct:
        if ratio is None or not any(_strays(path, previous, ratio) for previous in wanted):
            wanted.append(path)
    observed = closure_detours(network, f"corte:{start}:{end}", max_ratio=ratio)
    assert [r.route.segment_ids for r in observed.detours] == [
        [e.id for e, _ in p] for p in wanted[:MAX_ROUTES]
    ]
    assert observed.omitted == len(distinct) - len(observed.detours)


@pytest.mark.parametrize("limit", [None, 2, 4])
@pytest.mark.parametrize("reverse", [False, True])
def test_la_entrada_bloqueada_por_un_prefijo_puede_quedar_libre_por_otro(
    limit: int | None,
    reverse: bool,
) -> None:
    from oniel.routing.graph import _sorted, _strays

    # Al pasar por H y K se puede haber gastado la última transición
    # o tener uno de los dos brazos de salida en el camino anterior.
    # También se llega por otra ruta, sin ese obstáculo.
    lines = {
        "norte": "ASPHKQZ",
        "sur": "ATQHPZ",
        "este": "AUHKRZ",
        "oeste": "AVRKSZ",
        "corto": "ST",
        "valle": "VTP",
        "atajo": "PQ",
        "lazo": "US",
    }
    origin, target = ("Z", "A") if reverse else ("A", "Z")
    nodes = {x: GraphNode(x, x, "estacion", "principal") for ns in lines.values() for x in ns}
    edges = tuple(
        Edge(f"{line}:{a}:{b}", line, a, b, float(i % 4 + 1), 90, 1)
        for i, (line, ns) in enumerate(lines.items())
        for a, b in zip(ns[:-1], ns[1:], strict=True)
    )
    network = Graph(
        nodes,
        edges,
        {key: key for key in lines},
        {line: {n: float(i) for i, n in enumerate(ns)} for line, ns in lines.items()},
    )
    paths: list[list[tuple[Edge, str]]] = []

    def extend(node: str, seen: set[str], path: list[tuple[Edge, str]], changes: int) -> None:
        if node == target:
            paths.append(path)
            return
        for edge in network.edges_at(node):
            nxt = edge.other(node)
            count = changes + int(bool(path) and edge.line_id != path[-1][0].line_id)
            if nxt not in seen and (limit is None or count <= limit):
                extend(nxt, seen | {nxt}, [*path, (edge, nxt)], count)

    extend(origin, {origin}, [], 0)
    assert len(paths) > len(nodes)
    actual = _walk(network, origin, lambda n: n == target, lambda n: True, lambda e: True, limit)
    assert _sorted([(origin, p) for p in actual]) == _sorted([(origin, p) for p in paths])
    for ratio in (None, 1.0, 2.0):
        kept: list[list[tuple[Edge, str]]] = []
        for _, p in _sorted([(origin, p) for p in paths]):
            if ratio is None or not any(_strays(p, earlier, ratio, network) for earlier in kept):
                kept.append(p)
                if len(kept) == MAX_ROUTES:
                    break
        routes = find_routes(network, origin, target, max_changes=limit, max_ratio=ratio)
        assert [r.segment_ids for r in routes] == [[e.id for e, _ in p] for p in kept]


def test_un_cierre_con_muchos_rodeos_largos_cuenta_los_omitidos_sin_repetir_cada_rama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from oniel.routing import graph as routing

    # Tras doce alternativas cortas hay tres paquetes de ocho vías en
    # serie. Cada paquete se vuelve a unir antes de la decisión siguiente.
    lines = {"corte": ["A", "Z"]}
    lines.update({f"corta-{i}": ["A", f"c{i}", "Z"] for i in range(MAX_ROUTES)})
    for j, (a, b) in enumerate([("A", "H"), ("K", "M"), ("N", "Z")]):
        lines.update({f"larga-{j}-{i}": [a, f"p{j}-{i}", b] for i in range(8)})
    lines.update({"hk": ["H", "K"], "mn": ["M", "N"]})
    nodes = {n: GraphNode(n, n, "estacion", "principal") for ns in lines.values() for n in ns}
    edges = tuple(
        Edge(f"{line}:{a}:{b}", line, a, b, 100.0 if line.startswith("larga-") else 1.0, 60, 1)
        for line, ns in lines.items()
        for a, b in zip(ns[:-1], ns[1:], strict=True)
    )
    network = Graph(
        nodes,
        edges,
        {line: line for line in lines},
        {line: {n: float(i) for i, n in enumerate(ns)} for line, ns in lines.items()},
    )
    calls = 0
    original = routing._DetourCount.consider

    def count(self: routing._DetourCount, km: float, new: bool) -> bool:
        nonlocal calls
        calls += 1
        return original(self, km, new)

    monkeypatch.setattr(routing._DetourCount, "consider", count)
    result = closure_detours(network, "corte:A:Z")
    assert len(result.detours) == MAX_ROUTES
    assert {v.route.length_km for v in result.detours} == {2.0}
    assert result.omitted == 8**3
    assert calls < 8**2


def test_por_osuna_se_llega_a_bobadilla_pero_no_se_pasa_de_la_418_a_la_lav(graph: Graph) -> None:
    convencional = "utrera-osuna-bobadilla"
    for salida, llegada in [
        ("sevilla-santa-justa", "antequera-santa-ana"),
        ("antequera-santa-ana", "sevilla-santa-justa"),
    ]:
        osuna, por_cambiador, alta = find_routes(graph, salida, llegada)
        assert por_cambiador.length_km == 237.9 and por_cambiador.reverse_node_ids == [CORDOBA]
        assert "cambiador-majarabique" in por_cambiador.node_ids
        assert "cambiador-majarabique" not in alta.node_ids
        assert osuna.length_km == 146.7 and convencional in osuna.line_ids
        assert "bif-utrera" in osuna.node_ids and "pedrera" in osuna.node_ids
        assert not osuna.reverse_node_ids
        assert alta.length_km == 238.0 and alta.reverse_node_ids == ["cordoba"]
        assert convencional not in alta.line_ids
    granada = find_routes(graph, "osuna", "granada")
    assert len(granada) == 2
    for ruta in granada:
        assert "sevilla-santa-justa" in ruta.node_ids
        assert "antequera-santa-ana" not in ruta.node_ids or "cordoba" in ruta.node_ids


def test_graph_joins_the_lines_at_their_shared_nodes(graph: Graph, network: Red) -> None:
    # los dos de después de la línea de Valencia, los baipases de Zaragoza y de Lleida; los nueve
    # siguientes, la línea de Albacete a Alicante; los ocho de después, la de Monforte del Cid a
    # Murcia; los 35, la de Valencia a Camp de Tarragona; los 5, la de Madrid a
    # Valladolid; los 13 de después, la de Olmedo a Ourense; los 13, 13, 2 y 4 siguientes, las
    # cuatro líneas de Extremadura; los 8 de después, la de Valladolid a León; los 4 siguientes,
    # la de Venta de Baños a Burgos; los 15 siguientes, la de León a Gijón; los 7 siguientes, la
    # de Burgos a Vitoria; los 3 y 15 de después, las dos de Galicia, y los 16 del final, la de
    # Sevilla a Cádiz
    assert (
        len(graph.edges)
        == len(network.segments)
        == (
            54
            + 8
            + 8
            + 20
            + 2
            + 14
            + 2
            + 9
            + 8
            + 35
            + 5
            + 1
            + 13
            + 13
            + 13
            + 2
            + 4
            + 8
            + 4
            + 15
            + 7
            + 3
            + 15
            + 16
            + 7
            + 1  # el ramal de Toledo
            + 2  # la línea de Huesca
            + 27  # la de Barcelona a Portbou con la bifurcación de Aragó
            + 2  # desde la bifurcación hasta Estació de França
            + (6 + 1)  # Sant Vicenç por el interior y el acceso a Sants
            + 8  # la de Tarragona a Barcelona por la costa
            + 11  # la línea de València a Alicante por Xàtiva
            + 27  # la línea de Madrid a Valladolid por Ávila
            + 21  # la línea de Palencia a Santander
            + (18 + 5)  # las de Zaragoza a Logroño y de Castejón a Pamplona
            + 3  # la de Miranda de Ebro a Bilbao
            + 13  # Sevilla a Huelva, con la bifurcación San Jerónimo
            + 12  # Zafra a Huelva por Jabugo
            + 12  # Córdoba a Los Naranjos por Palma del Río
            + 3  # el cambiador de Majarabique
            + (1 + 1 + 3 + 2)  # Soto de Cerrato, Aljucén y los túneles de Recoletos y Sol
            + 3  # La 052 hasta el cambiador de Plasencia y la 282 hasta la 200
            + 20  # la continuación de Vitoria a Irún
            + 4
            + 1  # de Albacete a La Encina y su enlace hacia Caudete
            + 8  # de Príncipe Pío a Pinar
            + 16  # quince tramos propios y la división del acceso en Ávila
            + 14  # once de la 120, dos del enlace y el corte de la 982
            + 2  # Conxo y la división de la 822
            + 1  # la 014 entre Gobantes y Bobadilla
            + 1  # enlace de El Chaparral a Arroyo
            + 3  # dos tramos propios de Haro y la división del acceso a Miranda
            + 6  # cinco tramos de Pamplona a Altsasu y el enlace hacia Vitoria
            + 2  # hasta la frontera del Pertús por la I001
            + 3  # dos tramos de la 620 y uno de la 630
            + 2  # vías de distinto ancho de Portbou al límite internacional
            + 18  # la RL2 desde Lleida-Pirineus hasta La Pobla, incluido el cambio de gestor
            + 1  # la 508 desde Badajoz a la frontera con Portugal
            + 1  # la 024 entre las bifurcaciones Blancales y Yeles
            + 1  # la 068 de Vallecas a Los Gavilanes
            + 3  # dos tramos de la 044 y el desdoblamiento de la llegada a Sorolla
            + 18
            + 3
            + 1  # Valls, La Plana a Reus y el acceso por Vila-seca
            + 3
            + 23  # de Zaragoza a Reus por Caspe
            + 15  # de Miraflores a Lleida por Monzón
            + 4  # dos tramos del cambiador y una división en cada acceso
            + 17  # dieciséis de Canfranc y la división de la vía mixta en Hoya de Huesca
            + 39  # el acceso hasta la aguja de la CIM es el de la 200
            + 3  # Príncipe Pío a Atocha por el Pasillo Verde
            + 14  # Villalba a Segovia por Cercedilla
            + 6  # Torralba a Soria
            + 17  # Valladolid a Burgos y las dos entradas de Palencia
            + 18  # Palencia a León por Sahagún
            + 6  # cuatro del cambiador y dos agujas en la 084
            + 5  # cuatro del acceso al cambiador de Burgos y una aguja en la 100
            + 10  # dos por cambiador en León, tres a Quintana y tres cortes de la 084 y la 130
            + 4  # de Villabona de Asturias a Avilés
            + 13  # de Quintana-Raneros a Ponferrada
            + 22  # de Ponferrada a Ourense por Monforte de Lemos
            + 29  # de Monforte de Lemos a A Coruña
            + 10  # de la aguja de Betanzos a Ferrol
            + 51  # de Ferrol a Ribadeo por la costa
            + 35  # de Ribadeo a Pravia
            + 9  # del Nalón hasta la aguja de Trubia
            + 9  # de Oviedo al andén de Trubia
            + 53  # de Oviedo a Llanes y Santander
            + 38  # de Santander a Bilbao La Concordia
            + 50  # de La Asunción Universidad a Aranguren
            + 11  # de Xàtiva a Alcoi
            + 15  # de Bobadilla a Algeciras
            + 9
            + 1  # Moreda a Almería y el enlace con la línea de Granada
            + 4  # El Reguerón y Cartagena
            + 13  # La 336 por Elx y la división del tramo de Murcia
            + 8  # Chinchilla a Murcia por Cieza
            + 9  # Rampa de Pajares
            + 1  # Variante de Olloniego
            + 1  # Villallana – Ujo por el río Lena
            + 7
            + 3  # La Isla – San Nicolás y sus tres enlaces con la 026
            + 4
            + 2  # de la aguja de Las Maravillas a Antequera AV y el cambiador
            + 24  # la vía del Miño, la de Tui y el enlace de Guillarei
            + 16  # trece tramos de las variantes y tres divisiones en la 810 y la 824
            + 7  # entre Coto da Torre y A Grandeira
            + 15
            + 2  # quince tramos de Sanabria y dos divisiones al salir de Zamora
            + 4  # de Cáceres a Valencia de Alcántara
            + 17  # Mérida – Zafra – Los Rosales
            + 22  # Ciudad Real – Puertollano – Mérida
            + 15  # Bifurcación Utrera – Bobadilla por Osuna
            + 6  # de Bobadilla a Málaga por El Chorro
            + 35  # Guadalajara a Casetas por el valle del Jalón
            + 6  # Chamartín a Guadalajara por la vía de contorno
            + 1  # El puesto de Íllora divide Tocón – La Chana en la 036
            + 4  # dos cortes en la 400 y otro en la 402, más la 404 de Espelúy
            + 63  # Bilbao-Matiko a Pasaia
            + 15  # Pasaia a la frontera del Bidasoa
            + 1  # La aguja de Alacant divide el acceso a la vía 5, común a la 330 y la 336
            + 1  # Grisén a Cabañas de Ebro
            + 1  # el ramal de San Jerónimo
        )
    )
    # un nodo común a dos líneas es uno solo, con un kilómetro en cada una
    assert len(graph.nodes) == len({n.id for n in network.nodes})
    aguja = graph.edges_at("aguja-alicante-iberica")
    assert len(aguja) == 3
    assert {e.id for e in aguja} == {
        "valencia-xativa-alicante:universidad-de-alicante:aguja-alicante-iberica",
        "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal",
        "alicante-elx-murcia:aguja-alicante-iberica:bif-alacant",
    }
    assert {e.line_id for e in graph.edges_at("bif-utrera")} == {
        "sevilla-cadiz",
        "utrera-osuna-bobadilla",
    }
    assert {e.line_id for e in graph.edges_at("antequera-santa-ana")} == {
        "lav-cordoba-malaga",
        "lav-antequera-granada",
        "utrera-osuna-bobadilla",
        "enlace-cambiador-antequera",
    }
    assert {e.line_id for e in graph.edges_at("bobadilla")} == {
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
        "bobadilla-ronda-algeciras",
    }
    assert {e.line_id for e in graph.edges_at("malaga-maria-zambrano")} == {
        LAV_MALAGA,
        "bobadilla-el-chorro-malaga",
    }
    assert {e.line_id for e in graph.edges_at("badajoz")} == {
        "lav-plasencia-badajoz",
        "badajoz-elvas",
    }
    assert [e.line_id for e in graph.edges_at("frontera-badajoz-elvas")] == ["badajoz-elvas"]
    assert {e.line_id for e in graph.edges_at("lleida-pirineus")} == {
        "lav-madrid-barcelona",
        "lleida-la-pobla",
        "lleida-valls-sant-vicenc",
        "miraflores-tardienta-lleida",
    }
    assert {e.line_id for e in graph.edges_at("zaragoza-delicias")} == {
        BCN,
        "zaragoza-castejon-logrono",
        "zaragoza-delicias-miraflores",
    }
    assert {e.line_id for e in graph.edges_at("zaragoza-miraflores")} == {
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
    }
    assert Counter(e.line_id for e in graph.edges_at("villabona-de-asturias")) == {
        "leon-oviedo-gijon": 2,
        "villabona-aviles": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("quintana-raneros")) == {
        "enlace-quintana-raneros": 1,
        "astorga-ponferrada": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("ponferrada")) == {
        "astorga-ponferrada": 1,
        "ponferrada-monforte": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("monforte-de-lemos")) == {
        "ponferrada-monforte": 1,
        "monforte-ourense": 1,
        "monforte-lugo-coruna": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("santander")) == {
        "palencia-santander": 1,
        "oviedo-llanes-santander": 1,
        "santander-bilbao-concordia": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("ribadeo")) == {
        "ferrol-ribadeo": 1,
        "ribadeo-pravia": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("pravia")) == {
        "ribadeo-pravia": 1,
        "pravia-trubia": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("aguja-trubia")) == {
        "pravia-trubia": 1,
        "oviedo-trubia": 2,
    }
    assert Counter(e.line_id for e in graph.edges_at("ferrol")) == {
        "betanzos-ferrol": 1,
        "ferrol-ribadeo": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("betanzos-infesta")) == {
        "monforte-lugo-coruna": 2,
    }
    assert Counter(e.line_id for e in graph.edges_at("aguja-betanzos")) == {
        "monforte-lugo-coruna": 2,
        "betanzos-ferrol": 1,
    }
    for node, branch in (
        ("bif-angueira", "angueira-vilagarcia"),
        ("vilagarcia-de-arousa", "angueira-vilagarcia"),
        ("bif-faxil", "faxil-san-amaro"),
        ("bif-san-amaro", "faxil-san-amaro"),
        ("bif-arcade", "arcade-redondela"),
    ):
        assert Counter(e.line_id for e in graph.edges_at(node)) == {"eje-atlantico": 2, branch: 1}
    for node in ("bif-coto-da-torre", "bif-a-grandeira"):
        assert Counter(e.line_id for e in graph.edges_at(node)) == {
            "lav-ourense-santiago": 2,
            "conv-ourense-santiago": 1,
        }
    assert Counter(e.line_id for e in graph.edges_at("aguja-redondela")) == {
        "ourense-vigo-guixar": 2,
        "arcade-redondela": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("guillarei")) == {
        "ourense-vigo-guixar": 2,
        "guillarei-tui": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("aguja-guillarei-norte")) == {
        "ourense-vigo-guixar": 2,
        "enlace-guillarei": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("aguja-guillarei-tui")) == {
        "guillarei-tui": 2,
        "enlace-guillarei": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("bif-hoya-de-huesca")) == {
        "lav-zaragoza-huesca": 2,
        "canfranc-huesca": 1,
    }
    assert Counter(e.line_id for e in graph.edges_at("tardienta")) == {
        "miraflores-tardienta-lleida": 2,
        "lav-zaragoza-huesca": 2,
    }
    assert [e.line_id for e in graph.edges_at("la-pobla-de-segur")] == ["lleida-la-pobla"]
    assert Counter(e.line_id for e in graph.edges_at("bif-arago")) == {
        "barcelona-girona-portbou": 2,
        "barcelona-sants-franca": 1,
    }
    assert [e.line_id for e in graph.edges_at("barcelona-estacio-de-franca")] == [
        "barcelona-sants-franca"
    ]
    assert {e.line_id for e in graph.edges_at("portbou")} == {
        "barcelona-girona-portbou",
        "portbou-iberico",
        "portbou-estandar",
    }
    for gauge in ("iberico", "estandar"):
        assert [e.line_id for e in graph.edges_at("frontera-portbou-" + gauge)] == [
            "portbou-" + gauge
        ]
    assert {e.line_id for e in graph.edges_at("l-aldea-amposta-tortosa")} == {
        "valencia-castello-tarragona",
        "tortosa-l-aldea",
    }
    assert {e.line_id for e in graph.edges_at("tarragona")} == {
        "tarragona-barcelona",
        "salou-tarragona",
    }
    assert {e.line_id for e in graph.edges_at("limite-seccion-internacional")} == {
        "lav-barcelona-figueres",
        "llers-frontera-pertus",
    }
    assert {e.line_id for e in graph.edges_at(MANZANARES)} == {CONV, MZCR}
    assert {e.line_id for e in graph.edges_at(CIUDAD_REAL)} == {
        LAV,
        MZCR,
        "ciudad-real-puertollano-merida",
    }
    assert graph.line_km[MZCR][MANZANARES] == 0 and graph.line_km[CONV][MANZANARES] > 196
    # Extremadura cuelga de la convencional en la bifurcación Planetario, y sus cuatro líneas se
    # unen en la bifurcación San Esteban, Monfragüe, Casa de la Torre y Granja-Las Encinas
    extremadura = "madrid-plasencia", "lav-plasencia-badajoz", "ramal-merida", "monfrague-caceres"
    by_madrid, new_line, to_merida, old_line = extremadura
    assert {e.line_id for e in graph.edges_at("bif-planetario")} == {CONV, by_madrid}
    assert {e.line_id for e in graph.edges_at("bif-san-esteban")} == {by_madrid, new_line}
    assert {e.line_id for e in graph.edges_at("monfrague")} == {by_madrid, old_line}
    assert {e.line_id for e in graph.edges_at("bif-casa-de-la-torre")} == {new_line, old_line}
    assert {e.line_id for e in graph.edges_at("bif-granja-las-encinas")} == {new_line, to_merida}


DEFAULTS: dict[str, Any] = {"max_changes": DEFAULT_MAX_CHANGES, "max_ratio": DEFAULT_MAX_RATIO}
#: El criterio anterior al comparador: un solo paso de una línea a otra y ningún descarte por largo.
ONE_CHANGE: dict[str, Any] = {"max_changes": 1, "max_ratio": None}


def test_madrid_cordoba_has_two_routes(graph: Graph) -> None:
    fast, slow = find_routes(graph, MADRID, CORDOBA, **ONE_CHANGE)
    assert (fast.line_ids, fast.length_km, fast.single_track_km) == ([LAV], 343.7, 0)
    assert (slow.line_ids, slow.length_km, slow.single_track_km) == ([CONV], 440.7, 194.1)
    assert "Alcázar de San Juan" in slow.via and "Ciudad Real" in fast.via
    assert fast.time_min is not None and slow.time_min is not None
    assert fast.time_min < slow.time_min
    assert fast.node_ids[0] == MADRID and fast.node_ids[-1] == CORDOBA
    assert len(fast.segment_ids) == len(fast.node_ids) - 1


def test_madrid_ciudad_real_has_two_routes_one_of_them_through_manzanares(
    graph: Graph,
) -> None:
    direct, detour = find_routes(graph, MADRID, CIUDAD_REAL, **ONE_CHANGE)
    assert (direct.line_ids, direct.length_km) == ([LAV], 170.9)
    # el desvío de los Intercity y Alvia tras Urda: convencional hasta Manzanares y línea 522
    assert detour.line_ids == [CONV, MZCR]
    assert detour.length_km == 260.5 and detour.single_track_km == 64.4
    assert [(leg.to_node_id, leg.length_km) for leg in detour.legs] == [
        (MANZANARES, 196.1),
        (CIUDAD_REAL, 64.4),
    ]
    assert detour.via[-3:] == ["Manzanares", "Daimiel", "Almagro"]
    # Las vías convencionales no permiten volver en alta velocidad desde Córdoba.
    assert all(CORDOBA not in route.node_ids for route in (direct, detour))


def test_los_trenes_de_manzanares_siguen_hacia_merida_por_las_vias_ibericas(graph: Graph) -> None:
    """En Ciudad Real y Puertollano las dos líneas comparten estación, con vías de distinto ancho."""
    regional = "ciudad-real-puertollano-merida"
    for a, b in [(MADRID, "puertollano"), ("puertollano", MADRID)]:
        routes = find_routes(graph, a, b, max_changes=2)
        assert [r.length_km for r in routes] == [209.9, 299.9]
        assert routes[0].line_ids == [LAV]
        camino = [CONV, MZCR, regional]
        assert routes[1].line_ids == (camino if a == MADRID else camino[::-1])
        assert [r.line_ids for r in find_routes(graph, a, b, max_changes=0)] == [[LAV]]
    for cap in (None, 2, 0):
        a_cordoba = find_routes(graph, MADRID, CORDOBA, max_changes=cap)
        assert [r.length_km for r in a_cordoba] == [343.7, 440.7]
        assert [r.line_ids for r in a_cordoba] == [[LAV], [CONV]]
    for a, b in [(CIUDAD_REAL, "puertollano"), ("puertollano", CIUDAD_REAL)]:
        opciones = find_routes(graph, a, b)
        assert [(r.length_km, r.line_ids) for r in opciones] == [(39.0, [LAV]), (39.4, [regional])]


def test_by_default_routes_are_not_capped_by_lines_but_by_length(graph: Graph) -> None:
    """El criterio del comparador: sin tope útil de líneas y sin rodeos de más del doble."""
    # La estación de Ciudad Real carece de paso directo entre los dos anchos.
    to_cordoba = find_routes(graph, MADRID, CORDOBA)
    assert [r.length_km for r in to_cordoba] == [343.7, 440.7]
    assert [len(r.legs) for r in to_cordoba] == [1, 1]
    # Madrid – Ciudad Real: la vuelta por Córdoba (613,5 km frente a 170,8 km) se descarta
    assert [r.length_km for r in find_routes(graph, MADRID, CIUDAD_REAL)] == [170.9, 260.5]
    largos = find_routes(graph, MADRID, CIUDAD_REAL, max_ratio=None)
    assert [r.length_km for r in largos[-3:]] == [710.9, 711.6, 728.0]
    assert all("montijo" in r.reverse_node_ids for r in largos[-3:])
    sin_enlace = Scenario(closures=["lav-plasencia-badajoz:bif-granja-las-encinas:bif-la-isla-026"])
    previos = find_routes(graph, MADRID, CIUDAD_REAL, sin_enlace, max_ratio=None)
    assert largos[:9] == previos[:9]
    assert [r.length_km for r in previos] == [
        170.9,
        260.5,
        558.2,  # por Cuenca hasta Albacete y vuelta por Alcázar de San Juan y Manzanares
        568.5,  # por el Pasillo Verde y el enlace de Medina, con inversión en Campillo
        645.7,  # por Salamanca y el enlace de Medina
        677.8,  # por Mérida y Cabeza del Buey
        678.5,  # por la convencional de Cañaveral
        694.9,  # con inversión en Plasencia
        700.6,  # por Alcázar, Albacete y la curva de Yeles
        847.0,  # con inversión en Joaquín Sorolla y La Font
        885.6,  # por Linares-Baeza, Moreda, Granada, Antequera y Córdoba
        937.6,  # por la línea de Zafra y el enlace de Los Rosales
    ]
    # La convencional por Ávila da continuidad hasta Burgos, sin cambiar de ancho.
    to_bilbao = find_routes(graph, MADRID, "bilbao-abando")
    assert [len(r.line_ids) for r in to_bilbao[:1]] == [5]
    assert [(r.line_ids[0], r.length_km) for r in to_bilbao[:3]] == [
        ("enlace-pasillo-verde", 569.5),
        ("enlace-atocha-chamartin", 570.9),
        ("enlace-tunel-sol", 571.6),
    ]
    assert "madrid-principe-pio" in to_bilbao[0].node_ids
    assert "madrid-chamartin" in to_bilbao[1].node_ids
    limitado = find_routes(graph, MADRID, "bilbao-abando", max_changes=4)
    assert [r.length_km for r in limitado] == [569.5, 570.9, 571.6, 645.0]
    assert "haro" in limitado[3].node_ids
    # Un tren hacia Andújar no puede pasar de la 010 a la 400 en Córdoba.
    to_andujar = find_routes(graph, MADRID, "andujar")
    assert [r.length_km for r in to_andujar] == [361.9]
    assert to_andujar[0].line_ids == [CONV]
    assert all(CORDOBA not in r.node_ids for r in to_andujar)
    # la proporción se mide contra el más corto de los que quedan en el escenario
    closed = Scenario(closures=[URDA_CIUDAD_REAL])
    assert [r.length_km for r in find_routes(graph, MADRID, CIUDAD_REAL, closed)] == [260.5]
    assert [r.length_km for r in find_routes(graph, MANZANARES, CIUDAD_REAL)] == [64.4]


def test_en_espeluy_solo_se_invierte_en_la_estacion_y_si_falta_el_directo(graph: Graph) -> None:
    directo = "enlace-espeluy:bif-espeluy-linares:bif-espeluy-jaen"
    estacion = f"{CONV}:bif-espeluy-estacion:espeluy"
    oeste = "espeluy-jaen:bif-espeluy-estacion:bif-espeluy-jaen"
    comun = "espeluy-jaen:bif-espeluy-jaen:mengibar-artichuela"
    for inicio, fin in [("linares-baeza", "jaen"), ("jaen", "linares-baeza")]:
        ruta = shortest_route(graph, inicio, fin)
        assert ruta and ruta.length_km == 55.6 and ruta.time_min is None
        assert directo in ruta.segment_ids and comun in ruta.segment_ids
        assert estacion not in ruta.segment_ids and oeste not in ruta.segment_ids
        assert ruta.reverse_node_ids == []
        assert shortest_route(graph, inicio, fin, Scenario(closures=[estacion])) == ruta
        sin_directo = shortest_route(graph, inicio, fin, Scenario(closures=[directo]))
        assert sin_directo and sin_directo.length_km == 59.4
        assert sin_directo.reverse_node_ids == ["espeluy"]
        assert sin_directo.segment_ids.count(estacion) == 2
        assert oeste in sin_directo.segment_ids and directo not in sin_directo.segment_ids
        assert shortest_route(graph, inicio, fin, Scenario(closures=[comun])) is None

    for inicio, fin in [(CORDOBA, "jaen"), ("jaen", CORDOBA)]:
        desde_cordoba = shortest_route(graph, inicio, fin)
        assert desde_cordoba and desde_cordoba.length_km == 134.0
        assert desde_cordoba.reverse_node_ids == []
        assert desde_cordoba.segment_ids.count(estacion) == 1
        assert oeste in desde_cordoba.segment_ids and directo not in desde_cordoba.segment_ids
        assert shortest_route(graph, inicio, fin, Scenario(closures=[directo])) == desde_cordoba

    for inicio, fin in [(MADRID, "jaen"), ("jaen", MADRID)]:
        ruta = shortest_route(graph, inicio, fin)
        assert ruta and ruta.length_km == 369.2 and directo in ruta.segment_ids
        assert "espeluy" not in ruta.node_ids and ruta.reverse_node_ids == []
        sin_directo = shortest_route(graph, inicio, fin, Scenario(closures=[directo]))
        assert sin_directo and sin_directo.length_km == 373.0
        assert sin_directo.reverse_node_ids == ["espeluy"]


def test_madrid_to_albacete_goes_two_ways_and_alicante_is_reached(graph: Graph) -> None:
    """El objetivo de la etapa de Levante: Madrid – Albacete por la línea convencional de Alcázar
    y por la alta velocidad de Cuenca, con kilómetros y tiempo de cada uno, y Madrid – Alicante."""
    conventional, high_speed, *others = find_routes(graph, MADRID, "albacete-los-llanos")
    assert conventional.line_ids == [CONV, ALBACETE]
    assert (conventional.length_km, conventional.time_min) == (277.6, 106)
    assert "Alcázar de San Juan" in conventional.via
    assert high_speed.line_ids == [LAV, LAV_VALENCIA, LAV_ALICANTE]
    assert (high_speed.length_km, high_speed.time_min) == (313.8, 66)
    assert high_speed.via == ["Cuenca-Fernando Zóbel"]
    # La vía de Manzanares queda separada de la 010 en Ciudad Real.
    assert not others
    to_alicante = find_routes(graph, MADRID, "alicante-terminal")
    assert [(r.length_km, r.time_min) for r in to_alicante] == [
        (442.5, 143),
        (453.8, 179),  # convencional por Almansa
        (478.7, 102),
        (490.0, 139),
        (521.1, 203),  # por Cieza y Elx
        (532.2, 195),  # por Cieza y Monforte
        (557.3, 163),  # por Cuenca, Cieza y Elx
        (568.4, 155),  # por Cuenca, Cieza y Monforte
        (579.4, 166),  # por València y Xàtiva, desde que esa línea está cargada
    ]
    # el más corto junta la línea convencional hasta Albacete con la alta velocidad desde allí: el
    # comparador une líneas sin mirar el ancho de vía. El segundo pasa por Almansa y el tercero por Cuenca.
    assert to_alicante[0].line_ids == [CONV, ALBACETE, LAV_ALICANTE]
    assert "almansa" in to_alicante[1].node_ids
    assert "caudete" in to_alicante[1].node_ids
    assert [r.length_km for r in to_alicante if "hellin" in r.node_ids] == [
        521.1,
        532.2,
        557.3,
        568.4,
    ]
    assert to_alicante[2].line_ids == [LAV, LAV_VALENCIA, LAV_ALICANTE]
    assert to_alicante[2].via == [
        "Cuenca-Fernando Zóbel",
        "Albacete-Los Llanos",
        "Villena Alta Velocidad",
    ]


def test_murcia_is_reached_from_madrid_and_from_alicante(graph: Graph) -> None:
    """Madrid – Murcia con sus kilómetros y su tiempo: la alta velocidad entera pasa por Cuenca y
    deja la línea de Alicante en la bifurcación de Murcia, sin entrar en Alicante."""
    to_murcia = find_routes(graph, MADRID, MURCIA)
    assert [(r.length_km, r.time_min) for r in to_murcia] == [
        (443.7, 169),
        (479.9, 129),
        (485.8, 159),
        (522.0, 119),
        (531.2, 213),
        (567.4, 173),
        (656.9, 200),  # por València, Xàtiva y Alicante
    ]
    # La 320 permite dos recorridos por Cieza antes de los que pasan por Monforte.
    assert to_murcia[0].line_ids == [CONV, ALBACETE, "chinchilla-murcia"]
    assert to_murcia[1].line_ids == [
        LAV,
        LAV_VALENCIA,
        LAV_ALICANTE,
        ALBACETE,
        "chinchilla-murcia",
    ]
    assert to_murcia[2].line_ids == [CONV, ALBACETE, LAV_ALICANTE, LAV_MURCIA]
    high_speed = to_murcia[3]
    assert high_speed.line_ids == [LAV, LAV_VALENCIA, LAV_ALICANTE, LAV_MURCIA]
    assert "alicante-terminal" not in high_speed.node_ids
    assert [(leg.from_node_id, leg.to_node_id) for leg in high_speed.legs][-1] == (
        "bif-murcia",
        MURCIA,
    )
    # De Callosa de Segura-Cox a la bifurcación de El Reguerón hay una sola vía estándar.
    assert high_speed.single_track_km == 23.7
    # Desde Chamartín entran por el oeste las dos variantes del túnel y la de Cuenca.
    oeste, sol, por_cuenca, by_tunnel, sol_elche, from_chamartin, *_ = find_routes(
        graph, "madrid-chamartin", MURCIA
    )
    assert [(r.length_km, r.time_min) for r in (oeste, por_cuenca)] == [(451.6, 177), (487.7, 134)]
    assert (sol.length_km, sol.time_min) == (452.4, 175)
    assert sol.line_ids == ["enlace-tunel-sol", *oeste.line_ids[1:]]
    assert sol_elche.line_ids == ["enlace-tunel-sol", *to_murcia[2].line_ids]
    assert (sol_elche.length_km, sol_elche.time_min) == (494.5, 165)
    for ruta in (oeste, sol, por_cuenca):
        assert ruta.line_ids[-1] == "chinchilla-murcia"
    assert by_tunnel.line_ids == ["enlace-atocha-chamartin", *to_murcia[2].line_ids]
    assert by_tunnel.length_km == 493.8
    assert from_chamartin.line_ids == [LAV_VALENCIA, LAV_ALICANTE, LAV_MURCIA]
    assert (from_chamartin.length_km, from_chamartin.time_min) == (529.8, 124)
    # Por Elx hay menos kilómetros y por Monforte se tarda menos.
    convencional, from_alicante = find_routes(graph, "alicante-terminal", MURCIA)
    assert (convencional.length_km, convencional.time_min) == (77.5, 34)
    assert convencional.line_ids == ["valencia-xativa-alicante", "alicante-elx-murcia", LAV_MURCIA]
    assert set(convencional.segment_ids) & set(from_alicante.segment_ids) == {
        "lav-monforte-murcia:aguja-el-regueron:murcia-del-carmen"
    }
    assert LINK in from_alicante.segment_ids
    assert "bif-murcia" not in from_alicante.node_ids
    assert from_alicante.line_ids == [LAV_ALICANTE, LAV_MURCIA]
    assert (from_alicante.length_km, from_alicante.time_min) == (88.5, 26)
    assert [(leg.line_id, leg.from_node_id, leg.to_node_id) for leg in from_alicante.legs] == [
        (LAV_ALICANTE, "alicante-terminal", "monforte-del-cid-av"),
        (LAV_MURCIA, "monforte-del-cid-av", MURCIA),
    ]
    # el trecho que va entero por el enlace es del enlace
    (only_link,) = find_routes(graph, "monforte-del-cid-av", "bif-vinalopo")
    assert only_link.line_ids == ["enlace-monforte-del-cid"] and only_link.length_km == 2.1


SOL = "enlace-tunel-sol:madrid-puerta-de-atocha:paso-nuevos-ministerios-sol"
VILLAMURIEL = "enlace-cambiador-villamuriel:entrada-cambiador-villamuriel:cambiador-villamuriel"


def test_el_regional_por_palencia_invierte_en_la_estacion_y_nunca_en_la_aguja(graph: Graph) -> None:
    val, bu = "valladolid-campo-grande", "burgos-rosa-manzano"
    a = "aguja-villalobon"
    paso = "palencia-arroyo-de-villalobon"
    corte = Scenario(closures=[f"venta-de-banos-palencia:{paso}:palencia"])
    via = "ramal-magaz:"
    for start, end in ((val, bu), (bu, val)):
        rutas = find_routes(graph, start, end)
        assert [x.length_km for x in rutas] == [124.7, 124.8, 139.8, 142.1, 142.4, 151.0]
        assert [x.time_min for x in rutas] == [28, 48, 54, None, None, None]
        assert ["cambiador-villamuriel" in x.node_ids for x in rutas] == [False] * 3 + [True] * 3
        assert all("palencia" in r.reverse_node_ids for r in rutas[2:])
        sin_cambio = find_routes(graph, start, end, Scenario(closures=[VILLAMURIEL]))
        assert sin_cambio == rutas[:3]
        tren = rutas[2]
        assert tren.reverse_node_ids == ["palencia"]
        i = tren.node_ids.index(a)
        assert tren.node_ids[i : i + 5] == [a, paso, "palencia", paso, a]
        assert sum(e.startswith(via) for e in tren.segment_ids) == 2
        assert all(
            tren.segment_ids.count(e) == 2
            for e in (
                f"venta-de-banos-palencia:{a}:{paso}",
                f"venta-de-banos-palencia:{paso}:palencia",
            )
        )
        sin_entrada = find_routes(graph, start, end, corte)
        assert [x.length_km for x in sin_entrada] == [124.7, 124.8]
        assert all(not any(e.startswith(via) for e in r.segment_ids) for r in sin_entrada)
    assert [r.length_km for r in find_routes(graph, "venta-de-banos", "magaz")] == [8.5]
    assert [r.length_km for r in find_routes(graph, "magaz", "venta-de-banos")] == [8.5]
    assert [r.reverse_node_ids for r in find_routes(graph, "magaz", "palencia")] == [
        [],
        ["venta-de-banos"],
    ]
    # En Valladolid no se pasa del haz ibérico al de la LAV.
    for train in find_routes(graph, "madrid-chamartin", bu) + find_routes(
        graph, bu, "madrid-chamartin"
    ):
        for left, right in zip(train.legs, train.legs[1:], strict=False):
            if left.to_node_id == val:
                assert right.from_node_id == val
                assert left.line_id is not None and right.line_id is not None
                assert left.line_id.startswith("lav-") == right.line_id.startswith("lav-")


def test_burgos_is_reached_from_madrid_through_venta_de_banos(graph: Graph) -> None:
    """La LAV por la bifurcación, la convencional por Venta de Baños y el paso por Palencia.

    En Valladolid los haces de ambos anchos no se comunican. El rodeo por
    Palencia exige volver a la aguja de Villalobón para tomar el ramal de Magaz.
    """
    lines = ["lav-madrid-valladolid", "lav-valladolid-leon", "lav-venta-de-banos-burgos"]
    nuevas = find_routes(graph, "madrid-chamartin", "burgos-rosa-manzano")
    assert len(nuevas) == MAX_ROUTES
    assert [
        (r.length_km, r.reverse_node_ids)
        for r in nuevas
        if VILLAMURIEL in r.segment_ids and "campillo" not in r.node_ids
    ] == [
        (321.0, ["palencia"]),
        (329.6, ["palencia", "venta-de-banos"]),
        (392.3, ["palencia"]),
    ]
    assert nuevas[0].line_ids == lines
    assert [r.length_km for r in nuevas if SOL in r.segment_ids] == [390.2]
    # Al cerrar Sol, la vuelta por Palencia y Recoletos vuelve a estar entre las doce primeras.
    sin_sol = find_routes(
        graph, "madrid-chamartin", "burgos-rosa-manzano", Scenario(closures=[SOL])
    )
    assert (sin_sol[-1].length_km, sin_sol[-1].reverse_node_ids) == (406.8, ["palencia"])
    assert VILLAMURIEL in sin_sol[-1].segment_ids
    # Sin el enlace siguen disponibles los caminos anteriores.
    to_burgos = find_routes(
        graph, "madrid-chamartin", "burgos-rosa-manzano", Scenario(closures=[VILLAMURIEL])
    )
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_burgos
        if "medina-del-campo-salamanca" not in r.line_ids
    ] == [
        (303.2, 64, lines),
        (374.9, 160, ["madrid-avila-valladolid", "valladolid-burgos"]),
        (
            389.4,
            173,
            [
                "enlace-atocha-chamartin",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
            ],
        ),
        (390.0, 166, ["madrid-avila-valladolid", "valladolid-burgos", "venta-de-banos-palencia"]),
        (
            390.2,
            172,
            [
                "enlace-tunel-sol",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
            ],
        ),
        (
            404.5,
            180,
            [
                "enlace-atocha-chamartin",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
                "venta-de-banos-palencia",
            ],
        ),
        (
            405.3,
            178,
            [
                "enlace-tunel-sol",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
                "venta-de-banos-palencia",
            ],
        ),
    ]
    from_valladolid = find_routes(graph, "valladolid-campo-grande", "burgos-rosa-manzano")
    # la fuente da 124,732 km de Valladolid-Campo Grande a Burgos Rosa Manzano
    assert [r.length_km for r in from_valladolid] == [124.7, 124.8, 139.8, 142.1, 142.4, 151.0]
    assert [r.reverse_node_ids for r in from_valladolid] == [
        [],
        [],
        ["palencia"],
        ["palencia"],
        ["palencia"],
        ["palencia", "venta-de-banos"],
    ]
    assert "venta-de-banos" not in from_valladolid[0].node_ids
    assert "venta-de-banos" in from_valladolid[1].node_ids
    assert {e.line_id for e in graph.edges_at("bif-venta-de-banos")} == {
        "lav-valladolid-leon",
        "lav-venta-de-banos-burgos",
    }


def test_vitoria_is_reached_from_madrid_through_burgos(graph: Graph) -> None:
    """El camino al País Vasco: de Madrid-Chamartín a Burgos por la alta velocidad y, desde
    Burgos, por la línea convencional de Miranda de Ebro a Vitoria. Hasta Valladolid hay otro,
    por la línea convencional de Ávila."""
    lines = [
        "lav-madrid-valladolid",
        "lav-valladolid-leon",
        "lav-venta-de-banos-burgos",
        "burgos-miranda-vitoria",
    ]
    actuales = find_routes(graph, "madrid-chamartin", "vitoria-gasteiz")
    assert len(actuales) == MAX_ROUTES
    assert [
        (r.length_km, r.time_min)
        for r in actuales
        if "medina-del-campo-salamanca" not in r.line_ids
    ] == [
        (420.5, None),
        (438.3, None),
        (446.9, None),
        (492.2, 212),
        (506.8, 225),
        (507.3, 218),
        (507.5, 224),
        (509.6, None),
        (521.8, 231),
    ]
    assert actuales[0].line_ids == lines
    sin_sol = find_routes(graph, "madrid-chamartin", "vitoria-gasteiz", Scenario(closures=[SOL]))
    assert (sin_sol[-1].length_km, sin_sol[-1].time_min) == (524.1, None)
    # El enlace queda dentro de la línea de alta velocidad en la lista de líneas.
    # No se conoce la velocidad de dos de sus tramos.
    for r in actuales:
        por_cambiador = "lav-venta-de-banos-burgos" in r.line_ids
        assert ("cambiador-burgos" in r.node_ids) == por_cambiador
        assert sum(seg.startswith("enlace-cambiador-burgos:") for seg in r.segment_ids) == (
            4 if por_cambiador else 0
        )
        if por_cambiador:
            assert r.time_min is None
        else:
            assert (
                "burgos-miranda-vitoria:burgos-rosa-manzano:aguja-cambiador-burgos" in r.segment_ids
            )
    # Con el cambiador hay ya doce opciones más cortas que las de Pamplona.
    cerrado = Scenario(closures=[VILLAMURIEL])
    to_vitoria = find_routes(graph, "madrid-chamartin", "vitoria-gasteiz", cerrado)
    by_pamplona = [r for r in to_vitoria if "pamplona-altsasu" in r.line_ids]
    # La convencional llega a Grisén desde Chamartín y el enlace lleva a Cabañas de Ebro
    # sin entrar en Casetas.
    jalon = ["madrid-guadalajara", "guadalajara-casetas", "zaragoza-castejon-logrono"]
    assert [(r.length_km, r.reverse_node_ids) for r in by_pamplona] == [
        (560.5, []),
        (561.7, ["altsasu"]),
    ]
    assert all(
        r.line_ids == [*jalon, "castejon-pamplona", "pamplona-altsasu", "vitoria-irun"]
        for r in by_pamplona
    )
    assert all("enlace-grisen:grisen:cabanas-de-ebro" in r.segment_ids for r in by_pamplona)
    assert not any({"casetas", ZARAGOZA} & set(r.node_ids) for r in by_pamplona)
    # Por Pamplona entran ahora primero los dos caminos de Plasencia de Jalón.
    abiertas = find_routes(graph, MADRID, "vitoria-gasteiz")
    assert [r.length_km for r in abiertas if SOL in r.segment_ids] == [501.0, 516.0, 518.3]
    por_plasencia = [r for r in abiertas if "pamplona-altsasu" in r.line_ids]
    assert [r.length_km for r in por_plasencia] == [534.9, 536.1]
    assert all(
        "cambiador-plasencia-de-jalon" in r.node_ids and "casetas" not in r.node_ids
        for r in por_plasencia
    )
    assert all(ZARAGOZA not in r.node_ids for r in por_plasencia)
    assert [r.reverse_node_ids for r in por_plasencia] == [[], ["altsasu"]]
    por_zaragoza = [
        r
        for r in find_routes(graph, MADRID, "vitoria-gasteiz", Scenario(closures=[SOL]))
        if "pamplona-altsasu" in r.line_ids
    ]
    assert por_zaragoza[:2] == por_plasencia
    assert [r.reverse_node_ids for r in por_zaragoza[2:]] == [["casetas"], ["casetas", "altsasu"]]
    assert [r.length_km for r in por_zaragoza[2:]] == [556.5, 557.7]
    assert all(r.line_ids[0] == BCN for r in por_zaragoza)
    sin_cambio = Scenario(
        closures=[
            SOL,
            "enlace-cambiador-plasencia-de-jalon:cambiador-plasencia-de-jalon:aguja-plasencia-de-jalon",
        ]
    )
    por_pamplona = [
        r
        for r in find_routes(graph, MADRID, "vitoria-gasteiz", sin_cambio)
        if "pamplona-altsasu" in r.line_ids
    ]
    assert [r.line_ids for r in por_pamplona[:2]] == [
        ["enlace-atocha-chamartin", *r.line_ids] for r in by_pamplona
    ]
    assert [(r.length_km, r.reverse_node_ids) for r in por_pamplona[2:]] == [
        (577.5, [ZARAGOZA]),
        (578.7, [ZARAGOZA, "altsasu"]),
    ]
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_vitoria
        if not {"medina-del-campo-salamanca", "pamplona-altsasu"}.intersection(r.line_ids)
    ] == [
        (420.5, None, lines),
        (492.2, 212, ["madrid-avila-valladolid", "valladolid-burgos", "burgos-miranda-vitoria"]),
        (
            506.8,
            225,
            [
                "enlace-atocha-chamartin",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
                "burgos-miranda-vitoria",
            ],
        ),
        (
            507.3,
            218,
            [
                "madrid-avila-valladolid",
                "valladolid-burgos",
                "venta-de-banos-palencia",
                "burgos-miranda-vitoria",
            ],
        ),
        (
            507.5,
            224,
            [
                "enlace-tunel-sol",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
                "burgos-miranda-vitoria",
            ],
        ),
        (
            521.8,
            231,
            [
                "enlace-atocha-chamartin",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
                "venta-de-banos-palencia",
                "burgos-miranda-vitoria",
            ],
        ),
        (
            522.6,
            230,
            [
                "enlace-tunel-sol",
                "enlace-pasillo-verde",
                "madrid-avila-valladolid",
                "valladolid-burgos",
                "venta-de-banos-palencia",
                "burgos-miranda-vitoria",
            ],
        ),
        (557.3, 247, [*jalon, "logrono-miranda", "burgos-miranda-vitoria"]),
    ]
    desde_madrid = find_routes(graph, "madrid-chamartin", "miranda-de-ebro")
    assert [
        (r.length_km, r.time_min)
        for r in desde_madrid
        if "medina-del-campo-salamanca" not in r.line_ids
    ] == [
        (387.2, None),
        (404.9, None),
        (413.5, None),
        (458.9, 196),
        (473.4, 210),
        (473.9, 203),
        (474.2, 208),
        (476.2, None),
        (488.4, 216),
    ]
    sin_sol = find_routes(graph, "madrid-chamartin", "miranda-de-ebro", Scenario(closures=[SOL]))
    assert (sin_sol[-1].length_km, sin_sol[-1].time_min) == (490.7, None)
    to_miranda = find_routes(graph, "madrid-chamartin", "miranda-de-ebro", cerrado)
    assert [
        (r.length_km, r.time_min)
        for r in to_miranda
        if "medina-del-campo-salamanca" not in r.line_ids
    ] == [
        (387.2, None),
        (458.9, 196),
        (473.4, 210),
        (473.9, 203),
        (474.2, 208),
        (488.4, 216),
        (489.2, 214),
        (524.0, 231),
        (545.6, 240),
        (593.9, 249),
    ]
    assert any(
        "haro" in r.node_ids and r.line_ids[0] == BCN
        for r in find_routes(graph, MADRID, "miranda-de-ebro")
    )
    from_burgos = find_routes(graph, "burgos-rosa-manzano", "vitoria-gasteiz")
    assert [(r.length_km, r.line_ids) for r in from_burgos] == [
        (117.3, lines[3:]),
        (117.3, ["enlace-cambiador-burgos", *lines[3:]]),
    ]
    assert [r.node_ids[1] for r in from_burgos] == [
        "aguja-cambiador-burgos",
        "salida-estandar-burgos",
    ]


def test_santiago_a_coruna_and_vigo_are_reached_from_madrid_through_ourense(graph: Graph) -> None:
    """Galicia entera: de Madrid-Chamartín a Ourense por las líneas de Valladolid y de Olmedo, de
    Ourense a Santiago por la alta velocidad y, desde Santiago, a A Coruña o a Vigo. Hacia Vigo se puede entrar en Santiago o tomar el enlace de Conxo."""
    lines = ["lav-madrid-valladolid", "lav-olmedo-ourense", "lav-ourense-santiago", "eje-atlantico"]
    # Las dos líneas usan los mismos accesos a Ourense y Santiago.
    interior = "conv-ourense-santiago"
    abiertas = find_routes(graph, "madrid-chamartin", "santiago")
    assert [(r.length_km, r.time_min) for r in abiertas if interior in r.line_ids] == [
        (590.9, 169),
        (664.9, 242),
        (679.4, 256),
        (680.2, 254),
    ]
    # La salida por Sol desplaza dos recorridos largos por la 822.
    sin_sol = find_routes(graph, "madrid-chamartin", "santiago", Scenario(closures=[SOL]))
    assert [(r.length_km, r.time_min) for r in sin_sol if interior in r.line_ids][-2:] == [
        (742.0, None),
        (758.6, None),
    ]
    assert abiertas[0].line_ids == lines[:3]
    assert "conv-ourense-santiago:o-irixo:lalin" in abiertas[1].segment_ids
    for destino, largos in [
        ("a-coruna", [652.3, 726.4, 740.9, 741.7]),
        ("vigo-urzaiz", [681.3, 681.5]),
    ]:
        rutas = find_routes(graph, "madrid-chamartin", destino)
        assert [r.length_km for r in rutas if interior in r.line_ids] == largos
    # Si se cierra la 822 reaparecen los rodeos por la costa o Lugo que
    # quedan más allá de los doce primeros con la convencional abierta.
    corte_interior = "conv-ourense-santiago:o-irixo:lalin"
    # Con la 822 cerrada también hay dos accesos por Sol, uno por León.
    sin_822 = find_routes(
        graph, "madrid-chamartin", "santiago", Scenario(closures=[corte_interior])
    )
    assert [r.length_km for r in sin_822 if SOL in r.segment_ids] == [638.7, 808.8]
    sin_interior = Scenario(closures=[corte_interior, SOL])
    # Las variantes de la costa desplazan de las doce primeras opciones dos
    # rodeos por Lugo. Al cortar la 824 vuelven a salir ambos.
    por_redondela = find_routes(graph, "madrid-chamartin", "santiago", sin_interior)
    assert len(por_redondela) == MAX_ROUTES
    assert [
        (r.length_km, "faxil-san-amaro" in r.line_ids)
        for r in por_redondela
        if "arcade-redondela" in r.line_ids
    ] == [(831.2, False), (831.5, True)]
    cesantes = "arcade-redondela:bif-arcade:cesantes"
    to_santiago = find_routes(
        graph, "madrid-chamartin", "santiago", Scenario(closures=[cesantes, corte_interior, SOL])
    )
    # Las dos últimas rutas pasan por León y Lugo. Para seguir a Santiago
    # tienen que cambiar de sentido en la estación término de A Coruña.
    via_lugo = [r for r in to_santiago if "monforte-lugo-coruna" in r.line_ids]
    assert [r.length_km for r in via_lugo] == [831.8, 831.9]
    assert all("a-coruna" in r.reverse_node_ids for r in via_lugo)
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_santiago
        if "medina-del-campo-salamanca" not in r.line_ids
        and "ponferrada-monforte" not in r.line_ids
    ] == [(549.4, 126, lines[:3])]
    assert [
        r.length_km
        for r in to_santiago
        if "ponferrada-monforte" in r.line_ids and "monforte-lugo-coruna" not in r.line_ids
    ] == [
        717.1,
        717.1,
        724.5,
        761.1,
        793.5,
        808.0,
    ]
    todas = find_routes(graph, "madrid-chamartin", "a-coruna", sin_interior)
    assert len(todas) == MAX_ROUTES
    assert [(r.length_km, r.time_min) for r in todas if "monforte-lugo-coruna" in r.line_ids] == [
        (694.9, 198),
        (769.0, 271),
        (770.4, None),
        (770.4, None),
        (777.7, None),
        (783.5, 284),
    ]
    assert [(r.length_km, r.time_min) for r in todas if "lav-ourense-santiago" in r.line_ids] == [
        (610.9, 144),
        (684.9, 217),
        (699.4, 231),
        (762.1, None),
        (778.6, None),
        (778.6, None),
    ]
    # Al cortar la vía entre Guitiriz y Teixeiro vuelven a caber en la
    # lista todos los itinerarios de antes por Ourense y Santiago.
    to_coruna = find_routes(
        graph,
        "madrid-chamartin",
        "a-coruna",
        Scenario(closures=["monforte-lugo-coruna:guitiriz:teixeiro", corte_interior, SOL]),
    )
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_coruna
        if "medina-del-campo-salamanca" not in r.line_ids
        and "ponferrada-monforte" not in r.line_ids
    ] == [(610.9, 144, lines)]
    assert [r.length_km for r in to_coruna if "ponferrada-monforte" in r.line_ids] == [
        778.6,
        778.6,
        786.0,
        822.6,
        854.9,
        869.5,
    ]
    to_vigo = find_routes(graph, "madrid-chamartin", "vigo-urzaiz", sin_interior)
    assert len(to_vigo) == MAX_ROUTES
    assert (to_vigo[0].length_km, to_vigo[0].time_min, to_vigo[0].reverse_node_ids) == (
        607.4,
        161,
        ["redondela", "arcade"],
    )
    variantes = ["angueira-vilagarcia", "faxil-san-amaro"]
    caminos = [[], variantes[1:], variantes[:1], variantes]
    por_conxo = [
        r for r in to_vigo if r.line_ids[:3] == lines[:3] and "santiago" not in r.reverse_node_ids
    ]
    por_santiago = [
        r for r in to_vigo if r.line_ids[:3] == lines[:3] and "santiago" in r.reverse_node_ids
    ]
    assert [(r.length_km, r.time_min) for r in por_conxo] == [
        (639.8, 156),
        (640, 157),
        (641.7, 160),
        (641.9, 162),
    ]
    assert [(r.length_km, r.time_min) for r in por_santiago] == [
        (643.2, 159),
        (643.4, 161),
        (645.1, 163),
        (645.3, 165),
    ]
    along = find_routes(graph, "a-coruna", "vigo-urzaiz")
    assert [(r.length_km, r.time_min) for r in along] == [
        (155.3, 52),
        (155.5, 54),
        (157.1, 56),
        (157.3, 58),
    ]
    for rutas in (por_conxo, por_santiago, along):
        assert [[line for line in r.line_ids if line in variantes] for r in rutas] == caminos
    assert along[0].line_ids == lines[3:]
    solo_eje = Scenario(
        closures=[
            corte_interior,
            cesantes,
            "angueira-vilagarcia:bif-angueira:padron",
            "faxil-san-amaro:bif-faxil:portela",
        ]
    )
    sin_variantes = find_routes(graph, "madrid-chamartin", "vigo-urzaiz", solo_eje)
    assert [(r.length_km, r.time_min, r.line_ids) for r in sin_variantes[:2]] == [
        (639.8, 156, lines),
        (643.2, 159, lines),
    ]
    assert [r.length_km for r in sin_variantes if "ponferrada-monforte" in r.line_ids] == [
        807.5,
        807.5,
    ]
    assert sum(SOL in r.segment_ids for r in sin_variantes) == 2
    sin_sol = find_routes(
        graph, "madrid-chamartin", "vigo-urzaiz", Scenario(closures=[*solo_eje.closures, SOL])
    )
    assert [r.length_km for r in sin_sol if "ponferrada-monforte" in r.line_ids] == [
        807.5,
        807.5,
        810.9,
        810.9,
    ]


def test_cadiz_is_reached_from_madrid_through_seville(graph: Graph) -> None:
    """La alta velocidad y las vías de Cádiz se comunican por el cambiador de Majarabique."""
    to_cadiz = find_routes(graph, "madrid-puerta-de-atocha", "cadiz")
    assert (to_cadiz[0].length_km, to_cadiz[0].time_min, to_cadiz[0].line_ids) == (
        622.8,
        None,
        [LAV, "cordoba-sevilla-convencional", "sevilla-huelva", "sevilla-cadiz"],
    )
    assert to_cadiz[0].single_track_km == 1.7
    cambio = "enlace-cambiador-majarabique:majarabique:cambiador-majarabique"
    directo = f"{LAV}:majarabique:sevilla-santa-justa"
    acceso = "sevilla-huelva:sevilla-santa-justa:bif-los-naranjos"
    for a, b in [(MADRID, "cadiz"), ("cadiz", MADRID)]:
        corta = shortest_route(graph, a, b)
        assert corta and cambio in corta.segment_ids and directo not in corta.segment_ids
        assert corta.segment_ids == (
            to_cadiz[0].segment_ids if a == MADRID else to_cadiz[0].segment_ids[::-1]
        )
        assert shortest_route(graph, a, b, Scenario(closures=[directo])) == corta
        sin_cambio = shortest_route(graph, a, b, Scenario(closures=[cambio]))
        assert sin_cambio and sin_cambio.length_km == 722.4 and CONV in sin_cambio.line_ids
        # En Santa Justa no se salta de los andenes de ancho estándar a los de Cádiz.
        assert shortest_route(graph, a, b, Scenario(closures=[acceso])) is None
    # El último vuelve a la alta velocidad por Medina y evita Sevilla por San Jerónimo.
    assert all(CONV in r.line_ids for r in to_cadiz[1:-1])
    assert to_cadiz[-1].length_km == 1078.5 and SAN_JERONIMO in to_cadiz[-1].segment_ids
    from_sevilla = find_routes(graph, "sevilla-santa-justa", "cadiz")
    assert [(r.length_km, r.time_min, r.line_ids) for r in from_sevilla] == [
        (152.5, 49, ["sevilla-cadiz"])
    ]


def test_toledo_and_huesca_are_reached_by_their_branches(graph: Graph) -> None:
    """Los dos ramales cortos de alta velocidad: a Toledo, por la línea de Sevilla hasta La Sagra;
    a Huesca, por la de Barcelona hasta la bifurcación Huesca, junto a Zaragoza-Miraflores."""
    to_toledo = find_routes(graph, MADRID, "toledo")
    assert [(r.length_km, r.time_min, r.line_ids) for r in to_toledo] == [
        (75.1, 19, [LAV, "lav-la-sagra-toledo"])
    ]
    to_huesca = find_routes(graph, MADRID, "huesca")
    assert (to_huesca[0].length_km, to_huesca[0].time_min) == (390.7, 93)
    assert to_huesca[0].line_ids == ["lav-madrid-barcelona", "lav-zaragoza-huesca"]
    corte = "lav-zaragoza-huesca:bif-huesca:tardienta"
    cambio = (
        "enlace-cambiador-plasencia-de-jalon:union-plasencia-de-jalon:cambiador-plasencia-de-jalon"
    )
    for origen, destino in ((MADRID, "huesca"), ("huesca", MADRID)):
        por_jalon = shortest_route(graph, origen, destino, Scenario(closures=[corte]))
        assert por_jalon is not None and por_jalon.length_km == 392.8
        assert "cambiador-plasencia-de-jalon" in por_jalon.node_ids
        assert "zaragoza-miraflores" in por_jalon.node_ids
        por_henares = shortest_route(graph, origen, destino, Scenario(closures=[corte, cambio]))
        assert por_henares is not None and por_henares.length_km == 426.4
        assert "alcala-de-henares" in por_henares.node_ids
        assert "cambiador-plasencia-de-jalon" not in por_henares.node_ids
    from_zaragoza = find_routes(graph, "zaragoza-delicias", "huesca")
    assert [(r.length_km, r.time_min) for r in from_zaragoza] == [(84.2, 32), (84.2, 30)]
    tunel = "zaragoza-delicias-miraflores"
    monzon = "miraflores-tardienta-lleida"
    ramal = "lav-zaragoza-huesca"
    assert [r.line_ids for r in from_zaragoza] == [[tunel, monzon, ramal], [BCN, ramal]]
    assert [r.node_ids[-3:] for r in from_zaragoza] == [
        ["tardienta", "bif-hoya-de-huesca", "huesca"]
    ] * 2


def test_una_via_mixta_no_sirve_de_cambiador_entre_bifurcaciones() -> None:
    # Dos accesos paralelos en cada extremo. Al salir hay que conservar el ancho de entrada.
    groups = {"alta": "estandar", "regional": "iberico", "mixta": "estandar iberico"}
    nodes = {
        n: GraphNode(
            n,
            n,
            "bifurcacion" if n in ("x", "y") else "estacion",
            "local",
            groups if n in ("x", "y") else {},
        )
        for n in "abxycd"
    }
    edges = (
        Edge("ax", "alta", "a", "x", 1, 100, 1),
        Edge("bx", "regional", "b", "x", 2, 100, 1),
        Edge("mixta", "alta", "x", "y", 3, 100, 1),
        Edge("yc", "alta", "y", "c", 1, 100, 1),
        Edge("yd", "regional", "y", "d", 2, 100, 1),
    )
    lines = {"alta": "Alta velocidad", "regional": "Regional"}
    km: dict[str, dict[str, float]] = {
        "alta": {"a": 0, "x": 1, "y": 4, "c": 5},
        "regional": {"b": 0, "x": 2, "y": 5, "d": 7},
    }
    for order in [edges, tuple(reversed(edges))]:
        g = Graph(nodes, order, lines, km)
        for a, b in [("a", "c"), ("b", "d"), ("x", "d"), ("b", "y")]:
            for origin, destination in [(a, b), (b, a)]:
                (route,) = find_routes(g, origin, destination)
                assert route == shortest_route(g, origin, destination)
                assert route.segment_ids.count("mixta") == 1
                assert not find_routes(g, origin, destination, Scenario(closures=["mixta"]))
        for a, b in [("a", "d"), ("b", "c")]:
            for origin, destination in [(a, b), (b, a)]:
                assert not find_routes(g, origin, destination)
                assert shortest_route(g, origin, destination) is None


def test_tardienta_solo_comparte_el_tramo_de_tres_carriles(graph: Graph) -> None:
    tunel = "zaragoza-delicias-miraflores"
    monzon = "miraflores-tardienta-lleida"
    mixto = "lav-zaragoza-huesca:bif-hoya-de-huesca:huesca"
    for a, b in [(ZARAGOZA, "lleida-pirineus"), ("lleida-pirineus", ZARAGOZA)]:
        av, regional = find_routes(graph, a, b)
        assert (av.length_km, av.line_ids) == (140.2, [BCN])
        assert (regional.length_km, regional.time_min) == (192.2, 73)
        assert regional.line_ids == ([tunel, monzon] if a == ZARAGOZA else [monzon, tunel])
        assert {"zaragoza-portillo", "tardienta", "sarinena", "binefar"} <= set(regional.node_ids)
    for a, b in [(ZARAGOZA, "huesca"), ("huesca", ZARAGOZA)]:
        trenes = find_routes(graph, a, b)
        assert len(trenes) == 2 and all(mixto in r.segment_ids for r in trenes)
        assert not find_routes(graph, a, b, Scenario(closures=[mixto]))
    # No se sale de la vía estándar en Tardienta ni hacia Monzón ni hacia Villanueva.
    for nodo in ("granen", "villanueva-de-gallego"):
        for origen, destino in [(nodo, "bif-huesca"), ("bif-huesca", nodo)]:
            rutas = find_routes(graph, origen, destino)
            assert all(r.node_ids != [origen, "tardienta", destino] for r in rutas)
            assert all(
                not (
                    "bif-huesca" in r.node_ids
                    and "tardienta" in r.node_ids
                    and abs(r.node_ids.index("bif-huesca") - r.node_ids.index("tardienta")) == 1
                )
                for r in rutas
            )


def test_maravillas_invierte_en_el_anden_iberico_sin_entrar_al_cambiador(graph: Graph) -> None:
    central = "antequera-av"
    ana = "antequera-santa-ana"
    cambio = "cambiador-antequera"
    aguja = "aguja-antequera-sur"
    for a, b in [(central, "ronda"), ("ronda", central)]:
        rutas = find_routes(graph, a, b)
        (md,) = [r for r in rutas if "bif-las-maravillas" in r.node_ids]
        assert md.reverse_node_ids == [ana]
        i = md.node_ids.index(ana)
        assert md.node_ids[i - 1 : i + 2] == [aguja, ana, aguja]
        assert cambio not in md.node_ids and md.node_ids.count("bobadilla") == 1
        assert md.length_km == 90.8
        assert md.segment_ids[i - 1] == md.segment_ids[i]
    for a, b in [("puente-genil-herrera", "ronda"), ("ronda", "puente-genil-herrera")]:
        ruta = find_routes(graph, a, b)[0]
        assert ruta.node_ids.count(cambio) == 1
        assert ruta.reverse_node_ids == [] and ruta.node_ids.count(ana) == 1
        assert "bif-las-maravillas" not in ruta.node_ids


def test_las_dos_vias_de_antequera_comparten_estaciones_y_no_andenes(graph: Graph) -> None:
    ana = "antequera-santa-ana"
    centro = "antequera-av"
    for a, b in [(ana, centro), (centro, ana)]:
        rutas = find_routes(graph, a, b)
        (ib,) = [
            r
            for r in rutas
            if "bif-las-maravillas" in r.node_ids and "cambiador-antequera" not in r.node_ids
        ]
        (av,) = [r for r in rutas if "bif-bobadilla" in r.node_ids]
        assert (ib.length_km, av.length_km) == (16.8, 16.6)
        assert not set(ib.segment_ids) & set(av.segment_ids)
        assert "bobadilla" not in ib.node_ids
        assert ib.node_ids.count("aguja-las-maravillas") == 1


def test_en_el_regueron_no_se_cambia_de_ancho(graph: Graph) -> None:
    for desde, hasta in [("elx-parc", "cartagena"), ("cartagena", "elx-parc")]:
        ruta = find_routes(graph, desde, hasta)[0]
        assert ruta.reverse_node_ids == [MURCIA]
        assert ruta.segment_ids.count(f"{LAV_MURCIA}:aguja-el-regueron:{MURCIA}") == 2
        assert "elche-av" not in ruta.node_ids
        assert "alicante-terminal" not in ruta.node_ids
        assert "el-regueron" in ruta.node_ids
    # El acceso de tres carriles no une las vías ibéricas a la 046.
    for ruta in find_routes(graph, "elche-av", "cartagena"):
        assert "bif-vinalopo" in ruta.node_ids
    callosa = find_routes(graph, "callosa-de-segura-cox", "elx-parc")
    assert [r.length_km for r in callosa] == [377.6, 396.8, 397.1]
    for ruta in callosa:
        # Se llega al otro ancho pasando por Albacete, nunca en El Reguerón.
        assert "albacete-los-llanos" in ruta.node_ids
        assert "alicante-elx-murcia" in ruta.line_ids
        if "beniel" in ruta.node_ids:
            assert "hellin" in ruta.node_ids
            assert "murcia-del-carmen" in ruta.node_ids
        else:
            assert "valencia-xativa-alicante" in ruta.line_ids
        assert "chinchilla-murcia" in ruta.line_ids or "valencia-xativa-alicante" in ruta.line_ids


def test_de_cartagena_a_murcia_por_el_regueron(graph: Graph) -> None:
    for primero, ultimo in [("murcia-del-carmen", "cartagena"), ("cartagena", "murcia-del-carmen")]:
        camino = find_routes(graph, primero, ultimo)[0]
        nodos = [
            "murcia-del-carmen",
            "aguja-el-regueron",
            "bif-el-regueron",
            "balsicas-mar-menor",
            "torre-pacheco",
            "aguja-cartagena",
            "cartagena",
        ]
        if primero == "cartagena":
            nodos.reverse()
        assert list(camino.node_ids) == nodos
        assert sum(k.startswith("murcia-cartagena:") for k in camino.segment_ids) == 4
        assert sum(k.startswith("lav-monforte-murcia:") for k in camino.segment_ids) == 2


def test_los_accesos_a_guadix_se_juntan_despues_de_moreda(graph: Graph) -> None:
    for primero, ultimo in [
        ("granada", "almeria"),
        ("almeria", "granada"),
        ("moreda", "almeria"),
        ("almeria", "moreda"),
    ]:
        ruta = find_routes(graph, primero, ultimo)[0]
        granada = "granada" in (primero, ultimo)
        assert ("moreda" in ruta.node_ids) == (not granada)
        assert ("bif-almeria" in ruta.node_ids) == granada
        assert ruta.node_ids.count("bif-granada") == 1
        assert {"guadix", "hueneja-dolar", "gador", "huercal-viator"} <= set(ruta.node_ids)
        assert sum(i.startswith("moreda-guadix-almeria:") for i in ruta.segment_ids) == (
            8 if granada else 9
        )
        assert sum(i.startswith("enlace-moreda:") for i in ruta.segment_ids) == int(granada)


def test_el_camino_a_algeciras_pasa_una_sola_vez_por_bobadilla(graph: Graph) -> None:
    for a, b in [("osuna", "algeciras"), ("algeciras", "osuna")]:
        ruta = find_routes(graph, a, b)[0]
        assert {"campillos", "ronda", "gaucin", "san-roque-la-linea"} <= set(ruta.node_ids)
        assert ruta.node_ids.count("bobadilla") == 1
        assert "el-chorro" not in ruta.node_ids
        assert sum(i.startswith("bobadilla-ronda-algeciras:") for i in ruta.segment_ids) == 15


def test_el_camino_de_valencia_a_alcoi_usa_una_sola_estacion_en_xativa(graph: Graph) -> None:
    for a, b in [("valencia-estacio-del-nord", "alcoi"), ("alcoi", "valencia-estacio-del-nord")]:
        ruta = find_routes(graph, a, b)[0]
        assert {"xativa", "beniganim", "ontinyent", "cocentaina"} <= set(ruta.node_ids)
        assert ruta.node_ids.count("xativa") == 1
        assert ruta.reverse_node_ids == []
        assert len(ruta.segment_ids) == 2 + 11
        assert "silla" in ruta.node_ids
        assert "alzira" not in ruta.node_ids


def test_el_regional_de_leon_sigue_a_bilbao_sin_salto_en_mataporquera(graph: Graph) -> None:
    for a, b in [
        ("la-asuncion-universidad", "bilbao-la-concordia"),
        ("bilbao-la-concordia", "la-asuncion-universidad"),
    ]:
        (ruta,) = find_routes(graph, a, b)
        assert {"aranguren", "aranguren-apeadero", "mataporquera", "cistierna", "balmaseda"} <= set(
            ruta.node_ids
        )
        assert ruta.node_ids.count("aranguren") == ruta.node_ids.count("mataporquera") == 1
        assert ruta.reverse_node_ids == []
        assert len(ruta.segment_ids) == 50 + 13
    for a, b in [
        ("cistierna", "palencia"),
        ("guardo", "torrelavega"),
        ("la-asuncion-universidad", "leon"),
    ]:
        assert not find_routes(graph, a, b)
        assert not find_routes(graph, b, a)


def test_por_santander_a_bilbao_sin_salto_de_ancho(graph: Graph) -> None:
    for a, b in [("bilbao-la-concordia", "ferrol"), ("ferrol", "bilbao-la-concordia")]:
        (ruta,) = find_routes(graph, a, b)
        assert {"aranguren", "orejo", "santander", "llanes", "oviedo", "ribadeo"} <= set(
            ruta.node_ids
        )
        assert ruta.node_ids.count("santander") == 1
        assert ruta.reverse_node_ids == ["trubia"]
        assert len(ruta.segment_ids) == 38 + 53 + 51 + 35 + 9 + 9 + 1
    for a, b in [("aranguren", "palencia"), ("bilbao-la-concordia", "torrelavega")]:
        assert not find_routes(graph, a, b)
        assert not find_routes(graph, b, a)


def test_por_la_costa_solo_en_via_metrica(graph: Graph) -> None:
    for a, b in [("santander", "ferrol"), ("ferrol", "santander")]:
        (ruta,) = [r for r in find_routes(graph, a, b) if "llanes" in r.node_ids]
        assert {
            "oviedo",
            "ribadesella",
            "llanes",
            "cabezon-de-la-sal",
            "torrelavega-centro",
        } <= set(ruta.node_ids)
        assert "torrelavega" not in ruta.node_ids
        assert ruta.reverse_node_ids == ["trubia"]
        assert len(ruta.segment_ids) == 53 + 51 + 35 + 9 + 9 + 1
    for a, b in [
        ("llanes", "torrelavega"),
        ("infiesto", "leon"),
        ("soto-udrion", "palencia"),
        ("torrelavega-centro", "torrelavega"),
    ]:
        assert not find_routes(graph, a, b)
        assert not find_routes(graph, b, a)


def test_por_la_costa_se_invierte_en_trubia_y_no_en_la_aguja(graph: Graph) -> None:
    acceso = "oviedo-trubia:aguja-trubia:trubia"
    for origen, destino in (("ferrol", "oviedo"), ("oviedo", "ferrol")):
        por_costa = [r for r in find_routes(graph, origen, destino) if "ribadeo" in r.node_ids]
        (ruta,) = por_costa
        assert ruta.reverse_node_ids == ["trubia"]
        assert ruta.segment_ids.count(acceso) == 2
        assert ruta.node_ids.count("aguja-trubia") == 2
        assert len(ruta.segment_ids) == 51 + 35 + 9 + 9 + 1
        i = ruta.node_ids.index("trubia")
        assert ruta.node_ids[i - 1 : i + 2] == ["aguja-trubia", "trubia", "aguja-trubia"]
        assert "soto-udrion" in ruta.node_ids
        assert {"ribadeo", "pravia", "trubia", "cudillero"} <= set(ruta.node_ids)
    for a, b in [("vegadeo-pueblo", "gijon-sanz-crespo"), ("navia", "pontedeume")]:
        assert not find_routes(graph, a, b)
        assert not find_routes(graph, b, a)


def test_oviedo_and_gijon_are_reached_from_madrid(graph: Graph) -> None:
    """El camino a Asturias: de Madrid-Chamartín a Valladolid, de allí a León y, desde León, por
    la línea de Oviedo y Gijón. Los itinerarios convencionales por Ávila y Sahagún se
    unen en Madrid. En Asturias se puede ir por la variante o por la rampa de Pajares."""
    avila = [
        "madrid-avila-valladolid",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "palencia-leon",
        "leon-oviedo-gijon",
    ]
    pasillo = ["enlace-atocha-chamartin", "enlace-pasillo-verde", *avila]
    por_sol = ["enlace-tunel-sol", "enlace-pasillo-verde", *avila]
    lines = ["lav-madrid-valladolid", "lav-valladolid-leon", "palencia-leon", "leon-oviedo-gijon"]
    por_cambiador = [
        *lines[:2],
        "ramal-magaz",
        "venta-de-banos-palencia",
        "palencia-leon",
        "leon-oviedo-gijon",
    ]
    # Villallana y El Padrún multiplican por cuatro las combinaciones posibles.
    # Cerrando las dos variantes locales se ven los caminos largos por Ávila.
    olloniego = "variante-olloniego"
    lena = "villallana-ujo"
    por_rio = f"{lena}:desvio-villallana:ujo-sur"
    sin_rio = Scenario(closures=[por_rio])
    sin_variantes = Scenario(closures=[f"{olloniego}:padrun-sur:padrun-norte", por_rio])
    formas = [
        lines,
        por_cambiador,
        [*lines, "rampa-pajares"],
        [*por_cambiador, "rampa-pajares"],
        avila,
    ]
    for destino, km in (
        (
            "oviedo",
            [445.5, 446.0, 446.3, 446.8, 452.8, 453.4, 453.7, 454.2, 482.5, 483.0, 483.3, 483.8],
        ),
        (
            "gijon-sanz-crespo",
            [477.1, 477.6, 477.9, 478.5, 484.5, 485.0, 485.3, 485.8, 514.1, 514.6, 514.9, 515.4],
        ),
    ):
        caminos = find_routes(graph, "madrid-chamartin", destino)
        assert [c.length_km for c in caminos] == km
        assert [c.line_ids for c in caminos] == [
            [*forma, *desvios]
            for forma in formas[:3]
            for desvios in ([], [lena], [olloniego], [lena, olloniego])
        ]
    for destino, distancias in [
        ("oviedo", [445.5, 446.3, 452.8, 453.7, 482.5, 483.3, 489.8, 490.6, 521.8, 522.6]),
        (
            "gijon-sanz-crespo",
            [477.1, 477.9, 484.5, 485.3, 514.1, 514.9, 521.5, 522.3, 553.5, 554.3],
        ),
    ]:
        caminos = find_routes(graph, "madrid-chamartin", destino, sin_rio)
        assert len(caminos) == 12
        vias = [c for c in caminos if "medina-del-campo-salamanca" not in c.line_ids]
        assert [c.length_km for c in vias] == distancias
        assert [c.line_ids for c in vias] == [
            v for forma in formas for v in (forma, [*forma, olloniego])
        ]
    to_oviedo = find_routes(graph, "madrid-chamartin", "oviedo", sin_variantes)
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_oviedo
        if "medina-del-campo-salamanca" not in r.line_ids
    ] == [
        (445.5, None, lines),
        (452.8, None, por_cambiador),
        (482.5, None, [*lines, "rampa-pajares"]),
        (489.8, None, [*por_cambiador, "rampa-pajares"]),
        (521.8, None, avila),
        (536.3, None, pasillo),
        (537.1, None, por_sol),
        (558.8, None, [*avila, "rampa-pajares"]),
        (573.3, None, [*pasillo, "rampa-pajares"]),
        (574.1, None, [*por_sol, "rampa-pajares"]),
    ]
    to_gijon = find_routes(graph, "madrid-chamartin", "gijon-sanz-crespo", sin_variantes)
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_gijon
        if "medina-del-campo-salamanca" not in r.line_ids
    ] == [
        (477.1, None, lines),
        (484.5, None, por_cambiador),
        (514.1, None, [*lines, "rampa-pajares"]),
        (521.5, None, [*por_cambiador, "rampa-pajares"]),
        (553.5, None, avila),
        (568.0, None, pasillo),
        (568.7, None, por_sol),
        (590.4, None, [*avila, "rampa-pajares"]),
        (605.0, None, [*pasillo, "rampa-pajares"]),
        (605.7, None, [*por_sol, "rampa-pajares"]),
    ]
    assert [(leg.from_node_id, leg.to_node_id) for leg in to_gijon[0].legs] == [
        ("madrid-chamartin", "valladolid-campo-grande"),
        ("valladolid-campo-grande", "aguja-iberica-vilecha"),
        ("aguja-iberica-vilecha", "leon"),
        ("leon", "gijon-sanz-crespo"),
    ]
    from_leon = find_routes(graph, "leon", "oviedo")
    assert [(r.length_km, r.time_min, r.line_ids) for r in from_leon] == [
        (100.9, 41, lines[3:]),
        (101.5, 42, [*lines[3:], lena]),
        (101.8, 42, [*lines[3:], olloniego]),
        (102.3, 42, [*lines[3:], lena, olloniego]),
        (137.9, 74, [*lines[3:], "rampa-pajares"]),
        (138.4, 75, [*lines[3:], "rampa-pajares", lena]),
        (138.7, 75, [*lines[3:], "rampa-pajares", olloniego]),
        (139.3, 75, [*lines[3:], "rampa-pajares", lena, olloniego]),
    ]
    assert {e.line_id for e in graph.edges_at("leon")} == set(lines[1:])


def test_los_trenes_del_sil_invierten_la_marcha_una_vez_en_monforte(graph: Graph) -> None:
    monforte = "monforte-de-lemos"
    for a, b in [("ponferrada", "ourense"), ("ourense", "ponferrada")]:
        camino = find_routes(graph, a, b)[0]
        assert camino.node_ids.count(monforte) == 1
        assert camino.reverse_node_ids == [monforte]
        assert find_routes(graph, a, monforte)[0].reverse_node_ids == []
        assert find_routes(graph, monforte, b)[0].reverse_node_ids == []


def test_ourense_and_zamora_are_reached_from_madrid(graph: Graph) -> None:
    """El camino a Galicia: de Madrid-Chamartín por la línea de Valladolid hasta la bifurcación
    Medina y, desde allí, por la de Olmedo a Ourense. Los rodeos por León pasan por Monforte."""
    lines = ["lav-madrid-valladolid", "lav-olmedo-ourense"]
    to_ourense = find_routes(graph, "madrid-chamartin", "ourense")
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_ourense
        if "medina-del-campo-salamanca" not in r.line_ids
        and "ponferrada-monforte" not in r.line_ids
    ] == [(461.4, 104, lines)]
    assert [r.length_km for r in to_ourense if "ponferrada-monforte" in r.line_ids] == [
        629.1,
        629.1,
        636.5,
        673.1,
        705.5,
        720.0,
        720.7,
    ]
    # Los dos caminos de igual longitud por el Bierzo se separan al sur de León.
    por_leon = [r for r in to_ourense if r.length_km == 629.1]
    assert {
        tuple(n for n in r.node_ids if n in {"cambiador-vilecha", "cambiador-clasificacion"})
        for r in por_leon
    } == {("cambiador-vilecha",), ("cambiador-clasificacion",)}
    assert all(
        r.line_ids[-3:] == ["astorga-ponferrada", "ponferrada-monforte", "monforte-ourense"]
        for r in por_leon
    )
    to_zamora = find_routes(graph, "madrid-chamartin", "zamora")
    por_avila = ["madrid-avila-valladolid", "medina-zamora-sanabria"]
    assert [
        (r.length_km, r.time_min, r.line_ids)
        for r in to_zamora
        if "medina-del-campo-salamanca" not in r.line_ids
    ] == [
        (231.5, 49, lines),
        (297.2, 135, por_avila),
        (311.7, 149, ["enlace-atocha-chamartin", "enlace-pasillo-verde", *por_avila]),
        (312.5, 147, ["enlace-tunel-sol", "enlace-pasillo-verde", *por_avila]),
    ]
    assert [(leg.from_node_id, leg.to_node_id) for leg in to_ourense[0].legs] == [
        ("madrid-chamartin", "bif-medina"),
        ("bif-medina", "ourense"),
    ]
    # Desde la 080 se continúa en ancho estándar hacia Levante. Un cambio
    # de grupo en Chamartín para llegar por Recoletos acortaría mal la ruta.
    for a, b in [("ourense", "alicante-terminal"), ("alicante-terminal", "ourense")]:
        routes = find_routes(graph, a, b)
        assert [r.length_km for r in routes[:3]] == [948.0, 959.2, 984.6]
        assert "madrid-chamartin" in routes[0].node_ids
        assert "madrid-puerta-de-atocha" not in routes[0].node_ids
        assert "paso-bajo-atocha" in routes[0].node_ids
        assert "enlace-atocha-chamartin" not in routes[0].line_ids
        assert routes[0].time_min == 212
    assert graph.edges_at("bif-medina") and {
        e.line_id for e in graph.edges_at("bif-medina")
    } == set(lines)


def test_perales_y_la_inversion_en_atocha_en_ambos_sentidos(graph: Graph) -> None:
    link = "enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes"
    for a, b in [(BARCELONA, "sevilla-santa-justa"), ("sevilla-santa-justa", BARCELONA)]:
        direct, directa_av, por_jalon, jalon_av, station, estacion_av = find_routes(graph, a, b)[:6]
        for cambio, av in [(direct, directa_av), (por_jalon, jalon_av), (station, estacion_av)]:
            assert "cambiador-majarabique" in cambio.node_ids
            assert "cambiador-majarabique" not in av.node_ids
            assert av.reverse_node_ids == cambio.reverse_node_ids
            assert (link in av.segment_ids) == (link in cambio.segment_ids)
        # La llegada por el cambiador y la directa redondean distinto al invertir en Atocha.
        assert (direct.length_km, directa_av.length_km) == (1070.2, 1070.2)
        assert (por_jalon.length_km, jalon_av.length_km) == (1077.3, 1077.4)
        for ruta in (por_jalon, jalon_av):
            assert link in ruta.segment_ids and MADRID not in ruta.node_ids
            assert {
                "cambiador-plasencia-de-jalon",
                "cambiador-zaragoza-delicias",
                "casetas",
            } <= set(ruta.node_ids)
            assert not ruta.reverse_node_ids
        assert (station.length_km, estacion_av.length_km) == (1090.4, 1090.5)
        assert link in direct.segment_ids and MADRID not in direct.node_ids
        assert link not in station.segment_ids and station.reverse_node_ids == [MADRID]
        for closed, first in [(link, station), (f"{BCN}:{MADRID}:bif-vallecas-av", direct)]:
            assert find_routes(graph, a, b, Scenario(closures=[closed]))[0] == first
    for a, b in [(MADRID, "bif-vallecas-av"), (MADRID, "bif-los-gavilanes")]:
        for start, end in [(a, b), (b, a)]:
            (short,) = find_routes(graph, start, end)
            assert link not in short.segment_ids and len(short.segment_ids) == 1


def test_la_276_continua_la_240_en_los_dos_sentidos(graph: Graph) -> None:
    calders = "sant-vicenc-de-calders"
    access = "hospitalet-sants:l-hospitalet-de-llobregat:barcelona-sants"
    coast = f"{COSTA}:{calders}:vilanova-i-la-geltru"
    for a, b in [(calders, BARCELONA), (BARCELONA, calders)]:
        short, inland = find_routes(graph, a, b)
        assert [short.length_km, inland.length_km] == [59.6, 74.8]
        assert coast in short.segment_ids and access not in short.segment_ids
        assert access in inland.segment_ids and coast not in inland.segment_ids
        assert len(inland.segment_ids) == 7 and not inland.reverse_node_ids
        for closed, remaining in ((coast, inland), (access, short)):
            paths = find_routes(graph, a, b, Scenario(closures=[closed]))
            assert [p.segment_ids for p in paths] == [remaining.segment_ids]


@pytest.mark.parametrize("order", [("BC", "BD"), ("BD", "BC")])
def test_dos_enlaces_con_un_brazo_comun(order: tuple[str, str]) -> None:
    # Los triángulos ABC y ABD comparten AB. Solo entre B y C se puede invertir en A.
    nodes = {n: GraphNode(n, n, "estacion", "principal") for n in "ABCD"}
    lines = ("AB", "AC", "AD", *order)
    network = Graph(
        nodes,
        tuple(Edge(s, s, s[0], s[1], 1, 100, 2) for s in lines),
        {s: s for s in lines},
        {s: {s[0]: 0.0, s[1]: 1.0} for s in lines},
        link_of={s: "A" + s[1] for s in order},
        link_reversal_at={"BC": "A"},
    )
    assert network.link_sides()["AB"] == {"BD": 1, "BC": 1}
    for start, end in [("B", "C"), ("C", "B")]:
        direct, via = find_routes(network, start, end)
        assert direct.segment_ids == ["BC"] and not direct.reverse_node_ids
        assert via.node_ids == [start, "A", end] and via.reverse_node_ids == ["A"]
        assert find_routes(network, start, end, Scenario(closures=["BC"])) == [via]
    for start, end in [("B", "D"), ("D", "B")]:
        (only,) = find_routes(network, start, end)
        assert only.segment_ids == ["BD"]
        assert not find_routes(network, start, end, Scenario(closures=["BD"]))


def test_dos_accesos_a_la_costa_desde_valencia_en_ambos_sentidos(graph: Graph) -> None:
    sorolla = "valencia-joaquin-sorolla"
    nord = "valencia-estacio-del-nord"
    castello = "castello-de-la-plana"
    jesus = "bif-jesus"
    uic = "bif-joaquin-sorolla-uic"
    font = "valencia-la-font-de-sant-lluis"
    tension = "cambio-tension-jesus"
    enlace = "enlace-jesus-joaquin-sorolla"
    acceso = f"{enlace}:{jesus}:{tension}"
    for origen, km, nodos in [
        (MADRID, 462.6, [jesus, sorolla, jesus, tension, uic, font]),
        (sorolla, 72.9, [sorolla, jesus, tension, uic, font]),
        (nord, 73.7, [nord, uic, font]),
    ]:
        for a, b, orden in [(origen, castello, nodos), (castello, origen, nodos[::-1])]:
            ruta = find_routes(graph, a, b)[0]
            assert ruta.length_km == km
            assert ruta.reverse_node_ids == ([sorolla] if origen == MADRID else [])
            assert [
                n for n in ruta.node_ids if n in {sorolla, nord, jesus, tension, uic, font}
            ] == orden
            assert ruta.segment_ids.count(acceso) == (0 if origen == nord else 1)
            if origen == MADRID:
                assert ruta.segment_ids.count(f"{LAV_VALENCIA}:{jesus}:{sorolla}") == 2
            corte = find_routes(graph, a, b, Scenario(closures=[acceso]))
            assert all(acceso not in r.segment_ids for r in corte)
            if origen == nord:
                assert corte == [ruta]
            elif origen == sorolla:
                # Sin la 044 solo se alcanza la costa por el rodeo de Cuenca y Albacete.
                (rodeo,) = corte
                assert rodeo.length_km == 608.0
                assert rodeo.reverse_node_ids == ["cuenca-fernando-zobel"]
                assert "albacete-los-llanos" in rodeo.node_ids


def test_los_enlaces_de_montijo_no_obligan_a_doblar_en_san_nicolas(graph: Graph) -> None:
    """La 520 se aparta de la 026. Este y Oeste son escapes orientados, no triángulos."""
    enlace = "enlace-bif-la-isla"
    este = "enlace-montijo-este"
    oeste = "enlace-montijo-oeste"
    for origen, combinaciones in (
        ("merida", {(), (oeste,), (enlace,), (enlace, este), (enlace, este, oeste)}),
        ("caceres", {(), (este,), (este, oeste)}),
    ):
        for a, b in ((origen, "badajoz"), ("badajoz", origen)):
            caminos = [
                r
                for r in find_routes(graph, a, b)
                if origen == "merida" or "merida" not in r.node_ids
            ]
            assert len(caminos) == len(combinaciones)
            assert shortest_route(graph, a, b) == find_routes(graph, a, b)[0]
            assert {
                tuple(
                    s.split(":")[0]
                    for s in r.segment_ids[:: 1 if a == origen else -1]
                    if s.split(":")[0] in {enlace, este, oeste}
                )
                for r in caminos
            } == combinaciones
            assert all(
                ("montijo" in r.node_ids) == ("montijo-el-molino" in r.node_ids)
                and "bif-san-nicolas" in r.node_ids
                for r in caminos
            )


def test_no_route_turns_a_corner_of_the_link_triangle(graph: Graph) -> None:
    """El enlace de Monforte del Cid cierra un triángulo con la línea de Alicante y la de Murcia,
    y de un lado a otro solo se pasa invirtiendo la marcha: ningún recorrido lo hace. Lo mismo
    sucede en Soto de Cerrato, de Aljucén a La Isla y en los túneles de Recoletos y Sol.
    En Madrid, tampoco se puede ir de Atocha a Chamartín dando la vuelta por la bifurcación
    de Torrejón de Velasco."""
    assert graph.link_of == {
        "enlace-perales-del-rio": BCN,
        "ramal-magaz": "valladolid-burgos",
        "enlace-cambiador-villamuriel": "lav-valladolid-leon",
        "enlace-cambiador-burgos": "lav-venta-de-banos-burgos",
        "enlace-cambiador-vilecha": "lav-valladolid-leon",
        "enlace-cambiador-clasificacion": "lav-valladolid-leon",
        "enlace-quintana-raneros": "palencia-leon",
        "enlace-jesus-joaquin-sorolla": LAV_VALENCIA,
        "hospitalet-sants": "sant-vicenc-vilafranca",
        "enlace-blancales-yeles": LAV_VALENCIA,
        "enlace-conxo": "eje-atlantico",
        "enlace-guillarei": "ourense-vigo-guixar",
        "enlace-altsasu-vitoria": "pamplona-altsasu",
        "enlace-cambiador-zaragoza": "zaragoza-castejon-logrono",
        "enlace-cambiador-plasencia-de-jalon": BCN,
        "enlace-espeluy": CONV,
        "enlace-grisen": "zaragoza-castejon-logrono",
        "enlace-san-jeronimo": "sevilla-huelva",
        "enlace-gobantes-bobadilla": LAV_GRANADA,
        "enlace-monforte-del-cid": LAV_MURCIA,
        "enlace-soto-de-cerrato": "lav-venta-de-banos-burgos",
        "enlace-aljucen-la-garrovilla": "la-isla-san-nicolas",
        "enlace-bif-la-isla": "lav-plasencia-badajoz",
        "enlace-montijo-este": "lav-plasencia-badajoz",
        "enlace-montijo-oeste": "lav-plasencia-badajoz",
        "enlace-atocha-chamartin": LAV,
        "enlace-tunel-sol": LAV,
        "enlace-la-encina-caudete": "valencia-xativa-alicante",
        "enlace-principe-pio-pinar": "madrid-avila-valladolid",
        "enlace-pasillo-verde": "convencional-madrid-alcazar-cordoba",
        "enlace-medina-av-salamanca": "lav-olmedo-ourense",
        "enlace-el-chaparral-arroyo-de-la-herrera": "lav-plasencia-badajoz",
        "enlace-cambiador-antequera": LAV_MALAGA,
        "enlace-cambiador-majarabique": LAV,
        "enlace-moreda": "moreda-guadix-almeria",
    }
    side_alicante = f"{LAV_ALICANTE}:bif-murcia:monforte-del-cid-av"
    side_murcia = f"{LAV_MURCIA}:bif-murcia:bif-vinalopo"
    all_sides = graph.link_sides()
    assert {
        s: (link, n)
        for s, sides in all_sides.items()
        for link, n in sides.items()
        if link == "enlace-monforte-del-cid"
    } == {
        LINK: ("enlace-monforte-del-cid", 0),
        side_alicante: ("enlace-monforte-del-cid", 1),
        side_murcia: ("enlace-monforte-del-cid", 2),
    }
    # La misma vía de la 084 queda entre las dos salidas a los cambiadores de León.
    assert all_sides["lav-valladolid-leon:aguja-cambiador-vilecha:bif-estadio-municipal"] == {
        "enlace-cambiador-vilecha": 1,
        "enlace-cambiador-clasificacion": 1,
    }
    tunnel = "enlace-atocha-chamartin"
    perales = "enlace-perales-del-rio"
    sol = "enlace-tunel-sol"
    assert all_sides[f"{LAV}:{MADRID}:bif-los-gavilanes"] == {tunnel: 2, sol: 2, perales: 1}
    assert {s: links[perales] for s, links in all_sides.items() if perales in links} == {
        f"{perales}:bif-vallecas-av:bif-los-gavilanes": 0,
        f"{LAV}:{MADRID}:bif-los-gavilanes": 1,
        f"{BCN}:{MADRID}:bif-vallecas-av": 2,
    }
    assert {
        s: n
        for s, sides in all_sides.items()
        for link, n in sides.items()
        if link not in ("enlace-monforte-del-cid", perales)
    } == {
        "hospitalet-sants:l-hospitalet-de-llobregat:barcelona-sants": 0,
        "enlace-cambiador-antequera:antequera-santa-ana:cambiador-antequera": 0,
        "enlace-cambiador-majarabique:majarabique:cambiador-majarabique": 0,
        f"{LAV}:majarabique:sevilla-santa-justa": 1,
        "enlace-moreda:bif-almeria:bif-granada": 0,
        "enlace-espeluy:bif-espeluy-linares:bif-espeluy-jaen": 0,
        "espeluy-jaen:bif-espeluy-estacion:bif-espeluy-jaen": 1,
        f"{CONV}:bif-espeluy-linares:bif-espeluy-estacion": 2,
        "linares-baeza-moreda-granada:moreda:bif-almeria": 1,
        "moreda-guadix-almeria:moreda:bif-granada": 2,
        "enlace-cambiador-clasificacion:bif-estadio-municipal:cambiador-clasificacion": 0,
        "enlace-cambiador-vilecha:aguja-cambiador-vilecha:cambiador-vilecha": 0,
        "enlace-quintana-raneros:bif-quintana:rio-bernesga": 0,
        "lav-valladolid-leon:aguja-cambiador-vilecha:bif-estadio-municipal": 1,
        "palencia-leon:bif-rio-bernesga:bif-quintana": 1,
        "ramal-magaz:aguja-villalobon:bif-villamuriel-de-cerrato": 0,
        "ramal-magaz:bif-villamuriel-de-cerrato:magaz": 0,
        "venta-de-banos-palencia:venta-de-banos:aguja-villalobon": 1,
        "valladolid-burgos:venta-de-banos:magaz": 2,
        "enlace-cambiador-zaragoza:cambiador-zaragoza-delicias:aguja-cim-zaragoza": 0,
        "enlace-cambiador-plasencia-de-jalon:bif-plasencia-de-jalon:union-plasencia-de-jalon": 0,
        "lav-madrid-barcelona:bif-plasencia-de-jalon:bif-moncasi": 1,
        "zaragoza-castejon-logrono:zaragoza-delicias:aguja-cim-zaragoza": 1,
        "enlace-grisen:grisen:cabanas-de-ebro": 0,
        "guadalajara-casetas:grisen:casetas": 1,
        "zaragoza-castejon-logrono:casetas:alagon": 2,
        "zaragoza-castejon-logrono:alagon:cabanas-de-ebro": 2,
        "enlace-blancales-yeles:bif-blancales:bif-yeles": 0,
        f"{LAV_VALENCIA}:bif-torrejon-de-velasco:bif-blancales": 2,
        f"{LAV}:bif-torrejon-de-velasco:bif-yeles": 1,
        "enlace-altsasu-vitoria:bif-km-231-5:bif-altsasu": 0,
        "vitoria-irun:bif-altsasu:altsasu": 1,
        "pamplona-altsasu:bif-km-231-5:altsasu": 2,
        "enlace-conxo:bif-conxo:bif-rio-sar": 0,
        "enlace-guillarei:aguja-guillarei-norte:aguja-guillarei-tui": 0,
        "ourense-vigo-guixar:guillarei:aguja-guillarei-norte": 2,
        "guillarei-tui:guillarei:aguja-guillarei-tui": 1,
        "lav-ourense-santiago:bif-conxo:santiago": 1,
        "eje-atlantico:santiago:bif-rio-sar": 2,
        "enlace-gobantes-bobadilla:bif-gobantes:bif-bobadilla": 0,
        f"{LAV_MALAGA}:antequera-santa-ana:bif-gobantes": 1,
        f"{LAV_GRANADA}:antequera-santa-ana:bif-bobadilla": 2,
        "enlace-la-encina-caudete:la-encina:caudete": 0,
        "enlace-principe-pio-pinar:aguja-bif-chamartin:pinar-de-las-rozas": 0,
        "madrid-avila-valladolid:pitis:pinar-de-las-rozas": 1,
        "enlace-el-chaparral-arroyo-de-la-herrera:bif-el-chaparral:arroyo-de-la-herrera": 0,
        "lav-plasencia-badajoz:bif-san-esteban:arroyo-de-la-herrera": 1,
        "alcazar-albacete:la-encina:bif-la-encina": 1,
        "valencia-xativa-alicante:bif-la-encina:caudete": 2,
        "enlace-soto-de-cerrato:bif-soto-de-cerrato:aguja-soto-cerrato": 0,
        "lav-valladolid-leon:bif-venta-de-banos:aguja-soto-cerrato": 1,
        "enlace-cambiador-villamuriel:bif-cambiador-villamuriel:curva-villamuriel": 0,
        "lav-valladolid-leon:bif-cambiador-villamuriel:bif-cerrato": 1,
        "lav-venta-de-banos-burgos:bif-venta-de-banos:bif-soto-de-cerrato": 2,
        "enlace-aljucen-la-garrovilla:aljucen:bif-la-isla": 0,
        "enlace-bif-la-isla:bif-la-isla:bif-la-isla-026": 0,
        "enlace-montijo-este:bif-montijo-este-026:bif-montijo-este": 0,
        "enlace-montijo-oeste:bif-montijo-oeste:bif-montijo-oeste-026": 0,
        "lav-plasencia-badajoz:bif-granja-las-encinas:bif-la-isla-026": 1,
        "lav-plasencia-badajoz:bif-montijo-este-026:bif-montijo-oeste-026": 1,
        f"{tunnel}:madrid-puerta-de-atocha:madrid-recoletos": 0,
        f"{tunnel}:madrid-recoletos:madrid-nuevos-ministerios": 0,
        f"{tunnel}:madrid-nuevos-ministerios:madrid-chamartin": 0,
        SOL: 0,
        f"{sol}:paso-nuevos-ministerios-sol:madrid-chamartin": 0,
        f"{LAV_VALENCIA}:madrid-chamartin:paso-bajo-atocha": 1,
        f"{LAV_VALENCIA}:paso-bajo-atocha:bif-torrejon-de-velasco": 1,
        f"{LAV}:madrid-puerta-de-atocha:bif-los-gavilanes": 2,
        f"{LAV}:bif-los-gavilanes:bif-torrejon-de-velasco": 2,
    }
    # Entre Atocha y Chamartín solo se usan las vías de ancho ibérico.
    for a, b in [(MADRID, "madrid-chamartin"), ("madrid-chamartin", MADRID)]:
        rutas = find_routes(graph, a, b)
        assert [(r.length_km, r.line_ids) for r in rutas] == [(8.0, [tunnel]), (8.7, [sol])]
        assert set(rutas[0].node_ids) & set(rutas[1].node_ids) == {a, b}
        for camino, alternativo in (rutas, rutas[::-1]):
            for tramo in camino.segment_ids:
                assert find_routes(graph, a, b, Scenario(closures=[tramo])) == [alternativo]
    assert find_routes(graph, "merida", "badajoz")[0].length_km == 59.1
    por_magaz, por_cambiador, por_soto, por_venta = find_routes(
        graph, "palencia", "burgos-rosa-manzano"
    )
    assert [r.length_km for r in (por_magaz, por_soto, por_venta)] == [91.3, 93.7, 99.9]
    assert "magaz" in por_magaz.node_ids and "venta-de-banos" not in por_magaz.node_ids
    assert "bif-soto-de-cerrato" in por_soto.node_ids
    assert por_cambiador.length_km == 93.6
    assert (
        VILLAMURIEL in por_cambiador.segment_ids and "bif-soto-de-cerrato" in por_cambiador.node_ids
    )
    assert VILLAMURIEL not in por_soto.segment_ids
    assert por_venta.reverse_node_ids == ["venta-de-banos"]
    # y ningún recorrido pasa del túnel a una de las dos líneas de alta velocidad hacia el sur
    out_of_atocha = f"{LAV}:madrid-puerta-de-atocha:bif-los-gavilanes"
    for route in find_routes(graph, "madrid-chamartin", CORDOBA):
        assert tunnel not in route.line_ids or out_of_atocha not in route.segment_ids
    sides = {LINK, side_alicante, side_murcia}
    for start, end in (
        (MADRID, MURCIA),
        (MADRID, "alicante-terminal"),
        ("alicante-terminal", MURCIA),
        ("villena-av", "elche-av"),
    ):
        for route in find_routes(graph, start, end, max_ratio=None):
            cruces = sides.intersection(route.segment_ids)
            assert len(cruces) <= 1
            if not cruces:
                if "hellin" in route.node_ids:
                    assert "chinchilla-murcia" in route.line_ids
                    assert MURCIA in route.node_ids and "albacete-los-llanos" in route.node_ids
                elif end == "alicante-terminal":
                    assert "valencia-xativa-alicante" in route.line_ids
                else:
                    assert end == MURCIA and "alicante-elx-murcia" in route.line_ids
    # Hay un rodeo de Monforte a Vinalopó por Albacete y Murcia.
    # No se pasa de un ancho a otro en la terminal de Alicante.
    for side in sides:
        rings = closure_detours(graph, side).detours
        if side == LINK:
            assert [r.route.length_km for r in rings] == [374.9]
            assert "hellin" in rings[0].route.node_ids
        assert rings
        for ring in rings:
            if "hellin" in ring.route.node_ids:
                assert "chinchilla-murcia" in ring.route.line_ids
                assert MURCIA in ring.route.node_ids
            else:
                assert "valencia-xativa-alicante" in ring.route.line_ids
            assert len((sides - {side}).intersection(ring.route.segment_ids)) <= 1
            assert ring.route.length_km > ring.closed_line_length_km


def _turns_made(graph: Graph, route: Route) -> list[tuple[str, str, str]]:
    """Los pasos de un recorrido por un nodo que no es estación: nodo, tramo de llegada y de salida."""
    made = []
    for node_id, before, after in zip(
        route.node_ids[1:-1], route.segment_ids[:-1], route.segment_ids[1:], strict=True
    ):
        if graph.nodes[node_id].kind != "estacion":
            made.append((node_id, before, after))
    return made


def test_the_network_tells_which_way_each_segment_leaves_every_junction(graph: Graph) -> None:
    """Los lados de cada nodo que no es estación viajan en el índice de la red (``turns``)."""
    stations = {n for n, node in graph.nodes.items() if node.kind == "estacion"}
    assert graph.turns and not stations & set(graph.turns)
    # cada tramo del grafo tiene lado en sus dos extremos, salvo donde el extremo es una estación
    for edge in graph.edges:
        for node_id in (edge.a, edge.b):
            assert node_id in stations or edge.id in graph.turns[node_id]
    # la bifurcación de Málaga: la línea de Málaga y la de Sevilla salen juntas hacia el sur, y
    # el tramo de Córdoba, hacia el otro lado
    sides = graph.turns["bif-malaga"]
    to_malaga, to_sevilla, to_cordoba = (
        f"{LAV_MALAGA}:bif-malaga:la-marota",
        f"{LAV}:bif-malaga:majarabique",
        f"{LAV}:cordoba:bif-malaga",
    )
    assert sides[to_malaga] == sides[to_sevilla] != sides[to_cordoba]
    # y la de Torrejón de Velasco: las dos líneas de Madrid llegan juntas por el norte
    sides = graph.turns["bif-torrejon-de-velasco"]
    from_atocha = f"{LAV}:bif-los-gavilanes:bif-torrejon-de-velasco"
    from_chamartin = f"{LAV_VALENCIA}:paso-bajo-atocha:bif-torrejon-de-velasco"
    assert sides[from_atocha] == sides[from_chamartin]


def test_de_sevilla_a_malaga_por_el_chorro_o_por_cordoba(graph: Graph) -> None:
    """El regional sigue la 422 hacia los andenes ibéricos de Santa Ana.
    Por la alta velocidad sí se invierte la marcha en Córdoba.
    """
    sevilla, malaga = "sevilla-santa-justa", "malaga-maria-zambrano"
    via, desde_400, route, dos_cambios, mixto = find_routes(graph, sevilla, malaga)
    assert (desde_400.length_km, desde_400.reverse_node_ids) == (295.7, [CORDOBA])
    assert (dos_cambios.length_km, dos_cambios.reverse_node_ids) == (311.0, [CORDOBA])
    for por_cambiador, directo in [(desde_400, route), (dos_cambios, mixto)]:
        assert por_cambiador.line_ids == [
            "sevilla-huelva",
            "cordoba-sevilla-convencional",
            *directo.line_ids,
        ]
        assert "cambiador-majarabique" in por_cambiador.node_ids
        assert "cambiador-majarabique" not in directo.node_ids
    assert "cambiador-antequera" in dos_cambios.node_ids
    # Con el cambiador también se puede volver al ancho ibérico para bajar por El Chorro.
    assert (mixto.length_km, mixto.reverse_node_ids) == (311.0, [CORDOBA])
    assert mixto.line_ids == [
        LAV,
        LAV_MALAGA,
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
    ]
    assert mixto.node_ids.count("cambiador-antequera") == 1
    assert "el-chorro-caminito-del-rey" in mixto.node_ids
    assert "cambiador-antequera" not in via.node_ids + route.node_ids
    assert (via.length_km, via.reverse_node_ids) == (219.7, [])
    assert via.line_ids == ["sevilla-cadiz", "utrera-osuna-bobadilla", "bobadilla-el-chorro-malaga"]
    assert via.segment_ids[-6] == "bobadilla-el-chorro-malaga:bobadilla:el-chorro-caminito-del-rey"
    assert "bif-utrera" in via.node_ids and "utrera" not in via.node_ids
    assert "bobadilla" in via.node_ids and "el-chorro-caminito-del-rey" in via.node_ids
    assert CORDOBA not in via.node_ids
    assert (route.length_km, route.reverse_node_ids) == (295.7, [CORDOBA])
    assert route.line_ids == [LAV, LAV_MALAGA]
    # tres trechos: hasta Córdoba, de vuelta a la bifurcación y la línea de Málaga
    assert [(leg.line_id, leg.to_node_id) for leg in route.legs] == [
        (LAV, CORDOBA),
        (LAV, "bif-malaga"),
        (LAV_MALAGA, malaga),
    ]
    assert sum(leg.length_km for leg in route.legs) == pytest.approx(295.7, abs=0.11)
    # el tramo entre la bifurcación y Córdoba se recorre dos veces, y Córdoba cuenta una vez
    between = f"{LAV}:cordoba:bif-malaga"
    assert route.segment_ids.count(between) == 2 and route.via.count("Córdoba") == 1
    # en sentido contrario, lo mismo
    regreso, hasta_400, back, ambos, vuelta_mixta = find_routes(graph, malaga, sevilla)
    assert hasta_400.segment_ids == desde_400.segment_ids[::-1]
    assert ambos.segment_ids == dos_cambios.segment_ids[::-1]
    assert vuelta_mixta.segment_ids == mixto.segment_ids[::-1]
    assert vuelta_mixta.reverse_node_ids == [CORDOBA]
    assert regreso.segment_ids == via.segment_ids[::-1]
    assert regreso.reverse_node_ids == []
    assert (back.length_km, back.reverse_node_ids) == (295.7, [CORDOBA])
    assert back.segment_ids == route.segment_ids[::-1]
    # Al cerrar la entrada a Córdoba se conserva el recorrido de vía ibérica.
    closed = find_routes(graph, sevilla, malaga, Scenario(closures=[between]))
    assert closed == [via]
    assert shortest_route(graph, sevilla, malaga) == via
    # Si se cierra el desfiladero de los Gaitanes, queda la alta velocidad.
    corte = Scenario(closures=[via.segment_ids[-5]])
    assert find_routes(graph, sevilla, malaga, corte) == [desde_400, route]
    assert shortest_route(graph, sevilla, malaga, corte) == desde_400


def test_el_cambiador_comunica_los_dos_anchos_de_delicias(graph: Graph) -> None:
    portillo = "zaragoza-portillo"
    aguja = "aguja-cim-zaragoza"
    enlace = "enlace-cambiador-zaragoza"
    bif = "bif-cambiador-zaragoza"
    cambiador = "cambiador-zaragoza-delicias"
    # La estación no cierra un triángulo entre las dos agujas. El acceso
    # de Moncasi obliga a invertir la marcha en la vía de ancho estándar.
    for camino, vuelta in (
        (["utebo", aguja, ZARAGOZA, portillo], False),
        (["utebo", aguja, cambiador, bif, ZARAGOZA, "bif-huesca"], False),
        (["utebo", aguja, cambiador, bif, ZARAGOZA, bif, "bif-moncasi"], True),
    ):
        for sentido in (camino, camino[::-1]):
            route = shortest_route(graph, sentido[0], sentido[-1])
            assert route and route.node_ids == sentido
            assert route.reverse_node_ids == ([ZARAGOZA] if vuelta else [])
            assert any(k.startswith(enlace + ":") for k in route.segment_ids) == (
                cambiador in sentido
            )
    # No se vuelve por Utebo para saltar a otra vía en Delicias.
    for a, b in [(MADRID, BARCELONA), (BARCELONA, MADRID)]:
        assert all("utebo" not in r.reverse_node_ids for r in find_routes(graph, a, b))
    for first in ("bif-moncasi", "bif-huesca"):
        for origen, destino in [(first, portillo), (portillo, first)]:
            route = shortest_route(graph, origen, destino)
            assert route and route.node_ids != [origen, ZARAGOZA, destino]
            assert [bif, ZARAGOZA, portillo] not in [
                route.node_ids[i : i + 3] for i in range(len(route.node_ids))
            ]
    for origen, destino in [(ZARAGOZA, "reus"), ("reus", ZARAGOZA)]:
        route = shortest_route(graph, origen, destino)
        assert route and len(route.segment_ids) == 26
        assert route.length_km == 237.8
        assert {"zaragoza-portillo", "caspe", "mora-la-nova"} <= set(route.node_ids)


def test_no_route_turns_where_the_tracks_do_not_let_it(graph: Graph) -> None:
    """Entre nudos y cabeceras principales de la misma red siempre hay un recorrido y
    ningún recorrido encadena, en un nodo que no es estación, dos tramos que salen de él por el
    mismo lado: o salen por lados opuestos, o es el mismo tramo y el nodo es la estación en la
    que se invierte la marcha."""
    cities = sorted(
        node_id
        for node_id, node in graph.nodes.items()
        if node.kind == "estacion"
        and node.rank == "principal"
        # los nudos, donde se juntan dos líneas, y las cabeceras, donde acaba una
        and (
            len({e.line_id for e in graph.edges_at(node_id)}) > 1
            or len(graph.edges_at(node_id)) == 1
        )
    )
    assert len(cities) > 40
    # En Ferrol, Oviedo y Santander se puede empezar o acabar en cualquiera de los dos
    # anchos, pero los trenes no pasan de una red a otra en estas estaciones.
    metrica = {
        "ribadeo",
        "pravia",
        "trubia",
        "aranguren",
        "bilbao-la-concordia",
        "la-asuncion-universidad",
    }
    # La E1 pertenece a otra red, sin enlace con la vía métrica de Adif en Bilbao.
    euskotren = {"bilbao-matiko", "pasaia-euskotren"}
    assert euskotren <= set(cities)
    ambas = {"ferrol", "oviedo", "santander"}
    assert metrica | ambas | {"a-coruna", "leon"} <= set(cities)
    reversing = 0
    for i, start in enumerate(cities):
        for end in cities[i + 1 :]:
            route = shortest_route(graph, start, end)
            extremos = {start, end}
            if extremos & euskotren and extremos - euskotren:
                assert route is None, (start, end)
                assert shortest_route(graph, end, start) is None, (end, start)
                continue
            if extremos & metrica and extremos - metrica - ambas:
                assert route is None, (start, end)
                assert shortest_route(graph, end, start) is None, (end, start)
                continue
            assert route is not None, (start, end)
            reversing += bool(route.reverse_node_ids)
            for node_id, before, after in _turns_made(graph, route):
                assert before != after, (start, end, node_id)
                sides = graph.turns[node_id]
                assert sides[before] != sides[after], (start, end, node_id)
            for node_id in route.reverse_node_ids:
                assert graph.nodes[node_id].kind == "estacion"
    assert reversing > 0
    # y lo mismo los que enseña el comparador, en unas cuantas parejas que cruzan Madrid
    for start, end in (
        (MADRID, "bilbao-abando"),
        ("barcelona-sants", "valladolid-campo-grande"),
        ("sevilla-santa-justa", "malaga-maria-zambrano"),
        ("merida", "sevilla-santa-justa"),
    ):
        found = find_routes(graph, start, end)
        assert found
        for route in found:
            for node_id, before, after in _turns_made(graph, route):
                assert graph.turns[node_id][before] != graph.turns[node_id][after]


def _ends(graph: Graph, segment_id: str) -> tuple[str, str]:
    edge = graph.edge(segment_id)
    assert edge is not None
    return edge.a, edge.b


def test_time_is_length_over_typical_speed(graph: Graph, network: Red) -> None:
    (route,) = find_routes(graph, MANZANARES, CIUDAD_REAL, max_changes=0)
    segments = [s for s in network.segments if s.line_id == MZCR]
    assert all(s.typical_speed_kmh == 140 for s in segments)
    minutes = sum(s.length_km / 140 * 60 for s in segments)
    assert route.time_min == round(minutes) == 28
    assert route.legs[0].time_min == route.time_min


def test_scenario_round_trips_through_json_and_the_short_code() -> None:
    scenario = Scenario(
        closures=[URDA_CIUDAD_REAL],
        links=[
            SketchLink(
                from_node_id="mora", to_node_id="alcazar-de-san-juan", length_km=62.5, speed_kmh=200
            )
        ],
        speeds=[SpeedChange(segment_id=f"{MZCR}:almagro:ciudad-real", speed_kmh=160)],
    )
    code = scenario.to_code()
    assert code == (
        "c~lav-madrid-sevilla:urda:ciudad-real;e~mora~alcazar-de-san-juan~62.5~200"
        ";v~manzanares-ciudad-real:almagro:ciudad-real~160"
    )
    assert Scenario.from_code(code) == scenario
    assert Scenario.model_validate_json(scenario.model_dump_json()) == scenario
    assert Scenario.from_code("").is_empty and Scenario().to_code() == ""


@pytest.mark.parametrize("code", ["x~algo", "c~", "c~Tramo Raro", "e~a~b~0~100", "v~a:b:c~rápido"])
def test_unreadable_scenarios_are_rejected(code: str) -> None:
    with pytest.raises(ScenarioError):
        Scenario.from_code(code)


def test_scenario_that_does_not_fit_the_network_is_rejected(graph: Graph) -> None:
    with pytest.raises(ScenarioError, match="tramo"):
        graph.apply(Scenario(closures=["no-existe:a:b"]))
    with pytest.raises(ScenarioError, match="nodo"):
        graph.apply(Scenario.from_code("e~madrid-puerta-de-atocha~atlantida~10~100"))
    with pytest.raises(ScenarioError, match="nodo"):
        find_routes(graph, MADRID, "atlantida")


def test_closing_a_segment_removes_the_routes_that_use_it(graph: Graph) -> None:
    routes = find_routes(
        graph, MADRID, CIUDAD_REAL, Scenario(closures=[URDA_CIUDAD_REAL]), **ONE_CHANGE
    )
    assert [r.line_ids for r in routes] == [[CONV, MZCR]]
    assert all(URDA_CIUDAD_REAL not in r.segment_ids for r in routes)
    # el grafo original no cambia
    original = find_routes(graph, MADRID, CIUDAD_REAL, **ONE_CHANGE)
    assert [r.line_ids for r in original] == [[LAV], [CONV, MZCR]]
    assert URDA_CIUDAD_REAL in original[0].segment_ids


def test_changing_a_speed_changes_the_time_and_not_the_length(graph: Graph) -> None:
    (base,) = find_routes(graph, MANZANARES, CIUDAD_REAL, max_changes=0)
    faster = Scenario(speeds=[SpeedChange(segment_id=s, speed_kmh=280) for s in base.segment_ids])
    (changed,) = find_routes(graph, MANZANARES, CIUDAD_REAL, faster, max_changes=0)
    assert changed.length_km == base.length_km
    assert changed.time_min == 14 and base.time_min == 28


def test_a_sketched_link_opens_a_new_route(graph: Graph) -> None:
    """Un enlace esbozado entre Alcázar de San Juan y Ciudad Real, de 110 km a 200 km/h."""
    link = SketchLink(
        from_node_id="alcazar-de-san-juan", to_node_id=CIUDAD_REAL, length_km=110, speed_kmh=200
    )
    routes = find_routes(graph, MADRID, CIUDAD_REAL, Scenario(links=[link]), **ONE_CHANGE)
    sketched = next(r for r in routes if link.id in r.segment_ids)
    assert [leg.line_id for leg in sketched.legs] == [CONV, None]
    assert sketched.legs[1].line_name == "Enlace esbozado"
    assert (sketched.legs[1].length_km, sketched.legs[1].time_min) == (110, 33)
    assert sketched.length_km == round(graph.line_km[CONV]["alcazar-de-san-juan"] + 110, 1)
    assert sketched.line_ids == [CONV]
    assert len(routes) == 3
    assert all(CORDOBA not in r.node_ids for r in routes)


def test_los_cierres_entre_dos_empalmes_comparten_busqueda_pero_no_respuesta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from oniel.routing import graph as routing

    lines = {"principal": "abcde", "uno": "axd", "dos": "dye"}
    network = Graph(
        {n: GraphNode(n, n, "estacion", "principal") for n in "abcdexy"},
        tuple(
            Edge(a + b, line, a, b, 10, 60, 1)
            for line, nodes in lines.items()
            for a, b in zip(nodes[:-1], nodes[1:], strict=True)
        ),
        {line: line for line in lines},
        {line: {n: i * 10.0 for i, n in enumerate(nodes)} for line, nodes in lines.items()},
    )
    starts: list[str] = []
    original = routing._walk

    def track(graph: Graph, start: str, *args: Any) -> Any:
        starts.append(start)
        return original(graph, start, *args)

    monkeypatch.setattr(routing, "_walk", track)
    scenario = Scenario()
    result = closure_detours(network, "ab", scenario)
    (detour,) = result.detours
    assert detour.route.segment_ids == ["ax", "xd"]
    detour.route.segment_ids.clear()
    result.detours.clear()
    for cut in ("bc", "cd", "ab"):
        (other,) = closure_detours(network, cut, scenario, max_ratio=None).detours
        assert other.route.segment_ids == ["ax", "xd"]
    assert starts == ["a"]

    # El escenario puede variar en el mismo objeto y sin cambiar los empalmes.
    scenario.speeds.append(SpeedChange(segment_id="ax", speed_kmh=120))
    (faster,) = closure_detours(network, "bc", scenario).detours
    assert faster.route.time_min == 15
    assert starts == ["a", "a"]
    scenario.closures.append("xd")
    assert closure_detours(network, "bc", scenario).detours == []
    (following,) = closure_detours(network, "de").detours
    assert following.route.segment_ids == ["dy", "ye"]
    assert (following.route.from_node_id, following.route.to_node_id) == ("d", "e")


def _sin_san_jeronimo(detours: list[Detour]) -> tuple[list[Detour], list[float]]:
    """Los rodeos que no usan el ramal de San Jerónimo y la longitud de los que sí."""
    por_el_ramal = [d for d in detours if SAN_JERONIMO in d.route.segment_ids]
    return [d for d in detours if d not in por_el_ramal], [d.route.length_km for d in por_el_ramal]


def test_detours_of_a_closure_between_madrid_and_ciudad_real(graph: Graph) -> None:
    """Cierre de Urda – Ciudad Real: el rodeo por Manzanares (dos líneas) y la convencional entera."""
    found = closure_detours(graph, URDA_CIUDAD_REAL)
    resto, por_el_ramal = _sin_san_jeronimo(found.detours)
    short, long, por_rosales, por_plasencia, montijo, directa, monfrague, las_tres = resto
    # Tras invertir en Huelva también se puede volver a la 010 sin entrar en Sevilla.
    assert por_el_ramal == [761.5, 762.2, 811.6]
    assert found.omitted == 283732
    assert (montijo.route.length_km, las_tres.route.length_km) == (688.3, 817.0)
    assert montijo.route.reverse_node_ids == ["plasencia", "montijo"]
    assert las_tres.route.reverse_node_ids == ["plasencia", "montijo", "huelva"]
    for via, length in ((por_rosales, 638.1), (por_plasencia, 638.8)):
        assert (via.route.length_km, via.closed_line_length_km) == (length, 470.4)
        assert via.route.line_ids[-3:] == [
            "merida-zafra-los-rosales",
            "cordoba-sevilla-convencional",
            "sevilla-huelva",
        ]
        assert "los-rosales" in via.route.node_ids and "huelva" not in via.route.node_ids
    for via, length in ((directa, 766.9), (monfrague, 767.6)):
        assert via.route.to_node_id == "sevilla-santa-justa"
        assert (via.route.length_km, via.closed_line_length_km) == (length, 470.4)
        assert via.route.line_ids[-3:] == [
            "merida-zafra-los-rosales",
            "zafra-huelva",
            "sevilla-huelva",
        ]
        assert "huelva" in via.route.reverse_node_ids
    assert short.route.line_ids == [CONV, MZCR]
    assert (short.route.from_node_id, short.route.to_node_id) == (MADRID, CIUDAD_REAL)
    assert (short.route.length_km, short.closed_line_length_km) == (260.5, 170.9)
    assert long.route.line_ids == [CONV]
    assert (long.route.from_node_id, long.route.to_node_id) == (MADRID, CORDOBA)
    assert (long.route.length_km, long.closed_line_length_km) == (440.7, 343.7)
    # El Eje Atlántico, Lugo, el Sil, Haro, el Penedès, Reus, Monzón y Teruel añaden rodeos largos. Sin filtrar por proporción
    # se muestran los doce más cortos de todos los candidatos.
    ampliados = closure_detours(graph, URDA_CIUDAD_REAL, max_ratio=None)
    assert ampliados.omitted == 283731
    assert [d.route.length_km for d in ampliados.detours[-2:]] == [671.2, 671.6]
    acceso = "lav-plasencia-badajoz:bif-granja-las-encinas:bif-la-isla-026"
    sin_acceso = Scenario(closures=[acceso])
    todos = closure_detours(graph, URDA_CIUDAD_REAL, sin_acceso, max_ratio=None)
    assert ampliados.detours[:10] == todos.detours[:10]
    assert todos.omitted == 283707
    assert [d.route.length_km for d in todos.detours] == [
        260.5,
        440.7,
        530.1,
        530.8,
        638.1,
        638.4,
        638.8,
        639.2,
        655.2,
        655.5,
        698.3,
        710.3,
    ]
    # Sin la entrada por Los Rosales quedan los caminos por Huelva.
    por_huelva = Scenario(
        closures=["cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion"]
    )
    reducida = closure_detours(graph, URDA_CIUDAD_REAL, por_huelva)
    assert reducida.omitted == 283726
    assert _sin_san_jeronimo(reducida.detours)[0] == [short, long, directa, monfrague, las_tres]
    todos = closure_detours(graph, URDA_CIUDAD_REAL, por_huelva, max_ratio=None)
    assert todos.omitted == 283722
    assert [d.route.length_km for d in todos.detours[7:]] == [671.6, 672.3, 688.6, 698.3, 710.3]
    sin_ambos = Scenario(closures=[*por_huelva.closures, acceso])
    antes = closure_detours(graph, URDA_CIUDAD_REAL, sin_ambos)
    assert antes.omitted == 283710
    assert _sin_san_jeronimo(antes.detours)[0] == [short, long, directa, monfrague]
    todos = closure_detours(graph, URDA_CIUDAD_REAL, sin_ambos, max_ratio=None)
    assert todos.omitted == 283704
    assert [d.route.length_km for d in todos.detours] == [
        260.5,
        440.7,
        530.1,
        530.8,
        638.4,
        639.2,
        655.5,
        698.3,
        710.3,
        710.9,
        761.5,
        762.2,
    ]
    # Al interrumpir los accesos a Extremadura por el sur y por Puertollano se recupera la lista de la red anterior.
    sin_sierra = Scenario(
        closures=[
            "ciudad-real-puertollano-merida:puertollano:acceso-refineria-puertollano",
            "zafra-huelva:bif-zafra:fregenal-de-la-sierra",
            "cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion",
            "cordoba-sevilla-convencional:lora-del-rio:rosales-400",
        ]
    )
    originales = closure_detours(graph, URDA_CIUDAD_REAL, sin_sierra)
    assert originales.detours == [short, long] and originales.omitted == 283705
    previos = closure_detours(graph, URDA_CIUDAD_REAL, sin_sierra, max_ratio=None)
    assert previos.omitted == 283695
    everything = previos.detours
    assert [d.route.length_km for d in everything] == [
        260.5,
        440.7,
        530.1,
        530.8,
        698.3,
        710.3,
        710.9,
        818.9,
        819.5,
        968.0,
        968.6,
        999.1,
    ]
    assert [i for i, d in enumerate(everything) if "pb-illora" in d.route.node_ids] == [4, 9, 10]
    assert (
        LAV_ALICANTE in everything[2].route.line_ids
        and LAV_ALICANTE in everything[9].route.line_ids
    )
    assert [
        i
        for i, d in enumerate(everything)
        if "enlace-blancales-yeles:bif-blancales:bif-yeles" in d.route.segment_ids
    ] == [3, 6, 8, 10]
    by_granada = everything[4]
    assert by_granada.route.line_ids == BY_GRANADA
    assert (by_granada.route.from_node_id, by_granada.route.to_node_id) == (MADRID, "bif-malaga")
    assert (by_granada.route.length_km, by_granada.closed_line_length_km) == (698.3, 358.2)


def test_detours_leave_the_closed_line_and_only_come_back_past_the_closure(graph: Graph) -> None:
    for edge in graph.edges:
        assert edge.line_id is not None
        km = graph.line_km[edge.line_id]
        lo, hi = sorted((km[edge.a], km[edge.b]))
        found = closure_detours(graph, edge.id)
        everything = closure_detours(graph, edge.id, max_ratio=None)
        # lo que se omite son los más largos de los que existen, y el más corto no se omite nunca;
        # sin descartar ninguno, la lista se corta igualmente en MAX_ROUTES (desde que la línea de
        # la costa de Tarragona cierra otro anillo, en la alta velocidad de Barcelona hay 16)
        total = len(found.detours) + found.omitted
        assert total == len(everything.detours) + everything.omitted
        assert everything.omitted == max(0, total - MAX_ROUTES)
        assert found.detours[:1] == everything.detours[:1]
        assert all(
            d in everything.detours
            or (everything.omitted and d.route.length_km >= everything.detours[-1].route.length_km)
            for d in found.detours
        )
        for detour in everything.detours:
            route = detour.route
            assert edge.line_id not in route.line_ids
            assert km[route.from_node_id] <= lo and km[route.to_node_id] >= hi
            assert not set(route.node_ids[1:-1]) & set(km)
            assert detour.closed_line_length_km == pytest.approx(
                km[route.to_node_id] - km[route.from_node_id], abs=0.0501
            )


def test_el_rodeo_hacia_sevilla_invierte_en_huelva_y_el_de_malaga_va_por_granada(
    graph: Graph,
) -> None:
    """La vía de Los Rosales evita la inversión en la terminal de Huelva."""
    sur = closure_detours(graph, f"{LAV}:bif-malaga:majarabique")
    assert (len(sur.detours), sur.omitted) == (11, 20)
    assert [d.route.length_km for d in sur.detours] == [
        129.3,
        478.3,
        638.1,
        638.8,
        688.3,
        761.5,
        762.2,
        766.9,
        767.6,
        811.6,
        817.0,
    ]
    assert "lora-del-rio" in sur.detours[0].route.node_ids
    por_merida = sur.detours[1].route
    assert (por_merida.from_node_id, por_merida.to_node_id) == (
        "puertollano",
        "sevilla-santa-justa",
    )
    assert "cabeza-del-buey" in por_merida.node_ids and "huelva" not in por_merida.node_ids
    for desvio in sur.detours[5:]:
        ruta = desvio.route
        lineas = ["merida-zafra-los-rosales", "zafra-huelva", "sevilla-huelva"]
        if SAN_JERONIMO in ruta.segment_ids:
            lineas.append("enlace-cambiador-majarabique")
        assert ruta.line_ids[-len(lineas) :] == lineas
        i = ruta.node_ids.index("huelva")
        assert list(ruta.node_ids[i - 1 : i + 2]) == ["aguja-huelva", "huelva", "aguja-huelva"]
    # Se mantiene la prueba del destino sin otro camino en una línea de fondo de saco.
    final = closure_detours(
        graph, "caceres-valencia-de-alcantara:san-vicente-de-alcantara:valencia-de-alcantara"
    )
    assert (final.detours, final.omitted) == ([], 0)
    opciones = closure_detours(graph, f"{LAV}:cordoba:bif-malaga", max_ratio=None)
    por_lora, por_puertollano, first, *_ = opciones.detours
    assert por_puertollano.route == por_merida
    assert por_lora.route.length_km == 129.3
    assert por_lora.route.line_ids == ["cordoba-sevilla-convencional", "sevilla-huelva"]
    assert first.route.line_ids == BY_GRANADA
    assert (first.route.from_node_id, first.route.to_node_id) == (CORDOBA, "bif-malaga")
    assert (first.route.length_km, first.closed_line_length_km) == (511.7, 14.4)


def test_closure_between_almagro_and_ciudad_real_cannot_change_gauge_in_madrid(
    graph: Graph,
) -> None:
    found = closure_detours(graph, f"{MZCR}:almagro:ciudad-real")
    # Córdoba y Atocha tienen grupos de vías independientes. No se puede
    # continuar a Ciudad Real cambiando de ancho en cualquiera de los dos andenes.
    by_cuenca, via_granada, by_pio, *resto = found.detours
    assert [r.route.length_km for r in found.detours] == [
        602.9,
        689.5,
        764.6,
        841.8,
        873.9,
        874.6,
        891.5,
        924.1,
        1020.2,
        1133.7,
        1134.4,
    ]
    assert all(r.closed_line_length_km == 64.4 for r in found.detours)
    assert "granada" in via_granada.route.node_ids
    assert "cabeza-del-buey" in resto[1].route.node_ids
    assert "los-rosales" in resto[3].route.node_ids
    assert (
        by_cuenca.route.length_km == 602.9 and "cuenca-fernando-zobel" in by_cuenca.route.node_ids
    )
    assert by_pio.route.length_km == 764.6 and "madrid-principe-pio" in by_pio.route.node_ids
    assert by_pio.route.reverse_node_ids == [MADRID, "campillo"]
    assert found.omitted == 13804346
    todos = closure_detours(graph, f"{MZCR}:almagro:ciudad-real", max_ratio=None)
    assert todos.omitted == 13804345
    assert [d.route.length_km for d in todos.detours[-3:]] == [907.0, 907.7, 924.1]
    assert all("montijo" in d.route.reverse_node_ids for d in todos.detours[-3:])
    cerrado = Scenario(closures=["lav-plasencia-badajoz:bif-granja-las-encinas:bif-la-isla-026"])
    previos = closure_detours(graph, f"{MZCR}:almagro:ciudad-real", cerrado, max_ratio=None)
    assert previos.detours[:9] == todos.detours[:9]
    todos = previos
    assert (
        todos.detours[10].route.segment_ids.count(
            "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal"
        )
        == 2
    )
    assert [r.route.length_km for r in todos.detours] == [
        602.9,
        689.5,
        764.6,
        841.8,
        873.9,
        874.6,
        891.0,
        891.5,
        891.7,
        1020.2,
        1112.0,
        1133.7,
    ]
    assert "huelva" in todos.detours[9].route.reverse_node_ids
    assert "cabeza-del-buey" in todos.detours[9].route.node_ids
    sin_sierra = Scenario(
        closures=[
            "ciudad-real-puertollano-merida:puertollano:acceso-refineria-puertollano",
            "zafra-huelva:bif-zafra:fregenal-de-la-sierra",
            "cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion",
            "cordoba-sevilla-convencional:lora-del-rio:rosales-400",
        ]
    )
    anteriores = closure_detours(graph, f"{MZCR}:almagro:ciudad-real", sin_sierra)
    assert anteriores.omitted == 111593 and anteriores.detours == found.detours[:4]
    sin_limite = closure_detours(graph, f"{MZCR}:almagro:ciudad-real", sin_sierra, max_ratio=None)
    assert sin_limite.omitted == 111585
    everything = sin_limite.detours
    assert todos.detours[:4] == everything[:4]
    assert todos.detours[8] == everything[4]
    assert todos.detours[10] == everything[5]
    assert todos.detours[11].route.length_km == 1133.7
    assert (
        everything[5].route.segment_ids.count(
            "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal"
        )
        == 2
    )
    assert [d.route.length_km for d in everything] == [
        602.9,
        689.5,
        764.6,
        841.8,
        891.7,
        1112.0,
        1204.7,
        1206.8,
        1224.9,
        1227.0,
        1265.9,
        1310.6,
    ]
    assert "Granada" in everything[1].route.via and everything[1].route.length_km == 689.5
    link = "enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes"
    assert [i for i, d in enumerate(everything) if link in d.route.segment_ids] == [6, 7, 11]
    assert [i for i, d in enumerate(everything) if "teruel" in d.route.node_ids] == [6, 7, 8, 9]
    assert [i for i, d in enumerate(everything) if "hellin" in d.route.node_ids] == [5, 10]
    assert all("cambiador-plasencia-de-jalon" in everything[i].route.node_ids for i in [7, 9])
    assert all(
        MADRID not in d.route.node_ids or MADRID in d.route.reverse_node_ids for d in everything
    )


def test_other_closures_of_the_scenario_also_cut_the_detours(graph: Graph) -> None:
    scenario = Scenario(closures=[f"{MZCR}:daimiel:almagro"])
    found = closure_detours(graph, URDA_CIUDAD_REAL, scenario)
    resto, por_el_ramal = _sin_san_jeronimo(found.detours)
    conventional, por_rosales, via_plasencia, cabeza, montijo, directa, monfrague, las_tres = resto
    assert por_el_ramal == [761.5, 762.2, 811.6]
    assert [d.route.length_km for d in (montijo, las_tres)] == [688.3, 817.0]
    assert cabeza.route.length_km == 655.5 and "cabeza-del-buey" in cabeza.route.node_ids
    assert [d.route.length_km for d in (por_rosales, via_plasencia)] == [638.1, 638.8]
    assert conventional.route.line_ids == [CONV]
    assert [d.route.length_km for d in (directa, monfrague)] == [766.9, 767.6]
    # la vuelta por Granada, las dos que salen de Torrejón de Velasco por Cuenca y Albacete y
    # las cuatro que dan la vuelta por Barcelona y la costa, por Camp de Tarragona o por Tarragona
    assert found.omitted == 189163


def test_alternatives_of_a_closure_keep_the_single_line_wording(graph: Graph) -> None:
    """La alternativa de una sola línea se describe como antes de pasar por el grafo."""
    listed, omitted = alternatives(graph, f"{LAV}:villanueva-de-cordoba:adamuz")
    (
        two_lines,
        one_line,
        por_merida,
        por_huelva,
        por_rosales,
        via_plasencia,
        montijo,
        directa,
        monfrague,
    ) = [a for a in listed if SAN_JERONIMO not in a.segment_ids]
    assert [a.length_km for a in listed if SAN_JERONIMO in a.segment_ids] == [601.6, 761.5, 762.2]
    assert montijo.length_km == 688.3
    assert [v.length_km for v in (por_merida, por_huelva)] == [478.3, 607.0]
    assert all(
        x.from_node_id == "puertollano" and x.to_node_id == "sevilla-santa-justa"
        for x in (por_merida, por_huelva)
    )
    assert [d.length_km for d in (por_rosales, via_plasencia)] == [638.1, 638.8]
    assert [d.length_km for d in (directa, monfrague)] == [766.9, 767.6]
    # no se listan las dos vueltas por Granada hasta la bifurcación de Málaga ni las dos que
    # salen de Torrejón de Velasco por Cuenca y Albacete, ni las dos que dan la vuelta por
    # Barcelona y la costa, por Camp de Tarragona o por Tarragona
    assert omitted == 189158
    assert (one_line.line_id, one_line.line_ids) == (CONV, [CONV])
    assert (one_line.from_node_id, one_line.to_node_id) == (MADRID, CORDOBA)
    assert (one_line.length_km, one_line.closed_line_length_km) == (440.7, 343.7)
    assert one_line.single_track_km == 194.1
    assert one_line.note == (
        "Recorrido alternativo cargado en Oniel entre Madrid-Puerta de Atocha y Córdoba: 441 km"
        " por la línea convencional Madrid – Alcázar de San Juan – Córdoba frente a 344 km por la"
        " línea cerrada. Incluye 194 km de vía única. Oniel no reasigna los trenes afectados a"
        " esta alternativa; solo señala que existe."
    )
    assert (two_lines.from_node_id, two_lines.to_node_id) == (CIUDAD_REAL, CORDOBA)
    assert two_lines.line_ids == [MZCR, CONV] and two_lines.line_id == MZCR
    assert (
        "309 km por la línea convencional Manzanares – Ciudad Real hasta Manzanares y por la"
        " línea convencional Madrid – Alcázar de San Juan – Córdoba frente a 173 km"
    ) in two_lines.note


def test_a_route_that_strays_far_from_a_shorter_one_is_dropped(graph: Graph) -> None:
    """Sevilla – Manzanares descarta el rodeo desde Córdoba que pasa por Granada.

    Ya no se puede volver por los andenes de otro ancho en Atocha.
    """
    sevilla = "sevilla-santa-justa"
    rutas = find_routes(graph, sevilla, MANZANARES)
    assert [r.length_km for r in rutas] == [373.8, 582.1, 710.8]
    unfiltered = find_routes(graph, sevilla, MANZANARES, max_ratio=None)
    assert [r.length_km for r in unfiltered][:6] == [373.8, 582.1, 643.3, 643.3, 701.3, 710.8]
    assert "cambiador-majarabique" in unfiltered[2].node_ids
    assert "cambiador-majarabique" not in unfiltered[3].node_ids
    assert "granada" in unfiltered[3].node_ids
    assert unfiltered[3].reverse_node_ids == [CORDOBA]
    assert "granada" in unfiltered[2].node_ids
    assert unfiltered[2].reverse_node_ids == [CORDOBA]
    assert all(r.length_km not in (363.9, 371.2, 666.4) for r in unfiltered)
    assert unfiltered[6].reverse_node_ids == [MADRID] and "zafra" in unfiltered[6].node_ids
    assert "lora-del-rio" in rutas[0].node_ids and "cordoba" in rutas[0].node_ids
    assert "cabeza-del-buey" in rutas[1].node_ids
    assert rutas[2].reverse_node_ids == ["huelva"]
    assert [r.length_km for r in find_routes(graph, MADRID, CORDOBA)] == [343.7, 440.7]


def test_a_bypass_counts_as_part_of_its_line(graph: Graph) -> None:
    """De Madrid a Barcelona hay cuatro caminos, según se entre o no en Zaragoza-Delicias y en
    Lleida-Pirineus (620,1 km, 622,0 km, 625,0 km y 627,0 km). Son el mismo recorrido: queda el
    más corto, por los dos baipases, y es de una sola línea."""
    assert graph.bypass_of == {"baipas-zaragoza": BCN, "baipas-lleida": BCN}
    criteria: list[tuple[int | None, float | None]] = [
        (DEFAULT_MAX_CHANGES, DEFAULT_MAX_RATIO),
        (None, None),
        (0, DEFAULT_MAX_RATIO),  # ni un cambio de línea: pasar a un baipás no lo es
    ]
    for max_changes, max_ratio in criteria:
        # el primero; desde que está la línea de València a Camp de Tarragona hay además otros
        # recorridos de Madrid a Barcelona por València y la costa: por Cuenca (755,1 km) y por
        # Alcázar de San Juan y Albacete (864,8 km). Desde que está la de Tarragona a Barcelona,
        # cada uno puede acabar por ella en vez de por la alta velocidad (734,9 y 844,6 km), y hay
        # uno que deja la alta velocidad en Camp de Tarragona y sigue por La Feredat, Tarragona y
        # la costa (632,0 km)
        route, *others = find_routes(
            graph, MADRID, BARCELONA, max_changes=max_changes, max_ratio=max_ratio
        )
        assert all(len(r.line_ids) > 1 for r in others)
        assert (route.length_km, route.time_min, route.line_ids) == (620.1, 125, [BCN])
        (leg,) = route.legs
        assert (leg.line_id, leg.length_km, leg.time_min) == (BCN, 620.1, 125)
        assert AROUND_ZARAGOZA in route.segment_ids and AROUND_LLEIDA in route.segment_ids
        assert not any(
            "zaragoza-delicias" in s or "lleida-pirineus" in s for s in route.segment_ids
        )
        assert route.via == ["Guadalajara-Yebes", "Calatayud", "Camp de Tarragona"]
    cambio = (
        "enlace-cambiador-plasencia-de-jalon:cambiador-plasencia-de-jalon:aguja-plasencia-de-jalon"
    )
    actuales = find_routes(graph, MADRID, BARCELONA)
    assert [r.length_km for r in actuales] == [
        620.1,
        627.2,
        648.4,
        648.6,
        655.7,
        660.8,
        661.5,
        662.9,
        663.7,
        663.8,
        665.0,
        670.9,
    ]
    assert "cambiador-zaragoza-delicias" in actuales[1].node_ids
    assert "caspe" in actuales[2].node_ids
    assert all(cambio in actuales[i].segment_ids for i in (1, 2))
    # Sin el enlace se conservan los doce caminos por la LAV, el Henares y la costa.
    routes = find_routes(graph, MADRID, BARCELONA, Scenario(closures=[cambio]))
    assert [r.length_km for r in routes] == [
        620.1,
        648.6,
        660.8,
        661.5,
        663.8,
        681.0,
        682.0,
        682.8,
        689.3,
        690.0,
        696.2,
        696.5,
    ]
    there, by_tarragona, by_jalon, sol_jalon, inland, valls, by_caspe, sol_caspe = routes[:8]
    for sol, recoletos, km in [(sol_jalon, by_jalon, 661.5), (sol_caspe, by_caspe, 682.8)]:
        assert sol.length_km == km
        assert sol.line_ids == ["enlace-tunel-sol", *recoletos.line_ids[1:]]
        assert sol.segment_ids[2:] == recoletos.segment_ids[3:]
    assert by_jalon.length_km == 660.8
    assert by_jalon.line_ids == [
        "enlace-atocha-chamartin",
        "madrid-guadalajara",
        "guadalajara-casetas",
        "zaragoza-castejon-logrono",
        BCN,
    ]
    assert "cambiador-zaragoza-delicias" in by_jalon.node_ids
    assert by_caspe.length_km == 682.0 and "caspe" in by_caspe.node_ids
    assert not by_caspe.reverse_node_ids
    # Sin el enlace y sin el corredor del Henares entran las variantes de València y Almansa.
    sin_jalon = find_routes(
        graph,
        MADRID,
        BARCELONA,
        Scenario(closures=["madrid-guadalajara:hortaleza:odonnell", cambio]),
    )
    by_valencia, by_almansa = sin_jalon[7], sin_jalon[10]
    assert valls.length_km == 681.0
    assert valls.reverse_node_ids == ["cambrils", "vila-seca"]
    assert "reus" in valls.node_ids and "valls" in valls.node_ids
    assert inland.line_ids == [BCN, MED, COSTA, "sant-vicenc-vilafranca"]
    assert inland.length_km == 663.8 and "martorell-central" in inland.node_ids
    assert by_almansa.length_km == 829.9 and "almansa" in by_almansa.node_ids
    back, *_ = find_routes(graph, BARCELONA, MADRID)
    # por la costa de Tarragona: de Camp de Tarragona se baja por la línea de València hasta
    # Cambrils, se invierte la marcha y se sube a Tarragona, porque en la bifurcación de La
    # Feredat las dos líneas salen hacia el mismo lado (648,6 km; sin la regla de giro, 632,0)
    assert by_tarragona.length_km == 648.6 and by_tarragona.line_ids == [BCN, MED, COSTA]
    assert by_tarragona.reverse_node_ids == ["cambrils"]
    # los que iban por Alcázar y Albacete a València (844,6 y 864,8 km) ya no salen: giraban en
    # la bifurcación de Albacete
    assert by_valencia.length_km == 755.1 and "València-Joaquín Sorolla" in by_valencia.via
    assert (back.length_km, back.segment_ids) == (620.1, there.segment_ids[::-1])
    # con el baipás de Zaragoza cerrado el recorrido entra en la estación, 5,0 km más; con un
    # tramo de la estación cerrado, sigue por el baipás
    through, *_ = find_routes(graph, MADRID, BARCELONA, Scenario(closures=[AROUND_ZARAGOZA]))
    assert (through.length_km, through.line_ids) == (625.1, [BCN])
    assert "Zaragoza-Delicias" in through.via and AROUND_LLEIDA in through.segment_ids
    closed = Scenario(closures=[f"{BCN}:zaragoza-delicias:bif-huesca"])
    # El itinerario por Reus y Valls aparece tanto hacia Vilanova como hacia el Penedès.
    assert [r.length_km for r in find_routes(graph, MADRID, BARCELONA, closed)] == [
        620.1,
        648.4,
        648.6,
        662.9,
        663.7,
        663.8,
        665.0,
        678.1,
        680.3,
        681.0,
        682.0,
        682.8,
    ]
    # Cerrar Sol deja sitio en la lista a los rodeos largos por el Jalón.
    por_recoletos = Scenario(closures=[*closed.closures, SOL])
    assert [r.length_km for r in find_routes(graph, MADRID, BARCELONA, por_recoletos)] == [
        620.1,
        648.4,
        648.6,
        662.9,
        663.7,
        663.8,
        665.0,
        678.1,
        680.3,
        681.0,
        682.0,
        690.2,
    ]
    corte = "madrid-guadalajara:hortaleza:odonnell"
    sin_henares = Scenario(closures=[*closed.closures, corte])
    assert [r.length_km for r in find_routes(graph, MADRID, BARCELONA, sin_henares)] == [
        620.1,
        648.4,
        648.6,
        662.9,
        663.7,
        663.8,
        665.0,
        678.1,
        680.3,
        681.0,
        690.2,
        692.6,
    ]
    both = Scenario(
        closures=[*closed.closures, "sant-vicenc-vilafranca:martorell-central:castellbisbal"]
    )
    assert [r.length_km for r in find_routes(graph, MADRID, BARCELONA, both)] == [
        620.1,
        648.4,
        648.6,
        662.9,
        665.0,
        681.0,
        682.0,
        682.8,
        690.2,
        692.6,
        696.5,
        697.2,
    ]
    sin_sol = Scenario(closures=[*both.closures, SOL])
    assert [r.length_km for r in find_routes(graph, MADRID, BARCELONA, sin_sol)] == [
        620.1,
        648.4,
        648.6,
        662.9,
        665.0,
        681.0,
        682.0,
        690.2,
        692.6,
        696.5,
        698.6,
        723.8,
    ]
    tres = Scenario(closures=[*both.closures, corte])
    assert [r.length_km for r in find_routes(graph, MADRID, BARCELONA, tres)] == [
        620.1,
        648.4,
        648.6,
        662.9,
        665.0,
        681.0,
        690.2,
        692.6,
        734.4,
        734.9,
        755.1,
        767.3,
    ]
    # a una estación que el baipás rodea se llega por su ramal, y desde ella se sigue por el otro
    to_zaragoza, desde_plasencia, dos_cambios, casetas, cambiador, casetas_sol, cambiador_sol = (
        find_routes(graph, MADRID, ZARAGOZA)
    )
    assert desde_plasencia.length_km == dos_cambios.length_km == 308.6
    assert all(cambio in r.segment_ids for r in (desde_plasencia, dos_cambios))
    assert "cambiador-zaragoza-delicias" in dos_cambios.node_ids
    assert "cambiador-zaragoza-delicias" not in desde_plasencia.node_ids
    assert casetas_sol.length_km == cambiador_sol.length_km == 342.9
    assert casetas_sol.line_ids == sol_jalon.line_ids[:-1]
    assert cambiador_sol.line_ids == sol_jalon.line_ids
    assert casetas.length_km == cambiador.length_km == 342.2
    assert casetas.line_ids == by_jalon.line_ids[:-1]
    assert cambiador.line_ids == by_jalon.line_ids
    assert "cambiador-zaragoza-delicias" in cambiador.node_ids
    assert "cambiador-zaragoza-delicias" not in casetas.node_ids
    assert (to_zaragoza.length_km, to_zaragoza.line_ids) == (306.5, [BCN])
    # (y desde que está la línea de la costa de Tarragona, por Camp de Tarragona y La Feredat)
    options = find_routes(graph, ZARAGOZA, BARCELONA)
    caspe = [r for r in options if "caspe" in r.node_ids]
    assert [r.length_km for r in caspe] == [339.8, 354.3, 355.1, 369.6, 381.6]
    assert all(
        r.node_ids[1:4] == ["zaragoza-portillo", "zaragoza-goya", "zaragoza-miraflores"]
        for r in caspe
    )
    assert caspe[0].line_ids == [
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "reus-bif-vila-seca",
        COSTA,
    ]
    por_monzon = [r for r in options if "monzon-rio-cinca" in r.node_ids]
    assert [r.length_km for r in por_monzon] == [356.4, 371.7, 384.0]
    assert all("lleida-pirineus" in r.node_ids and "tardienta" in r.node_ids for r in por_monzon)
    # Las doce primeras opciones incluyen ahora tres caminos por Monzón.
    # Se conserva la comprobación de la variante del Penedès al cerrar esa vía.
    sin_monzon = Scenario(closures=["miraflores-tardienta-lleida:sarinena:selgua"])
    anteriores = find_routes(graph, ZARAGOZA, BARCELONA, sin_monzon)
    onwards, by_coast, by_inland, reus, reus_inland = (
        r for r in anteriores if "caspe" not in r.node_ids
    )
    assert [r.segment_ids for r in options if r not in por_monzon] == [
        r.segment_ids for r in anteriores[:9]
    ]
    assert (reus.length_km, reus_inland.length_km) == (379.5, 394.7)
    assert reus.line_ids == valls.line_ids
    assert reus_inland.line_ids == [*reus.line_ids, "sant-vicenc-vilafranca"]
    assert by_inland.length_km == 362.3 and by_inland.line_ids == inland.line_ids
    assert by_inland.reverse_node_ids == ["cambrils"]
    assert onwards.length_km == 318.6 and AROUND_LLEIDA in onwards.segment_ids
    assert (by_coast.length_km, by_coast.line_ids) == (347.1, [BCN, MED, COSTA])
    assert by_coast.reverse_node_ids == ["cambrils"]
    assert to_zaragoza.length_km + onwards.length_km == pytest.approx(625.1)
    # un trecho que va entero por un baipás es del baipás
    (only,) = find_routes(graph, "bif-moncasi", "bif-canal-imperial")
    assert (only.length_km, only.line_ids, only.segment_ids) == (
        20.7,
        ["baipas-zaragoza"],
        [AROUND_ZARAGOZA],
    )


def test_a_closed_station_stretch_is_saved_by_its_bypass_and_the_other_way_round(
    graph: Graph,
) -> None:
    sin_sierra = Scenario(closures=["zafra-huelva:bif-zafra:fregenal-de-la-sierra"])
    for segment_id, omitted, anterior in (
        (f"{BCN}:bif-moncasi:bif-cambiador-zaragoza", 155689, 110113),
        (f"{BCN}:zaragoza-delicias:bif-huesca", 65320, 63376),
        (f"{BCN}:bif-huesca:bif-canal-imperial", 65320, 63376),
    ):
        found = closure_detours(graph, segment_id)
        # Por Extremadura y Huelva hay más rodeos, todos fuera de los visibles.
        sin_sur = closure_detours(graph, segment_id, sin_sierra)
        assert sin_sur.detours == found.detours and sin_sur.omitted == anterior
        # el baipás y, desde que la línea de València a Camp de Tarragona cierra un anillo, la
        # vuelta de Madrid a Camp de Tarragona por València, por Cuenca o por Albacete, y desde
        # que está la de Tarragona a Barcelona, la de Madrid a Barcelona-Sants por València y la
        # costa, por Cuenca o por Albacete. Entre los rodeos omitidos aparecen los del anillo de
        # Pamplona.
        # Desde Vallecas se llega a València sin entrar en Madrid por la 068 y Torrejón.
        detour, *otros = found.detours
        if segment_id.startswith(f"{BCN}:bif-moncasi:"):
            desde_plasencia, hasta_delicias, por_cambiador, por_casetas, *otros = otros
            assert [
                (d.route.from_node_id, d.route.to_node_id, d.route.length_km)
                for d in (desde_plasencia, hasta_delicias)
            ] == [
                ("bif-plasencia-de-jalon", "bif-cambiador-zaragoza", 34.5),
                ("bif-plasencia-de-jalon", ZARAGOZA, 35.9),
            ]
            for opcion in (desde_plasencia, hasta_delicias):
                assert opcion.route.line_ids == [
                    "enlace-cambiador-plasencia-de-jalon",
                    "guadalajara-casetas",
                    "zaragoza-castejon-logrono",
                ]
                assert {"cambiador-plasencia-de-jalon", "grisen", "casetas"} <= set(
                    opcion.route.node_ids
                )
            assert [
                (d.route.from_node_id, d.route.to_node_id, d.route.length_km)
                for d in (por_cambiador, por_casetas)
            ] == [
                ("calatayud", "bif-cambiador-zaragoza", 93.2),
                ("calatayud", ZARAGOZA, 94.6),
            ]
            for opcion in (por_cambiador, por_casetas):
                assert "casetas" in opcion.route.node_ids and "grisen" in opcion.route.node_ids
                assert opcion.route.line_ids == ["guadalajara-casetas", "zaragoza-castejon-logrono"]
            assert "cambiador-zaragoza-delicias" in por_cambiador.route.node_ids
            assert "cambiador-zaragoza-delicias" not in por_casetas.route.node_ids
            assert any("almansa" in d.route.node_ids for d in otros)
        else:
            # Al este de Delicias hay seis rodeos por el túnel convencional.
            # El más corto vuelve a la línea en Lleida. Los otros cinco pasan por Caspe.
            monzon, *otros = otros
            assert monzon.route.length_km == 192.2
            assert (monzon.route.from_node_id, monzon.route.to_node_id) == (
                ZARAGOZA,
                "lleida-pirineus",
            )
            assert (
                "tardienta" in monzon.route.node_ids and "monzon-rio-cinca" in monzon.route.node_ids
            )
            caspe, otros = otros[:5], otros[5:]
            assert [d.route.length_km for d in caspe] == [281.9, 339.8, 354.3, 355.1, 369.6]
            assert all(
                d.route.from_node_id == ZARAGOZA and "caspe" in d.route.node_ids for d in caspe
            )
            # Si se cierra también la 210 vuelve a entrar el rodeo por Almansa.
            escenario = Scenario(closures=["miraflores-caspe-reus:samper:escatron"])
            sin_caspe = closure_detours(graph, segment_id, escenario)
            assert any("almansa" in d.route.node_ids for d in sin_caspe.detours)
        perales, ring, perales_costa, by_coast, *_ = otros
        for d, km in [(perales, 647.4), (perales_costa, 726.9)]:
            assert d.route.from_node_id == "bif-vallecas-av"
            assert (
                d.route.segment_ids[0] == "enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes"
            )
            assert d.route.length_km == km
        assert found.omitted == omitted
        assert (by_coast.route.to_node_id, by_coast.route.length_km) == (BARCELONA, 734.9)
        assert (ring.route.from_node_id, ring.route.to_node_id) == (MADRID, "camp-de-tarragona")
        assert ring.route.length_km == 655.4
        assert (detour.route.length_km, detour.closed_line_length_km) == (20.7, 25.7)
        assert detour.route.line_ids == ["baipas-zaragoza"]
        assert [leg.line_name for leg in detour.route.legs] == ["Baipás de Zaragoza"]
    # el baipás cerrado se salva entrando en la estación
    (detour,) = closure_detours(graph, AROUND_LLEIDA).detours  # los del anillo se omiten
    assert (detour.route.length_km, detour.closed_line_length_km) == (16.3, 14.3)
    assert detour.route.line_ids == [BCN] and detour.route.via == ["Lleida-Pirineus"]
    # Las obras de la 200 se avisan al visitante. Si se cierra esa vía en
    # el supuesto, reaparecen los rodeos por Haro hasta el cambiador o Delicias.
    tramo = f"{BCN}:calatayud:bif-plasencia-de-jalon"
    completos = closure_detours(graph, tramo)
    assert [d.route.length_km for d in completos.detours[:3]] == [81.3, 93.2, 94.6]
    por_grisen = completos.detours[0].route
    assert por_grisen.reverse_node_ids == ["grisen"]
    assert por_grisen.to_node_id == "bif-plasencia-de-jalon"
    assert completos.omitted == 217055
    assert closure_detours(graph, tramo, sin_sierra).omitted == 128711
    obras = Scenario(closures=["guadalajara-casetas:calatayud:embid-de-jalon"])
    sin_jalon = closure_detours(graph, tramo, obras)
    assert sin_jalon.omitted == 189596
    sin_jalon_ni_sierra = Scenario(closures=obras.closures + sin_sierra.closures)
    assert closure_detours(graph, tramo, sin_jalon_ni_sierra).omitted == 101252
    (
        via_perales,
        via_valencia,
        grisen_por_pio,
        grisen_por_recoletos,
        grisen_por_sol,
        al_cambiador,
        via_recoletos,
        via_haro,
        via_sol,
        por_chamartin,
        sol_haro,
        *_,
    ) = sin_jalon.detours
    # Por Haro y Castejón se llega antes a la bifurcación por Grisén que por Zaragoza.
    for d, km in ((grisen_por_pio, 691.1), (grisen_por_recoletos, 692.5), (grisen_por_sol, 693.3)):
        assert (d.route.to_node_id, d.route.length_km) == ("bif-plasencia-de-jalon", km)
        assert "enlace-grisen:grisen:cabanas-de-ebro" in d.route.segment_ids
        assert d.route.reverse_node_ids == ["miranda-de-ebro"]
    assert [d.route.length_km for d in (via_sol, sol_haro)] == [700.6, 702.0]
    assert all(SOL in d.route.segment_ids for d in (via_sol, sol_haro))
    assert (al_cambiador.route.from_node_id, al_cambiador.route.to_node_id) == (
        MADRID,
        "bif-cambiador-zaragoza",
    )
    assert al_cambiador.route.length_km == 698.4 and "haro" in al_cambiador.route.node_ids
    assert "cambiador-zaragoza-delicias" in al_cambiador.route.node_ids
    assert "cambiador-zaragoza-delicias" not in via_haro.route.node_ids
    assert (via_haro.route.from_node_id, via_haro.route.to_node_id) == (MADRID, ZARAGOZA)
    assert via_haro.route.length_km == 699.9 and "haro" in via_haro.route.node_ids
    assert [via_recoletos.route.length_km, por_chamartin.route.length_km] == [699.8, 701.3]
    for opcion in (al_cambiador, via_haro):
        assert "madrid-principe-pio" in opcion.route.node_ids
    for opcion in (via_recoletos, por_chamartin):
        assert "madrid-recoletos" in opcion.route.node_ids
        assert "haro" in opcion.route.node_ids
    assert (
        via_perales.route.from_node_id == "bif-vallecas-av" and via_perales.route.length_km == 647.4
    )
    assert (via_valencia.route.from_node_id, via_valencia.route.to_node_id) == (
        MADRID,
        "camp-de-tarragona",
    )
    # y de Camp de Tarragona a Barcelona-Sants, desde que está la línea de la costa, el rodeo por
    # La Feredat y Tarragona
    by_coast, *_ = closure_detours(graph, f"{BCN}:l-arboc:vilafranca-del-penedes").detours
    assert (by_coast.route.from_node_id, by_coast.route.to_node_id) == (
        "camp-de-tarragona",
        BARCELONA,
    )
    # (invirtiendo la marcha en Cambrils: 128,2 km; sin la regla de giro eran 111,6)
    assert (by_coast.route.length_km, by_coast.route.line_ids) == (128.2, [MED, COSTA])


def test_inverting_the_direction_gives_the_same_routes(graph: Graph) -> None:
    for a, b in [(MADRID, CORDOBA), ("sevilla-santa-justa", MANZANARES), (MADRID, "andujar")]:
        there = [r.segment_ids for r in find_routes(graph, a, b)]
        back = [list(reversed(r.segment_ids)) for r in find_routes(graph, b, a)]
        assert sorted(there) == sorted(back)


def _parity_cases(graph: Graph) -> dict[str, Any]:
    routes: list[dict[str, Any]] = [
        {"from": "alicante-terminal", "to": MURCIA, "scenario": "", **ONE_CHANGE},
        {"from": MURCIA, "to": "alicante-terminal", "scenario": "", **ONE_CHANGE},
        {"from": ZARAGOZA, "to": CORDOBA, "scenario": "", **ONE_CHANGE},
        {
            "from": CORDOBA,
            "to": ZARAGOZA,
            "scenario": "c~enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes",
            **ONE_CHANGE,
        },
        {"from": MADRID, "to": CORDOBA, "scenario": "", **ONE_CHANGE},
        {"from": MADRID, "to": CIUDAD_REAL, "scenario": "", **ONE_CHANGE},
        {
            "from": MADRID,
            "to": "sevilla-santa-justa",
            "scenario": "",
            "max_changes": 2,
            "max_ratio": None,
        },
        {
            "from": MADRID,
            "to": CIUDAD_REAL,
            "scenario": f"c~{URDA_CIUDAD_REAL};e~alcazar-de-san-juan~ciudad-real~110.5~200"
            f";v~{MZCR}:almagro:ciudad-real~95",
            "max_changes": 2,
            "max_ratio": None,
        },
        # La 024 une las dos líneas sin entrar en Atocha. Un cierre deja la ruta por Alcázar.
        {"from": "cuenca-fernando-zobel", "to": CIUDAD_REAL, "scenario": "", **DEFAULTS},
        {"from": CIUDAD_REAL, "to": "cuenca-fernando-zobel", "scenario": "", **DEFAULTS},
        {
            "from": "cuenca-fernando-zobel",
            "to": CIUDAD_REAL,
            "scenario": "c~enlace-blancales-yeles:bif-blancales:bif-yeles",
            **DEFAULTS,
        },
        # el criterio por defecto, el del comparador: sin tope útil de líneas y hasta el doble
        {"from": MADRID, "to": CORDOBA, "scenario": "", **DEFAULTS},
        {"from": MADRID, "to": CIUDAD_REAL, "scenario": "", **DEFAULTS},
        {"from": MADRID, "to": "andujar", "scenario": "", **DEFAULTS},
        {"from": MADRID, "to": "castello-de-la-plana", "scenario": "", **DEFAULTS},
        {"from": "castello-de-la-plana", "to": MADRID, "scenario": "", **DEFAULTS},
        {
            "from": "valencia-estacio-del-nord",
            "to": "castello-de-la-plana",
            "scenario": "c~enlace-jesus-joaquin-sorolla:bif-jesus:cambio-tension-jesus",
            **DEFAULTS,
        },
        # Los dos anchos y los regionales que invierten en Palencia.
        {
            "from": "valladolid-campo-grande",
            "to": "burgos-rosa-manzano",
            "scenario": "",
            **DEFAULTS,
        },
        {
            "from": "burgos-rosa-manzano",
            "to": "valladolid-campo-grande",
            "scenario": "",
            **DEFAULTS,
        },
        {
            "from": "valladolid-campo-grande",
            "to": "burgos-rosa-manzano",
            "scenario": "c~venta-de-banos-palencia:palencia-arroyo-de-villalobon:palencia",
            **DEFAULTS,
        },
        {"from": "magaz", "to": "palencia", "scenario": "", **DEFAULTS},
        # un rodeo que no llega al doble del total, pero sí donde se aparta del más corto
        {"from": "sevilla-santa-justa", "to": MANZANARES, "scenario": "", **DEFAULTS},
        # los baipases son parte de su línea: un solo recorrido, por ellos o, cerrado uno, por la
        # estación; y a una estación que un baipás rodea se llega por su ramal
        {"from": MADRID, "to": BARCELONA, "scenario": "", **DEFAULTS},
        {"from": MADRID, "to": BARCELONA, "scenario": f"c~{AROUND_ZARAGOZA}", **DEFAULTS},
        {"from": "lleida-pirineus", "to": MADRID, "scenario": "", **DEFAULTS},
        # un enlace es parte de la línea de la que cuelga, y ningún recorrido dobla una esquina
        # de su triángulo: de Alicante a Murcia hay uno, por el enlace
        {"from": "alicante-terminal", "to": MURCIA, "scenario": "", **DEFAULTS},
        {"from": MADRID, "to": MURCIA, "scenario": "", **DEFAULTS},
        # la regla de giro: de Sevilla a Málaga se invierte la marcha en Córdoba, porque las vías
        # de la bifurcación de Málaga no dejan girar; de Atocha a Chamartín se va por el túnel y
        # no doblando en Torrejón de Velasco; de Mérida a Badajoz, por la vía de Aljucén
        {"from": "sevilla-santa-justa", "to": "malaga-maria-zambrano", "scenario": "", **DEFAULTS},
        # Las vías de Cádiz se alcanzan por el cambiador. Si se cierra, hay que ir por Alcázar.
        {"from": MADRID, "to": "cadiz", "scenario": "", "max_changes": 3, "max_ratio": 1.2},
        {
            "from": "cadiz",
            "to": MADRID,
            "scenario": "c~enlace-cambiador-majarabique:majarabique:cambiador-majarabique",
            "max_changes": 3,
            "max_ratio": 1.2,
        },
        # Por la 442 se entra hacia Sevilla. Para salir hacia Huelva hace falta invertir.
        {"from": MADRID, "to": "huelva", "scenario": "", "max_changes": 3, "max_ratio": 1.1},
        {"from": MADRID, "to": "madrid-chamartin", "scenario": "", **DEFAULTS},
        {"from": "merida", "to": "badajoz", "scenario": "", **DEFAULTS},
        {"from": "valladolid-campo-grande", "to": "zamora", "scenario": "", **DEFAULTS},
        # La inversión en Sagunt solo es necesaria entre las dos entradas del sur.
        {"from": "segorbe-ciudad", "to": "pucol", "scenario": "", **DEFAULTS},
        {"from": "pucol", "to": "segorbe-ciudad", "scenario": "", **DEFAULTS},
        {"from": "madrid-principe-pio", "to": "madrid-chamartin", "scenario": "", **DEFAULTS},
        {"from": "madrid-chamartin", "to": "madrid-principe-pio", "scenario": "", **DEFAULTS},
        {"from": "madrid-principe-pio", "to": "aranjuez", "scenario": "", **DEFAULTS},
        {"from": "aranjuez", "to": "madrid-principe-pio", "scenario": "", **DEFAULTS},
        {"from": "madrid-chamartin", "to": "avila", "scenario": "", **DEFAULTS},
        {"from": "segorbe-ciudad", "to": "les-valls", "scenario": "", **DEFAULTS},
        # Para ir a A Coruña se pisa dos veces la aguja de Betanzos. Hacia Lugo basta una.
        {"from": "ferrol", "to": "a-coruna", "scenario": "", **DEFAULTS},
        {"from": "a-coruna", "to": "ferrol", "scenario": "", **DEFAULTS},
        {"from": "ferrol", "to": "lugo", "scenario": "", **DEFAULTS},
        {"from": "lugo", "to": "ferrol", "scenario": "", **DEFAULTS},
        # La vía de tres carriles de Valorio figura una sola vez en ambos recorridos.
        {"from": "valladolid-campo-grande", "to": "puebla-de-sanabria", "scenario": "", **DEFAULTS},
        {"from": "puebla-de-sanabria", "to": "valladolid-campo-grande", "scenario": "", **DEFAULTS},
        {"from": "toro-av", "to": "sanabria-av", "scenario": "", **DEFAULTS},
        {"from": "sanabria-av", "to": "toro-av", "scenario": "", **DEFAULTS},
        # La 502 llega a la estación y comparte solo el nodo de Cáceres con la 026.
        {"from": "caceres", "to": "valencia-de-alcantara", "scenario": "", **DEFAULTS},
        {"from": "valencia-de-alcantara", "to": "caceres", "scenario": "", **DEFAULTS},
        {"from": "merida", "to": "san-vicente-de-alcantara", "scenario": "", **DEFAULTS},
        {"from": "san-vicente-de-alcantara", "to": "merida", "scenario": "", **DEFAULTS},
        # La 516 llega a Los Rosales y enlaza con el ramal de Aljucén en Mérida.
        {"from": "merida", "to": "los-rosales", "scenario": "", **DEFAULTS},
        {"from": "los-rosales", "to": "merida", "scenario": "", **DEFAULTS},
        {"from": "caceres", "to": "llerena", "scenario": "", **DEFAULTS},
        {"from": "llerena", "to": "caceres", "scenario": "", **DEFAULTS},
        # Las dos entradas de la 512 y los regionales que salen de Jabugo.
        {"from": "zafra", "to": "huelva", "scenario": "", **DEFAULTS},
        {"from": "huelva", "to": "zafra", "scenario": "", **DEFAULTS},
        {"from": "jabugo-galaroza", "to": "huelva", "scenario": "", **DEFAULTS},
        {"from": "huelva", "to": "jabugo-galaroza", "scenario": "", **DEFAULTS},
    ]
    detours: list[dict[str, Any]] = [
        {"segment_id": URDA_CIUDAD_REAL, "scenario": ""},
        {"segment_id": f"{CONV}:venta-de-cardenas:vilches", "scenario": ""},
        {"segment_id": f"{MZCR}:almagro:ciudad-real", "scenario": f"c~{LAV}:adamuz:cordoba"},
        # los tres salen por nodos distintos y ninguno sobra: cada uno es el más corto desde el suyo
        {"segment_id": f"{LAV}:cordoba:bif-malaga", "scenario": ""},
        # un solo rodeo listado y dos omitidos, que alargan el mismo camino por Ciudad Real o Madrid
        {"segment_id": f"{LBMG}:iznalloz:granada", "scenario": ""},
        # la entrada a una estación se salva por su baipás, y el baipás, por la estación
        {"segment_id": f"{BCN}:bif-moncasi:bif-cambiador-zaragoza", "scenario": ""},
        {"segment_id": AROUND_LLEIDA, "scenario": ""},
    ]
    # Los Avant de Málaga y los que llegan por Santa Ana desde Córdoba y Sevilla.
    for ciudad in ("malaga-maria-zambrano", CORDOBA, "sevilla-santa-justa"):
        for a, b in ((ciudad, "granada"), ("granada", ciudad)):
            routes.append({"from": a, "to": b, "scenario": "", **DEFAULTS})
    for start, end in (("navalmoral-de-la-mata", "caceres"), ("caceres", "navalmoral-de-la-mata")):
        for ratio in (DEFAULT_MAX_RATIO, 100):
            routes.append(
                {
                    "from": start,
                    "to": end,
                    "scenario": "",
                    "max_changes": DEFAULT_MAX_CHANGES,
                    "max_ratio": ratio,
                }
            )
    for start in ("medina-del-campo", "medina-del-campo-av", "madrid-principe-pio"):
        for end in ("salamanca", "salamanca-la-alamedilla"):
            for a, b in ((start, end), (end, start)):
                routes.append({"from": a, "to": b, "scenario": "", **DEFAULTS})
    # El cierre del acceso convencional conserva el recorrido desde la estación AV.
    routes.append(
        {
            "from": "medina-del-campo-av",
            "to": "salamanca",
            "scenario": "c~medina-del-campo-salamanca:medina-del-campo:cambio-tension-medina",
            **DEFAULTS,
        }
    )
    for case in routes:
        found = find_routes(
            graph,
            case["from"],
            case["to"],
            Scenario.from_code(case["scenario"]),
            max_changes=case["max_changes"],
            max_ratio=case["max_ratio"],
        )
        case["expected"] = [r.model_dump() for r in found]
    for case in detours:
        scenario = Scenario.from_code(case["scenario"])
        case["expected"] = closure_detours(graph, case["segment_id"], scenario).model_dump()
    return {"routes": routes, "detours": detours}


def test_huelva_keeps_the_direct_link_and_the_call_at_santa_justa(graph: Graph) -> None:
    """El 02384 va por San Jerónimo y el 02494 entra en Santa Justa: hacen falta los dos caminos."""
    for start, end in (
        ("madrid-puerta-de-atocha", "huelva"),
        ("huelva", "madrid-puerta-de-atocha"),
    ):
        directo, con_parada = find_routes(graph, start, end)[:2]
        assert (directo.length_km, directo.reverse_node_ids) == (573.6, [])
        assert "enlace-san-jeronimo:bif-san-jeronimo-cambiador:bif-san-jeronimo" in (
            directo.segment_ids
        )
        assert (con_parada.length_km, con_parada.reverse_node_ids) == (
            587.3,
            ["sevilla-santa-justa"],
        )


def test_parity_cases_match_the_fixture_shared_with_the_client(graph: Graph) -> None:
    """El cliente resuelve estos mismos casos y los compara con este mismo fichero.

    Si el cálculo cambia a propósito, se regenera con ``ONIEL_UPDATE_FIXTURES=1 uv run pytest
    tests/test_routing.py`` y el cliente tiene que seguir dando lo mismo.
    """
    cases = _parity_cases(graph)
    if os.environ.get("ONIEL_UPDATE_FIXTURES"):
        PARITY.parent.mkdir(parents=True, exist_ok=True)
        PARITY.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    assert cases == json.loads(PARITY.read_text(encoding="utf-8"))
    assert all(case["expected"] for case in cases["routes"])
    assert all(case["expected"]["detours"] for case in cases["detours"])


def _first(
    graph: Graph, a: str, b: str, scenario: Scenario | None, max_changes: int | None
) -> object:
    """El más corto por la enumeración: lo que ``shortest_route`` tiene que dar sin enumerar."""
    found = find_routes(graph, a, b, scenario, max_changes=max_changes, max_ratio=None)
    return found[0] if found else None


def test_the_shortest_route_is_the_first_of_the_enumeration(graph: Graph) -> None:
    """``shortest_route`` no enumera los caminos, pero da el mismo que encabeza ``find_routes``.

    Se comprueba con los casos de paridad y con una muestra de lo que pide el cálculo de los
    tramos sin otro camino: los extremos de un grupo de trenes con su tramo cerrado, con el tope
    de cambios de línea de ese cálculo y sin tope.
    """
    cases: list[tuple[str, str, Scenario | None]] = [
        (case["from"], case["to"], Scenario.from_code(case["scenario"]))
        for case in _parity_cases(graph)["routes"]
    ]
    alternatives = json.loads(ALTERNATIVES.read_text(encoding="utf-8"))
    groups = sorted(
        {
            (segment["segment_id"], group["from_node_id"], group["to_node_id"])
            for segment in alternatives["segments"]
            for group in segment["groups"]
        }
    )
    assert len(groups) > 2000
    cases += [(a, b, Scenario(closures=[closed])) for closed, a, b in groups[::40]]
    for a, b, scenario in cases:
        for max_changes in (5, None):
            expected = _first(graph, a, b, scenario, max_changes)
            assert shortest_route(graph, a, b, scenario, max_changes=max_changes) == expected, (
                a,
                b,
                scenario,
                max_changes,
            )


def test_the_shortest_route_respects_the_cap_on_line_changes(graph: Graph) -> None:
    """Con tope, el más corto es el más corto de los que lo cumplen, aunque haya otro más corto."""
    cierre = Scenario(closures=[URDA_CIUDAD_REAL])
    free = shortest_route(graph, MADRID, "merida", cierre)
    assert free is not None and len(free.legs) == 4 and free.length_km == 399.1
    capped = shortest_route(graph, MADRID, "merida", cierre, max_changes=2)
    assert capped == _first(graph, MADRID, "merida", cierre, 2)
    assert capped is not None and len(capped.legs) == 3 and capped.length_km == 539.2
    assert "cabeza-del-buey" in capped.node_ids
    assert capped.length_km > free.length_km
    assert shortest_route(graph, MADRID, "merida", cierre, max_changes=1) is None
    convencional = shortest_route(graph, MADRID, CORDOBA, cierre, max_changes=0)
    assert convencional == _first(graph, MADRID, CORDOBA, cierre, 0)
    assert convencional is not None and convencional.line_ids == [CONV]


def test_the_shortest_route_uses_a_sketched_link_and_knows_when_there_is_none(graph: Graph) -> None:
    link = SketchLink(from_node_id=MADRID, to_node_id=CORDOBA, length_km=10, speed_kmh=100)
    sketched = shortest_route(graph, MADRID, CORDOBA, Scenario(links=[link]))
    assert sketched is not None and sketched.length_km == 10
    assert shortest_route(graph, MADRID, MADRID) is None
    with pytest.raises(ScenarioError):
        shortest_route(graph, MADRID, "no-existe")
    # Tras la entrada de alta velocidad quedan el cambiador, la 400 y la vía de Huelva.
    isolated = next(
        e.id for e in graph.edges if e.line_id == LAV and "sevilla-santa-justa" in (e.a, e.b)
    )
    rodeo = shortest_route(graph, MADRID, "sevilla-santa-justa", Scenario(closures=[isolated]))
    assert rodeo is not None and rodeo.length_km == 470.4
    assert "cambiador-majarabique" in rodeo.node_ids and isolated not in rodeo.segment_ids
    cambio = "enlace-cambiador-majarabique:majarabique:cambiador-majarabique"
    rodeo = shortest_route(
        graph, MADRID, "sevilla-santa-justa", Scenario(closures=[isolated, cambio])
    )
    assert rodeo is not None and rodeo.length_km == 569.9
    assert "lora-del-rio" in rodeo.node_ids and "huelva" not in rodeo.node_ids
    sur = "cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion"
    rodeo = shortest_route(
        graph, MADRID, "sevilla-santa-justa", Scenario(closures=[isolated, cambio, sur])
    )
    assert rodeo is not None and rodeo.length_km == 766.9
    assert rodeo.reverse_node_ids == ["huelva"]
    assert "zafra" in rodeo.node_ids and isolated not in rodeo.segment_ids
    ambos = Scenario(
        closures=[isolated, cambio, sur, "zafra-huelva:bif-zafra:fregenal-de-la-sierra"]
    )
    assert shortest_route(graph, MADRID, "sevilla-santa-justa", ambos) is None


@pytest.mark.parametrize("destination,km", [("san-sebastian-donostia", 549.0), ("irun", 565.9)])
def test_madrid_san_sebastian_e_irun_en_ambos_sentidos(
    graph: Graph, destination: str, km: float
) -> None:
    """Los trenes de Madrid cambian de ancho en Burgos y siguen por Vitoria."""
    outward = find_routes(graph, "madrid-chamartin", destination)
    backward = find_routes(graph, destination, "madrid-chamartin")
    assert outward and backward
    assert outward[0].length_km == pytest.approx(km, abs=0.1)
    assert backward[0].length_km == outward[0].length_km
    assert "cambiador-burgos" in outward[0].node_ids
    assert outward[0].time_min is backward[0].time_min is None
    assert backward[0].node_ids == list(reversed(outward[0].node_ids))
    assert outward[0].line_ids[-1] == "vitoria-irun"
    for routes in (outward, backward):
        assert "pamplona" not in routes[0].node_ids
        assert len(set(routes[0].node_ids)) == len(routes[0].node_ids)
        assert all(not ({BCN, "enlace-atocha-chamartin"} <= set(r.line_ids)) for r in routes)
        assert any(
            "madrid-principe-pio" in r.node_ids and "pinar-de-las-rozas" in r.node_ids
            for r in routes
        )
    for a, b in [(MADRID, destination), (destination, MADRID)]:
        assert any(
            {"pamplona", "grisen", "cabanas-de-ebro"} <= set(r.node_ids) and not r.reverse_node_ids
            for r in find_routes(graph, a, b)
        )


def test_extended_line_closures_compare_routes_between_passenger_stations(graph: Graph) -> None:
    """Los dos tramos de Albacete a Almansa comparten un cierre y los enlaces conservan su giro."""
    from oniel.domain.station_closures import STATION_CLOSURES

    link = "enlace-la-encina-caudete:la-encina:caudete"
    junction = "alcazar-albacete:la-encina:bif-la-encina"
    to_caudete = "valencia-xativa-alicante:bif-la-encina:caudete"
    for journey in STATION_CLOSURES.values():
        assert graph.nodes[journey.from_id].kind == graph.nodes[journey.to_id].kind == "estacion"
        regular = find_routes(graph, journey.from_id, journey.to_id)
        assert set(regular[0].segment_ids) == set(journey.segment_ids)
        closed = Scenario(closures=list(journey.segment_ids))
        for route in find_routes(graph, journey.from_id, journey.to_id, closed):
            assert not set(route.segment_ids).intersection(journey.segment_ids)
            assert len({link, junction, to_caudete}.intersection(route.segment_ids)) <= 1
            if "hellin" in route.node_ids:
                assert (journey.from_id, journey.to_id) in {
                    ("almansa", "la-encina"),
                    ("la-encina", "caudete"),
                }
                assert route.reverse_node_ids == ["albacete-los-llanos", "alicante-terminal"]
                acceso = "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal"
                assert route.segment_ids.count(acceso) == 2
                assert route.node_ids.count("bif-chinchilla") == 2
                assert {"chinchilla-murcia", "alicante-elx-murcia"} <= set(route.line_ids)
    for end, side in [("alicante-terminal", link), ("valencia-estacio-del-nord", junction)]:
        there = find_routes(graph, MADRID, end)
        back = find_routes(graph, end, MADRID)
        conventional = next(r for r in there[:3] if "almansa" in r.node_ids)
        assert side in conventional.segment_ids
        assert conventional.segment_ids[::-1] in [r.segment_ids for r in back[:3]]


def test_el_acceso_de_principe_pio_solo_continua_hacia_las_matas_en_pinar(graph: Graph) -> None:
    terminal = "madrid-principe-pio"
    pinar = "pinar-de-las-rozas"
    for destino, km, minutos in [("avila", 120.6, 62), ("valladolid-campo-grande", 249.5, 112)]:
        for desde, hasta in [(terminal, destino), (destino, terminal)]:
            ruta = find_routes(graph, desde, hasta)[0]
            assert (ruta.length_km, ruta.time_min) == (km, minutos)
            nodos = ruta.node_ids if desde == terminal else list(reversed(ruta.node_ids))
            assert nodos[nodos.index(pinar) + 1] == "las-matas"
    for desde, hasta in [(terminal, "pitis"), ("pitis", terminal)]:
        # El Paso de Pirámides permite llegar a Pitis por Chamartín sin pasar por Pinar.
        corta, por_sol = find_routes(graph, desde, hasta)
        assert por_sol.length_km == 22.0 and SOL in por_sol.segment_ids
        assert pinar not in por_sol.node_ids and "paso-piramides" in por_sol.node_ids
        assert corta.length_km == 21.3 and "paso-piramides" in corta.node_ids
        assert pinar not in corta.node_ids and "madrid-recoletos" in corta.node_ids
        for ruta in find_routes(graph, desde, hasta, max_ratio=None):
            if pinar in ruta.node_ids:
                pos = ruta.node_ids.index(pinar)
                assert "las-matas" in (ruta.node_ids[pos - 1], ruta.node_ids[pos + 1])


@pytest.mark.parametrize("vuelta", [False, True])
def test_desde_navalmoral_se_puede_entrar_en_plasencia_o_evitarla(
    graph: Graph, vuelta: bool
) -> None:
    extremos = (
        ("caceres", "navalmoral-de-la-mata") if vuelta else ("navalmoral-de-la-mata", "caceres")
    )
    directo, antigua, estacion, *otros = find_routes(graph, *extremos, max_ratio=100)
    assert len(otros) == MAX_ROUTES - 3
    assert [r.length_km for r in otros[:4]] == [809.0, 842.2, 913.2, 1078.7]
    assert "montijo" in otros[1].reverse_node_ids
    assert "badajoz" in otros[2].reverse_node_ids
    cerrado = Scenario(closures=["lav-plasencia-badajoz:bif-granja-las-encinas:bif-la-isla-026"])
    previos = find_routes(graph, *extremos, cerrado, max_ratio=100)[3:]
    assert [r.length_km for r in previos[:4]] == [809.0, 1078.7, 1207.5, 1348.2]
    assert all(("zafra" in r.node_ids) != ("cabeza-del-buey" in r.node_ids) for r in otros)
    assert "puertollano" in otros[0].node_ids and "cabeza-del-buey" in otros[0].node_ids
    assert ["huelva" in r.node_ids for r in previos[:4]] == [False, False, True, False]
    sin_sierra = Scenario(
        closures=[
            "ciudad-real-puertollano-merida:puertollano:acceso-refineria-puertollano",
            "zafra-huelva:bif-zafra:fregenal-de-la-sierra",
            "cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion",
            "cordoba-sevilla-convencional:lora-del-rio:rosales-400",
        ]
    )
    assert find_routes(graph, *extremos, sin_sierra, max_ratio=100) == [directo, antigua, estacion]
    assert find_routes(graph, *extremos) == [directo, antigua]
    assert [
        (r.length_km, r.time_min, r.reverse_node_ids) for r in (directo, antigua, estacion)
    ] == [(129.3, 49, []), (130.0, 59, []), (146.3, 55, ["plasencia"])]
    for ruta, centro in [
        (directo, ["monfrague", "bif-el-chaparral", "arroyo-de-la-herrera", "bif-el-palmeral"]),
        (antigua, ["monfrague", "mirabel", "casas-de-millan", "canaveral", "bif-casa-de-la-torre"]),
        (
            estacion,
            [
                "bif-el-chaparral",
                "bif-san-esteban",
                "plasencia",
                "bif-san-esteban",
                "arroyo-de-la-herrera",
            ],
        ),
    ]:
        nodos = ruta.node_ids[::-1] if vuelta else ruta.node_ids
        indice = nodos.index(centro[0])
        assert nodos[indice : indice + len(centro)] == centro


def test_se_acotan_los_recorridos_sin_perder_empates_ni_el_ultimo_admitido() -> None:
    # Dieciséis caminos de dos tramos. El que mide justo el doble sigue
    # dentro. Se prueban ambos sentidos y el orden inverso de las aristas.
    via = [f"v{i:02d}" for i in range(16)]
    nodes = {n: GraphNode(n, n, "estacion", "principal") for n in ["a", "b", "c", *via]}
    lengths = [1.0, 1.2, 2.0, 2.0, 2.01, *[3.0] * 11]
    edges = tuple(
        Edge(n + end, None, n, end, length, None, None)
        for n, length in zip(via, lengths, strict=True)
        for end in ("a", "b")
    )
    for order in (edges, edges[::-1]):
        g = Graph(nodes, order, {}, {})
        assert not find_routes(g, "a", "c")
        for a, b in (("a", "b"), ("b", "a")):
            bounded = find_routes(g, a, b)
            assert [r.node_ids[1] for r in bounded] == via[:4]
            all_ratios = find_routes(g, a, b, max_ratio=None)
            assert [r.node_ids[1] for r in all_ratios] == via[:MAX_ROUTES]
            cut = Scenario(closures=["v00a"])
            assert [r.node_ids[1] for r in find_routes(g, a, b, cut)] == via[1:5]
            assert not find_routes(g, a, b, max_changes=0)


def test_se_evitan_las_continuaciones_que_no_pueden_volver_a_tiempo() -> None:
    # A-B-C y A-D-C. Sin cota se enumeran las dos. La rama lejana vuelve
    # a cruzar el límite incluso sin imponer las restricciones de giro.
    nodes = {n: GraphNode(n, n, "estacion", "principal") for n in "ABCD"}
    edges = tuple(
        Edge(a + b, None, a, b, km, None, None)
        for a, b, km in [("A", "D", 1.0), ("D", "C", 4.0), ("A", "B", 1.0), ("B", "C", 1.0)]
    )
    g = Graph(nodes, edges, {}, {})
    complete = _walk(g, "A", lambda n: n == "C", lambda n: True, lambda e: True, None)
    reduced = _walk(
        g, "A", lambda n: n == "C", lambda n: True, lambda e: True, None, destination="C", ratio=2
    )
    assert len(complete) == 2
    assert [[e.id for e, _ in path] for path in reduced] == [["AB", "BC"]]


@pytest.mark.parametrize(
    ("origin", "destination", "reversals"),
    [
        ("segorbe-ciudad", "pucol", ["sagunt"]),
        ("segorbe-ciudad", "les-valls", []),
        ("pucol", "les-valls", []),
        ("segorbe-ciudad", "sagunt", []),
    ],
)
def test_inversion_en_sagunt_solo_entre_teruel_y_valencia(
    graph: Graph, origin: str, destination: str, reversals: list[str]
) -> None:
    for start, end in ((origin, destination), (destination, origin)):
        route = find_routes(graph, start, end)[0]
        assert "sagunt" in route.node_ids
        assert route.reverse_node_ids == reversals


def test_el_pasillo_verde_continua_por_recoletos_y_llega_a_aranjuez_con_inversion(
    graph: Graph,
) -> None:
    pio = "madrid-principe-pio"
    chamartin = "madrid-chamartin"
    for origen, destino, km, minutos, inversion in [
        (pio, MADRID, 7.2, 6, []),
        (pio, chamartin, 15.1, 14, []),
        (pio, "aranjuez", 55.3, 30, [MADRID]),
    ]:
        ida = find_routes(graph, origen, destino)[0]
        vuelta = find_routes(graph, destino, origen)[0]
        assert vuelta.node_ids == list(reversed(ida.node_ids))
        assert vuelta.segment_ids == list(reversed(ida.segment_ids))
        assert ida.reverse_node_ids == vuelta.reverse_node_ids == inversion
        assert ida.length_km == vuelta.length_km == km
        assert ida.time_min == vuelta.time_min == minutos
        assert ida.node_ids[:4] == [
            pio,
            "paso-piramides",
            "bif-santa-catalina-pasillo-verde",
            MADRID,
        ]
        if destino == chamartin:
            assert ida.node_ids[4:] == ["madrid-recoletos", "madrid-nuevos-ministerios", chamartin]


def test_agrupacion_de_andenes_en_los_dos_extremos_del_tunel(graph: Graph) -> None:
    from oniel.routing.graph import _link_turn

    for station, iberico, estandar in [
        (
            MADRID,
            {CONV, "enlace-pasillo-verde", "enlace-atocha-chamartin", "enlace-tunel-sol"},
            {BCN, LAV},
        ),
        (
            "madrid-chamartin",
            {
                "madrid-avila-valladolid",
                "enlace-atocha-chamartin",
                "enlace-tunel-sol",
                "madrid-guadalajara",
            },
            {"lav-madrid-valladolid", "lav-madrid-valencia"},
        ),
    ]:
        arms = {e.line_id: e for e in graph.edges_at(station)}
        assert set(arms) == iberico | estandar
        for first in iberico:
            for second in estandar:
                assert _link_turn(graph, station, arms[first], arms[second]) == "blocked"
                assert _link_turn(graph, station, arms[second], arms[first]) == "blocked"


@pytest.mark.parametrize(
    "origen", ["alicante-terminal", "madrid-chamartin", "valladolid-campo-grande"]
)
def test_un_corte_antes_de_palencia_no_se_puede_saltar_con_un_bucle(
    graph: Graph,
    origen: str,
) -> None:
    # El acceso de la 084 a la 160 por el cambiador también necesita estos
    # tramos. La vía estándar de Palencia no comunica con los andenes ibéricos.
    for tramo in [
        "venta-de-banos-palencia:aguja-villalobon:palencia-arroyo-de-villalobon",
        "venta-de-banos-palencia:palencia-arroyo-de-villalobon:palencia",
    ]:
        cierre = Scenario(closures=[tramo])
        for a, b in ((origen, "santander"), ("santander", origen)):
            # El nuevo camino por Ourense, Monforte y León permite entrar por el norte.
            sil = "monforte-ourense:canaval:areas"
            corto = shortest_route(graph, a, b, cierre)
            assert corto is not None and sil in corto.segment_ids
            lugo = "monforte-lugo-coruna:guitiriz:teixeiro"
            opciones = find_routes(graph, a, b, cierre, max_ratio=None)
            assert opciones and all(
                ((sil in r.segment_ids) != (lugo in r.segment_ids)) and tramo not in r.segment_ids
                for r in opciones
            )
            sin_sil = Scenario(closures=[tramo, sil])
            por_lugo = shortest_route(graph, a, b, sin_sil)
            assert por_lugo is not None and lugo in por_lugo.segment_ids
            assert sil not in por_lugo.segment_ids and "a-coruna" in por_lugo.reverse_node_ids
            bloqueado = Scenario(closures=[tramo, sil, lugo])
            assert shortest_route(graph, a, b, bloqueado) is None
            assert not find_routes(graph, a, b, bloqueado, max_ratio=None)
            assert shortest_route(graph, a, b) is not None


def test_los_dos_cambiadores_de_leon_y_la_inversion_se_distinguen(graph: Graph) -> None:
    for a, b in (("palencia", "leon"), ("leon", "palencia")):
        opciones = find_routes(graph, a, b)
        assert [(r.length_km, r.time_min) for r in opciones] == [
            (114.7, None),
            (114.7, 26),
            (114.7, None),
            (122.2, None),
            (122.2, None),
        ]
        assert [
            ("cambiador-vilecha" in r.node_ids, "cambiador-clasificacion" in r.node_ids)
            for r in opciones
        ] == [(True, False), (False, False), (True, True), (False, False), (False, True)]
    for a, b in (("palencia", "quintana-raneros"), ("quintana-raneros", "palencia")):
        directos = find_routes(graph, a, b)
        assert len(directos) == 3
        assert all(r.reverse_node_ids == ["leon"] for r in directos)
        regional = next(r for r in directos if "sahagun" in r.node_ids)
        assert regional.segment_ids.count("palencia-leon:entrada-leon:leon") == 2
