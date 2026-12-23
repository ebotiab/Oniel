"""Trenes por tramo y alternativa en la red cargada, sobre la red de la instantánea del visor."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from oniel.analysis.criticality import (
    SCOPE_NOTE,
    ServicePath,
    corridor,
    other_way,
    segment_alternatives,
)
from oniel.domain.schemas import (
    AlternativesOut,
    LineSummary,
    NetworkIndexOut,
    SegmentAlternativesOut,
    SegmentOut,
)
from oniel.domain.station_closures import STATION_CLOSURES
from oniel.routing import (
    DEFAULT_MAX_RATIO,
    Graph,
    Scenario,
    ScenarioError,
    build_graph,
    find_routes,
    route_along,
    shortest_route,
)

DATA = Path(__file__).resolve().parents[2] / "frontend" / "public" / "data"

LAV, CONV, MZCR, JAEN, LBMG, ALBACETE = (
    "lav-madrid-sevilla",
    "convencional-madrid-alcazar-cordoba",
    "manzanares-ciudad-real",
    "espeluy-jaen",
    "linares-baeza-moreda-granada",
    "alcazar-albacete",
)
LAV_MALAGA, LAV_GRANADA = "lav-cordoba-malaga", "lav-antequera-granada"
BCN = "lav-madrid-barcelona"
LAV_VALENCIA = "lav-madrid-valencia"
LAV_ALICANTE = "lav-albacete-alicante"
LAV_MURCIA = "lav-monforte-murcia"
MEDITERRANEO = "valencia-castello-tarragona"
LAV_VALLADOLID = "lav-madrid-valladolid"
LAV_LEON = "lav-valladolid-leon"
LAV_OURENSE = "lav-olmedo-ourense"
LAV_BURGOS = "lav-venta-de-banos-burgos"
LEON_GIJON = "leon-oviedo-gijon"
BURGOS_VITORIA = "burgos-miranda-vitoria"
LAV_SANTIAGO = "lav-ourense-santiago"
EJE_ATLANTICO = "eje-atlantico"
SEVILLA_CADIZ = "sevilla-cadiz"
LAV_FIGUERES = "lav-barcelona-figueres"
LINK = "enlace-monforte-del-cid"
#: Las cuatro líneas de Extremadura: de Madrid a Plasencia, la de alta velocidad hasta Badajoz,
#: la de Aljucén a Mérida y el trazado antiguo de Monfragüe a Cáceres.
MADRID_PLASENCIA, LAV_BADAJOZ, RAMAL_MERIDA, MONFRAGUE_CACERES = (
    "madrid-plasencia",
    "lav-plasencia-badajoz",
    "ramal-merida",
    "monfrague-caceres",
)
MADRID, CORDOBA, SEVILLA = "madrid-puerta-de-atocha", "cordoba", "sevilla-santa-justa"
ADAMUZ_CORDOBA = f"{LAV}:adamuz:cordoba"
CORDOBA_BIF_MALAGA = f"{LAV}:cordoba:bif-malaga"
ALMAGRO_CIUDAD_REAL = f"{MZCR}:almagro:ciudad-real"
ALBACETE_NODES = [
    "alcazar-de-san-juan",
    "campo-de-criptana",
    "socuellamos",
    "villarrobledo",
    "minaya",
    "la-roda-de-albacete",
    "la-gineta",
    "albacete-los-llanos",
]
ALBACETE_SEGMENTS = [
    f"{ALBACETE}:{a}:{b}" for a, b in zip(ALBACETE_NODES, ALBACETE_NODES[1:], strict=False)
]


def _read(name: str) -> Any:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def lines() -> list[LineSummary]:
    return NetworkIndexOut.model_validate(_read("index.json")).lines


@pytest.fixture(scope="module")
def graph(lines: list[LineSummary]) -> Graph:
    index = NetworkIndexOut.model_validate(_read("index.json"))
    segments = [SegmentOut(id=f.id, **f.properties) for f in index.segment_features.features]
    return build_graph(lines, index.nodes, segments, index.turns)


def _path(graph: Graph, from_node: str, to_node: str, nth: int = 0) -> frozenset[str]:
    """Los tramos del recorrido número ``nth`` entre dos nodos, del más corto al más largo."""
    return frozenset(find_routes(graph, from_node, to_node)[nth].segment_ids)


def _of(result: list[SegmentAlternativesOut], segment_id: str) -> SegmentAlternativesOut:
    return next(s for s in result if s.segment_id == segment_id)


def test_the_conventional_line_is_the_alternative_to_high_speed_between_madrid_and_cordoba(
    graph: Graph,
) -> None:
    trains = [
        ServicePath("ave-1", "renfe", _path(graph, MADRID, CORDOBA)),
        ServicePath("ave-2", "renfe", _path(graph, MADRID, CORDOBA)),
        ServicePath("ouigo-1", "ouigo", _path(graph, MADRID, CORDOBA)),
    ]
    segment = _of(segment_alternatives(graph, trains), ADAMUZ_CORDOBA)
    assert (segment.trains, segment.with_alternative, segment.without_alternative) == (3, 3, 0)
    assert segment.by_operator == {"ouigo": 1, "renfe": 2}
    [group] = segment.groups
    assert (group.from_node_id, group.to_node_id, group.trains) == (MADRID, CORDOBA, 3)
    assert (group.length_km, group.time_min, group.line_ids) == (343.7, 81, [LAV])
    alternative = group.alternative
    assert alternative is not None
    # con Adamuz – Córdoba cerrado queda la línea convencional entera: 440,7 km frente a 343,7
    assert alternative.line_ids == [CONV]
    assert (alternative.length_km, alternative.extra_km) == (440.7, 97.0)
    assert alternative.time_min is not None and alternative.extra_min == alternative.time_min - 81
    assert alternative.single_track_km == 194.1
    assert alternative.via[:2] == ["Aranjuez", "Alcázar de San Juan"]


def test_hacia_sevilla_se_puede_pasar_por_la_convencional_desde_cordoba_y_madrid(
    graph: Graph,
) -> None:
    trains = [ServicePath("ave-1", "renfe", _path(graph, MADRID, SEVILLA))]
    result = segment_alternatives(graph, trains)
    south = _of(result, f"{LAV}:bif-malaga:majarabique")
    first = _of(result, CORDOBA_BIF_MALAGA)
    for tramo in (south, first):
        assert (tramo.trains, tramo.with_alternative, tramo.without_alternative) == (1, 1, 0)
        camino = tramo.groups[0].alternative
        assert camino is not None
        assert camino.line_ids == [CONV, "cordoba-sevilla-convencional", "sevilla-huelva"]
        assert camino.length_km == 569.9
    # El Avant puede salir de Córdoba por la 400 y entrar en Santa Justa por la 440.
    corto = segment_alternatives(
        graph, [ServicePath("avant-1", "renfe", _path(graph, "cordoba", SEVILLA))]
    )
    for tramo_id in (f"{LAV}:bif-malaga:majarabique", CORDOBA_BIF_MALAGA):
        tramo = _of(corto, tramo_id)
        assert (tramo.trains, tramo.with_alternative, tramo.without_alternative) == (1, 1, 0)
        camino = tramo.groups[0].alternative
        assert camino is not None
        assert camino.line_ids == ["cordoba-sevilla-convencional", "sevilla-huelva"]
        assert camino.length_km == 129.3
    # un tren a Málaga sí la tiene: llega a su línea sin pasar por la bifurcación hacia Sevilla
    to_malaga = [ServicePath("ave-2", "renfe", _path(graph, MADRID, "malaga-maria-zambrano"))]
    by_granada = _of(segment_alternatives(graph, to_malaga), CORDOBA_BIF_MALAGA)
    assert (by_granada.with_alternative, by_granada.without_alternative) == (1, 0)
    alternative = by_granada.groups[0].alternative
    assert alternative is not None
    assert alternative.line_ids == [CONV, LBMG, LAV_GRANADA, LAV_MALAGA]
    # el mismo tren, al norte de Córdoba, sí tiene otro camino
    north = _of(result, ADAMUZ_CORDOBA)
    assert north.without_alternative == 0
    assert north.groups[0].to_node_id == SEVILLA


def test_another_way_counts_however_many_lines_it_chains(graph: Graph) -> None:
    """El otro camino de un tren es el más corto que hay, encadene las líneas que encadene.

    Un tren de Valencia a Valladolid cruza Madrid por Chamartín. Con un tramo cerrado entre
    Torrejón de Velasco y la bifurcación de Albacete, su otro camino es el más corto que da el
    grafo con ese tramo cerrado, sin tope de cambios de línea (hasta noviembre de 2026 se buscaba
    primero con un tope de cinco)."""
    valencia, valladolid = "valencia-joaquin-sorolla", "valladolid-campo-grande"
    closed_segment = f"{LAV_VALENCIA}:horcajada:cuenca-fernando-zobel"
    own = _path(graph, valencia, valladolid)
    assert closed_segment in own
    shortest = shortest_route(graph, valencia, valladolid, Scenario(closures=[closed_segment]))
    assert shortest is not None and len(shortest.legs) > 2
    segment = _of(segment_alternatives(graph, [ServicePath("ave-1", "renfe", own)]), closed_segment)
    assert (segment.with_alternative, segment.without_alternative) == (1, 0)
    alternative = segment.groups[0].alternative
    assert alternative is not None
    assert (alternative.length_km, alternative.line_ids) == (shortest.length_km, shortest.line_ids)


def test_trains_are_grouped_by_their_way_through_the_loaded_lines(graph: Graph) -> None:
    direct = _path(graph, MADRID, "merida")
    # Dos por Plasencia sin entrar en la estación y uno por Manzanares y Puertollano.
    montijo = find_routes(graph, MADRID, "merida")[2]
    assert (montijo.length_km, montijo.reverse_node_ids) == (449.3, ["plasencia", "montijo"])
    diverted = _path(graph, MADRID, "merida", nth=3)
    assert ALMAGRO_CIUDAD_REAL in diverted
    trains = [
        ServicePath("md-1", "renfe", direct),
        ServicePath("md-2", "renfe", direct),
        ServicePath("md-3", "renfe", diverted),
    ]
    segment = _of(
        segment_alternatives(graph, trains), f"{CONV}:madrid-puerta-de-atocha:bif-planetario"
    )
    assert [(g.trains, g.length_km) for g in segment.groups] == [(2, 399.1), (1, 539.2)]
    assert [g.alternative.extra_km for g in segment.groups if g.alternative] == [310.2, 170.1]
    # Solo el de Puertollano pasa por Almagro. Al desviarlo por Cáceres se acorta el viaje.
    detour = _of(segment_alternatives(graph, trains), ALMAGRO_CIUDAD_REAL)
    [group] = detour.groups
    assert group.alternative is not None
    assert group.alternative.line_ids == [
        CONV,
        "madrid-plasencia",
        "lav-plasencia-badajoz",
        "ramal-merida",
    ]
    assert group.alternative.extra_km == -140.1


def test_every_segment_is_listed_even_without_trains(graph: Graph) -> None:
    result = segment_alternatives(graph, [])
    assert [s.segment_id for s in result] == [
        e.id for e in graph.edges if e.id not in STATION_CLOSURES
    ]
    assert all(s.trains == 0 and s.groups == [] for s in result)


def test_corridor_keeps_only_the_stretch_joined_to_the_segment(graph: Graph) -> None:
    lav = find_routes(graph, MADRID, SEVILLA)[0].segment_ids
    # un tren que sale de las líneas cargadas y vuelve: dos trozos sueltos
    broken = [s for s in lav if s != f"{LAV}:ciudad-real:puertollano"]
    start, path = corridor(graph, broken, ADAMUZ_CORDOBA)
    assert start == "puertollano"
    assert [e.id for e in path] == lav[lav.index(f"{LAV}:puertollano:villanueva-de-cordoba") :]
    start, path = corridor(graph, broken, f"{LAV}:urda:ciudad-real")
    assert (start, path[-1].id) == (MADRID, f"{LAV}:urda:ciudad-real")


def test_corridor_of_a_train_that_leaves_a_terminus_by_a_link_stops_at_the_station(
    graph: Graph,
) -> None:
    """Un tren de Madrid a Murcia que para en Alicante entra en la estación y vuelve a salir por
    el enlace de Monforte del Cid: pasa dos veces por el tramo de Monforte del Cid a Alicante y
    sus tramos se bifurcan en Monforte del Cid. Su recorrido se toma sin el enlace, como antes de
    cargarlo: hasta Alicante por un lado y, por el otro, desde la bifurcación Vinalopó."""
    link = f"{LINK}:monforte-del-cid-av:bif-vinalopo"
    to_alicante = [
        f"{LAV_ALICANTE}:villena-av:bif-murcia",
        f"{LAV_ALICANTE}:bif-murcia:monforte-del-cid-av",
        f"{LAV_ALICANTE}:monforte-del-cid-av:alicante-terminal",
    ]
    to_murcia = [
        f"{LAV_MURCIA}:bif-vinalopo:elche-av",
        f"{LAV_MURCIA}:elche-av:san-isidro-albatera-catral-av",
    ]
    train = [*to_alicante, link, *to_murcia]
    start, path = corridor(graph, train, to_alicante[0])
    assert (start, [e.id for e in path]) == ("villena-av", to_alicante)
    start, path = corridor(graph, train, to_murcia[1])
    assert (start, [e.id for e in path]) == ("bif-vinalopo", to_murcia)
    # el propio enlace no tiene un trecho sin bifurcaciones: se queda en su tramo
    start, path = corridor(graph, train, link)
    assert (start, [e.id for e in path]) == ("monforte-del-cid-av", [link])
    # un Avant de Alicante a Murcia no se bifurca: su recorrido va entero por el enlace
    avant = [to_alicante[2], link, *to_murcia]
    start, path = corridor(graph, avant, link)
    assert (start, [e.id for e in path]) == ("alicante-terminal", avant)


@pytest.mark.parametrize(
    ("first", "spurs", "last"),
    [
        (
            "lav-valladolid-leon:aguja-cambiador-vilecha:bif-estadio-municipal",
            ["lav-valladolid-leon:bif-estadio-municipal:leon"],
            "enlace-cambiador-clasificacion:bif-estadio-municipal:cambiador-clasificacion",
        ),
        (
            "palencia-leon:bif-rio-bernesga:bif-quintana",
            [
                "palencia-leon:bif-quintana:bif-clasificacion",
                "palencia-leon:bif-clasificacion:entrada-leon",
                "palencia-leon:entrada-leon:leon",
            ],
            "enlace-quintana-raneros:bif-quintana:rio-bernesga",
        ),
        (
            "venta-de-banos-palencia:venta-de-banos:aguja-villalobon",
            [
                "venta-de-banos-palencia:aguja-villalobon:palencia-arroyo-de-villalobon",
                "venta-de-banos-palencia:palencia-arroyo-de-villalobon:palencia",
            ],
            "ramal-magaz:aguja-villalobon:bif-villamuriel-de-cerrato",
        ),
    ],
)
def test_el_cambio_de_sentido_conserva_los_dos_brazos_y_la_visita_a_la_estacion(
    graph: Graph, first: str, spurs: list[str], last: str
) -> None:
    sections = {first, *spurs, last}
    target = [first, *spurs, *reversed(spurs), last]
    for through in sections:
        _, path = corridor(graph, sections, through, return_segments=frozenset(spurs))
        assert [e.id for e in path] in (target, target[::-1])
        # Con un regreso sin acreditar no se asigna la inversión al viaje.
        for missing in spurs:
            _, partial = corridor(
                graph, sections, through, return_segments=frozenset(spurs) - {missing}
            )
            assert len(partial) < len(target)


def test_el_regreso_por_la_via_iberica_de_alicante_conserva_el_recorrido(
    graph: Graph, monkeypatch: pytest.MonkeyPatch
) -> None:
    entrada = "valencia-xativa-alicante:universidad-de-alicante:aguja-alicante-iberica"
    comun = "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal"
    salida = "alicante-elx-murcia:aguja-alicante-iberica:bif-alacant"
    tramos = frozenset((entrada, comun, salida))
    esperado = [entrada, comun, comun, salida]
    for tramo in tramos:
        _, pasos = corridor(graph, tramos, tramo, shared_returns=frozenset([comun]))
        assert [p.id for p in pasos] in (esperado, esperado[::-1])
        _, sin_regreso = corridor(graph, tramos, tramo)
        assert [p.id for p in sin_regreso] == [tramo]

    # Si otra entrada pudiera compartir estas vías, la bifurcación quedaría sin resolver.
    grupos = graph.nodes["alicante-terminal"].track_groups
    for grupo in ("", "estandar iberico"):
        monkeypatch.setitem(grupos, "lav-albacete-alicante", grupo)
        _, pasos = corridor(graph, tramos, comun, shared_returns=frozenset([comun]))
        assert [p.id for p in pasos] == [comun]


def test_shared_return_at_huesca_does_not_break_the_journey_at_the_junction(graph: Graph) -> None:
    first = "lav-zaragoza-huesca:tardienta:bif-hoya-de-huesca"
    shared = "lav-zaragoza-huesca:bif-hoya-de-huesca:huesca"
    last = "canfranc-huesca:aguja-hoya-de-huesca:bif-hoya-de-huesca"
    sections = frozenset((first, shared, last))
    for through in sections:
        # Sin un segundo paso acreditado se mantiene el criterio prudente para una bifurcación.
        assert [e.id for e in corridor(graph, sections, through)[1]] == [through]
        start, edges = corridor(graph, sections, through, shared_returns=frozenset([shared]))
        assert start == "tardienta"
        assert [e.id for e in edges] == [first, shared, shared, last]
    services = [
        ServicePath("con-regreso", "renfe", sections, frozenset([shared])),
        ServicePath("sin-regreso", "renfe", sections),
    ]
    segment = _of(segment_alternatives(graph, services), shared)
    assert segment.trains == 2
    assert {frozenset([g.from_node_id, g.to_node_id]) for g in segment.groups} == {
        frozenset(["tardienta", "aguja-hoya-de-huesca"]),
        frozenset(["bif-hoya-de-huesca", "huesca"]),
    }


def test_corridor_falls_back_to_the_segment_when_the_stretch_branches(graph: Graph) -> None:
    # tres tramos que salen de Córdoba no forman un camino
    branching = [ADAMUZ_CORDOBA, CORDOBA_BIF_MALAGA, f"{CONV}:rabanales:cordoba"]
    start, path = corridor(graph, branching, ADAMUZ_CORDOBA)
    assert (start, [e.id for e in path]) == ("adamuz", [ADAMUZ_CORDOBA])
    with pytest.raises(ValueError):
        corridor(graph, branching, "no-existe")


def test_route_along_measures_a_known_way_like_find_routes(graph: Graph) -> None:
    for found in find_routes(graph, MADRID, CORDOBA):
        assert route_along(graph, MADRID, found.segment_ids) == found
    with pytest.raises(ScenarioError):
        route_along(graph, CORDOBA, [f"{LAV}:urda:ciudad-real"])
    with pytest.raises(ScenarioError):
        route_along(graph, MADRID, [])


def test_a_way_round_of_more_than_twice_the_journey_is_not_another_way(graph: Graph) -> None:
    """El tope del comparador y de los rodeos de un cierre vale también aquí, medido contra el
    recorrido del propio tren: con la red en anillo siempre existe la vuelta entera."""
    # de Madrid a Córdoba, 343,6 km por la alta velocidad y 440,7 por la convencional: cuenta
    own, other = find_routes(graph, MADRID, CORDOBA, max_changes=0)
    assert other_way(own, [other], DEFAULT_MAX_RATIO) is other
    assert other_way(own, [other], 1.2) is None and other_way(own, [other], None) is other
    assert other_way(own, [], DEFAULT_MAX_RATIO) is None
    # un tren que solo recorre Urda – Ciudad Real: el rodeo por Manzanares pasa del doble
    short = route_along(graph, "urda", [f"{LAV}:urda:ciudad-real"])
    round_about = find_routes(
        graph, "urda", "ciudad-real", Scenario(closures=[short.segment_ids[0]]), max_ratio=None
    )
    assert round_about and round_about[0].length_km > 2 * short.length_km
    assert other_way(short, round_about, DEFAULT_MAX_RATIO) is None
    assert other_way(short, round_about, None) is round_about[0]


def test_snapshot_alternatives_add_up_with_the_counts_of_each_line(
    lines: list[LineSummary],
) -> None:
    """La instantánea, sea cual sea su día de referencia: lo que no depende del horario cargado.

    El día de referencia se mueve con cada fichero de horarios nuevo, y con él los trenes de cada
    tramo. Los recuentos se comprueban con los ficheros fijos de ``conftest.py``, en
    ``test_integration_db.py``, con :func:`assert_alternatives_of_13_november_2026`.
    """
    exported = AlternativesOut.model_validate(_read("alternatives.json"))
    assert exported.scope_note == SCOPE_NOTE and "líneas que Oniel tiene cargadas" in SCOPE_NOTE
    assert exported.line_ids == [
        LAV,
        CONV,
        MZCR,
        JAEN,
        LBMG,
        ALBACETE,
        LAV_MALAGA,
        LAV_GRANADA,
        BCN,
        LAV_VALENCIA,
        "baipas-zaragoza",
        "baipas-lleida",
        LAV_ALICANTE,
        LAV_MURCIA,
        MEDITERRANEO,
        LINK,
        LAV_VALLADOLID,
        MADRID_PLASENCIA,
        LAV_BADAJOZ,
        RAMAL_MERIDA,
        MONFRAGUE_CACERES,
        LAV_LEON,
        LAV_OURENSE,
        LAV_BURGOS,
        LEON_GIJON,
        BURGOS_VITORIA,
        LAV_SANTIAGO,
        EJE_ATLANTICO,
        SEVILLA_CADIZ,
        LAV_FIGUERES,
        "lav-la-sagra-toledo",
        "lav-zaragoza-huesca",
        "barcelona-girona-portbou",
        "tarragona-barcelona",
        "valencia-xativa-alicante",
        "madrid-avila-valladolid",
        "palencia-santander",
        "zaragoza-castejon-logrono",
        "castejon-pamplona",
        "miranda-bilbao",
        "sevilla-huelva",
        "enlace-soto-de-cerrato",
        "enlace-aljucen-la-garrovilla",
        "enlace-atocha-chamartin",
        "vitoria-irun",
        "variante-olloniego",
        "enlace-la-encina-caudete",
        "enlace-principe-pio-pinar",
        "avila-salamanca",
        "medina-del-campo-salamanca",
        "enlace-medina-av-salamanca",
        "logrono-miranda",
        "enlace-el-chaparral-arroyo-de-la-herrera",
        "enlace-gobantes-bobadilla",
        "enlace-conxo",
        "pamplona-altsasu",
        "enlace-altsasu-vitoria",
        "llers-frontera-pertus",
        "tortosa-l-aldea",
        "salou-tarragona",
        "portbou-iberico",
        "portbou-estandar",
        "lleida-la-pobla",
        "badajoz-elvas",
        "enlace-blancales-yeles",
        "barcelona-sants-franca",
        "sant-vicenc-vilafranca",
        "hospitalet-sants",
        "enlace-perales-del-rio",
        "enlace-jesus-joaquin-sorolla",
        "lleida-valls-sant-vicenc",
        "la-plana-reus",
        "reus-bif-vila-seca",
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
        "enlace-cambiador-zaragoza",
        "canfranc-huesca",
        "zaragoza-teruel-sagunt",
        "enlace-pasillo-verde",
        "villalba-segovia",
        "villallana-ujo",
        "guadalajara-casetas",
        "madrid-guadalajara",
        "torralba-soria",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "ramal-magaz",
        "palencia-leon",
        "enlace-cambiador-villamuriel",
        "enlace-cambiador-burgos",
        "enlace-cambiador-vilecha",
        "enlace-cambiador-clasificacion",
        "enlace-quintana-raneros",
        "villabona-aviles",
        "astorga-ponferrada",
        "ponferrada-monforte",
        "monforte-ourense",
        "monforte-lugo-coruna",
        "betanzos-ferrol",
        "ourense-vigo-guixar",
        "guillarei-tui",
        "enlace-guillarei",
        "angueira-vilagarcia",
        "faxil-san-amaro",
        "arcade-redondela",
        "conv-ourense-santiago",
        "medina-zamora-sanabria",
        "caceres-valencia-de-alcantara",
        "merida-zafra-los-rosales",
        "zafra-huelva",
        "cordoba-sevilla-convencional",
        "ciudad-real-puertollano-merida",
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
        "ferrol-ribadeo",
        "ribadeo-pravia",
        "pravia-trubia",
        "oviedo-trubia",
        "oviedo-llanes-santander",
        "santander-bilbao-concordia",
        "asuncion-aranguren",
        "xativa-alcoi",
        "bobadilla-ronda-algeciras",
        "antequera-av-las-maravillas",
        "enlace-cambiador-antequera",
        "moreda-guadix-almeria",
        "enlace-moreda",
        "murcia-cartagena",
        "alicante-elx-murcia",
        "chinchilla-murcia",
        "rampa-pajares",
        "la-isla-san-nicolas",
        "enlace-bif-la-isla",
        "enlace-montijo-este",
        "enlace-montijo-oeste",
        "enlace-cambiador-majarabique",
        "enlace-tunel-sol",
        "enlace-cambiador-plasencia-de-jalon",
        "enlace-espeluy",
        "bilbao-pasaia",
        "pasaia-frontera-bidasoa",
        "enlace-grisen",
        "enlace-san-jeronimo",
    ]
    coverage = _read("coverage.json")
    assert str(exported.date) == coverage["reference_date"]
    assert exported.missing_operator_ids == []
    assert not coverage.get("unavailable_datasets")
    assert any(s.by_operator.get("ouigo", 0) > 0 for s in exported.segments)
    # los trenes de cada tramo son los mismos pasos que cuenta su línea, por operador
    counts: dict[str, int] = {}
    segmentos: set[str] = set()
    by_operator: dict[str, dict[str, int]] = {}
    for line in lines:
        detail = _read(f"lines/{line.id}.json")
        assert detail["date"] == str(exported.date)
        segmentos.update(s["id"] for s in detail["segments"])
        counts |= detail["counts"]
        by_operator |= detail["counts_by_operator"]
    assert {s.segment_id for s in exported.segments} == segmentos - set(STATION_CLOSURES)
    for s in exported.segments:
        assert s.trains == counts.get(s.segment_id, 0) == sum(g.trains for g in s.groups)
        assert s.by_operator == by_operator.get(s.segment_id, {})
        assert s.with_alternative + s.without_alternative == s.trains
    if str(exported.date) in {"2026-12-18", "2026-12-21", "2027-01-15"}:
        en_obras = str(exported.date) in {"2026-12-18", "2026-12-21"}
        curve = _of(exported.segments, "enlace-blancales-yeles:bif-blancales:bif-yeles")
        assert curve.trains == curve.with_alternative == 2
        assert curve.by_operator == {"renfe": 2}
        perales = _of(exported.segments, "enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes")
        assert perales.trains == perales.with_alternative == 8
        if not en_obras:
            # Se cruza dos veces la bifurcación Jesús, pero es un solo tren por tramo.
            acceso = _of(exported.segments, f"{LAV_VALENCIA}:bif-jesus:valencia-joaquin-sorolla")
            assert acceso.trains == acceso.without_alternative == 58
            enlace = [
                s
                for s in exported.segments
                if s.segment_id.startswith("enlace-jesus-joaquin-sorolla:")
            ]
            assert [(s.trains, s.without_alternative, s.by_operator) for s in enlace] == [
                (4, 4, {"renfe": 4})
            ] * 2
            nord = _of(
                exported.segments,
                f"{MEDITERRANEO}:valencia-estacio-del-nord:bif-joaquin-sorolla-uic",
            )
            comun = _of(
                exported.segments,
                f"{MEDITERRANEO}:bif-joaquin-sorolla-uic:valencia-la-font-de-sant-lluis",
            )
            assert (nord.trains, comun.trains) == (48, 52)
        assert perales.by_operator == {"renfe": 8}
        # El 18096 entra en Tortosa antes de seguir a Barcelona. No se le ofrece un
        # recorrido de València a Sant Vicenç que se salte la inversión de marcha.
        costa = [s for s in exported.segments if s.segment_id.startswith("tarragona-barcelona:")]
        if en_obras:
            assert [s.trains for s in costa] == [20, 71, 71, 75, 75, 75, 0, 0]
            # El interior cierra un anillo. El 18096 que invierte en Tortosa sigue sin rodeo.
            assert [s.with_alternative for s in costa] == [1, 52, 68, 66, 66, 66, 0, 0]
        else:
            assert [s.trains for s in costa] == [21, 62, 62, 66, 66, 66, 74, 74]
            assert [s.with_alternative for s in costa] == [17, 58, 58, 62, 62, 62, 70, 70]
        interior = [
            s for s in exported.segments if s.segment_id.startswith("sant-vicenc-vilafranca:")
        ]
        expected_interior = (8, 7) if en_obras else (0, 0)
        assert [(s.trains, s.with_alternative) for s in interior] == [expected_interior] * 6
        acceso = _of(
            exported.segments, "hospitalet-sants:l-hospitalet-de-llobregat:barcelona-sants"
        )
        # La 276 se acredita por fecha y sentido durante el desvío de Castelldefels.
        # El 18093 se suma el lunes 21 a los cuatro números ya vistos el viernes 18.
        pasos, con_otro_camino = {
            "2026-12-18": (4, 3),
            "2026-12-21": (5, 4),
            "2027-01-15": (0, 0),
        }[str(exported.date)]
        assert acceso.trains == pasos
        assert acceso.by_operator == ({"renfe": pasos} if pasos else {})
        assert acceso.with_alternative == con_otro_camino
        assert acceso.without_alternative == pasos - con_otro_camino
        for prefix, expected in (
            ("tortosa-l-aldea:", [29, 29] if en_obras else [28, 28]),
            ("salou-tarragona:", [6]),
            ("portbou-iberico:", [12]),
            # El día 18 queda un autobús. El lunes 21 circulan los catorce TER.
            ("portbou-estandar:", [13] if str(exported.date) == "2026-12-18" else [14]),
            ("lleida-la-pobla:", [10] * 18),
            ("badajoz-elvas:", [4]),
        ):
            rama = [s for s in exported.segments if s.segment_id.startswith(prefix)]
            assert [s.without_alternative for s in rama] == expected
            assert all(s.with_alternative == 0 for s in rama)
    pertus = [s for s in exported.segments if s.segment_id.startswith("llers-frontera-pertus:")]
    assert len(pertus) == 2
    for segment in pertus:
        assert segment.trains == segment.without_alternative == 8
        assert segment.by_operator == {"renfe": 4, "sncf": 4}


def assert_alternatives_of_13_november_2026(exported: AlternativesOut) -> None:
    """Qué tramos dejan a sus trenes sin otro camino, con los trenes del 13 de noviembre de 2026.

    Son los de los ficheros fijos de ``conftest.py``: no cambian cuando se carga un horario nuevo.
    """
    # El ramal de Jaén sigue en la red. Los autobuses no cuentan como trenes sin desvío.
    # Un camino de más del doble que el recorrido del tren no cuenta como otro camino. «Sin otro
    # camino» es el tramo en el que ningún tren lo tiene (`none`); en otros se queda sin él solo
    # una parte de los trenes, los de recorrido corto
    without = {
        s.segment_id: s.without_alternative for s in exported.segments if s.without_alternative
    }
    none = {k: n for k, n in without.items() if n == _of(exported.segments, k).trains}
    burgos = {k: n for k, n in none.items() if k.startswith(f"{LAV_BURGOS}:")}
    assert burgos == {}
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith(f"{LAV_BURGOS}:")
    ] == [(18, 0)] + [(20, 0)] * 3
    # Haro y Pamplona cierran dos anillos desde el Ebro.
    # Los dos ramales de Tarragona tienen una sola salida.
    # En Glòries los dos tramos del ramal de Estació de França quedan sin desvío.
    # Un único acceso a Joaquín Sorolla. El enlace de Jesús es de vía única
    # y los AVE que pasan por allí paran en la terminal antes o después.
    # Los dos haces de Delicias no comunican por Portillo. El acceso desde
    # la vía de Casetas sí admite trenes que pasan por el cambiador.
    # La línea convencional ofrece otro camino entre Valladolid y Burgos.
    # En los ramales de Palencia el rodeo depende de la parada anterior y de la siguiente.
    # Los cuatro tramos entre Villabona y Avilés carecen de desvío.
    # El recorrido por Monforte comunica la 800 con el eje de Zamora en Ourense.
    # El enlace por Lugo da otra salida a siete tramos de Ourense y A Coruña.
    # Los diez tramos de la 804 son imprescindibles y la aguja subdivide la 800.
    # Cesantes une el eje con el Miño. El acceso común a Redondela se cuenta una vez.
    # Tres tramos hasta O Carballiño sin desvío para los cuatro regionales cortos.
    # La línea del interior da una alternativa más entre Coto da Torre y A Grandeira.
    # Los dos regionales de Puebla recorren quince tramos propios y uno de ancho mixto.
    # Solo en ese último comparten vía con trenes que sí disponen de desvío.
    # La 502 añade cuatro tramos sin otro camino para los dos regionales.
    # La 400 completa un circuito por la 516 y la 512. El rodeo por Huelva
    # exige llegar a la estación antes de invertir la marcha.
    # Por Puertollano se abre una segunda salida de Extremadura hacia Madrid.
    # En Osuna terminan los 13051 y 13052. En Antequera-Santa Ana las vías
    # de ancho ibérico y las de alta velocidad están separadas.
    # La salida por El Chorro da otro camino físico a los doce Sevilla–Málaga.
    # En el cálculo topológico no se exige compatibilidad de ancho o de tracción.
    # Ferrol y Oviedo son los extremos del viaje. El comparador permite salir de
    # una cabecera por otro ancho. El camino por León mide menos del doble.
    # Los cuatro regionales de Ribadeo siguen sin rodeo. Pasar de un ancho al
    # otro en una estación intermedia sigue estando prohibido.
    # El rodeo de Oviedo a Santander por Palencia supera el doble del recorrido.
    # A Bilbao La Concordia solo se llega por Aranguren. A partir de ese
    # enlace también pasan los dos regionales de la línea de León.
    # En Mataporquera un regional de vía estrecha no puede desviarse al
    # corredor de ancho ibérico de Palencia a Santander.
    # El paso de El Chorro a la alta velocidad por el cambiador de Antequera
    # permite evitar el enlace de Gobantes. No implica que circule un tren por ese rodeo.
    gobantes = _of(exported.segments, "enlace-gobantes-bobadilla:bif-gobantes:bif-bobadilla")
    assert (gobantes.trains, gobantes.without_alternative) == (6, 0)
    # La 410 solo tiene un acceso a Guadix. Desde Madrid, el rodeo por
    # Linares-Baeza evita la curva de Moreda, pero desde Granada es demasiado largo.
    curva = _of(exported.segments, "enlace-moreda:bif-almeria:bif-granada")
    assert (curva.trains, curva.without_alternative) == (10, 8)
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("moreda-guadix-almeria:")
    ] == [(0, 0), *([(10, 10)] * 7), (0, 0)]
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("murcia-cartagena:")
    ] == [(20, 20)] * 4
    # La entrada occidental desde Cieza permite rodear el último tramo de la 354.
    # Los tres tramos de la variante de Pajares tienen otro camino por Busdongo.
    # Tanto en El Padrún como en Villallana hay dos accesos comunes y dos trazados alternativos.
    # Íllora divide un tramo en el que solo parte de los trenes tienen otra ruta.
    # Los dos tramos de Sol sustituyen a los tres de Recoletos en este recuento.
    # El 02384 no para en Sevilla y puede rodear por Extremadura los diez tramos hasta La Palma.
    assert (len(none), len(without)) == (331, 800)
    cieza = [s for s in exported.segments if s.segment_id.startswith("chinchilla-murcia:")]
    assert [(s.trains, s.without_alternative) for s in cieza] == [(0, 0)] * 8
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("bobadilla-ronda-algeciras:")
    ] == [(0, 0)] * 15
    for acceso, n in [("antequera-av-las-maravillas", 4), ("enlace-cambiador-antequera", 2)]:
        assert [
            (s.trains, s.without_alternative)
            for s in exported.segments
            if s.segment_id.startswith(acceso + ":")
        ] == [(0, 0)] * n
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("xativa-alcoi:")
    ] == [(0, 0)] * 11
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("asuncion-aranguren:")
    ] == [(2, 2)] * 50
    assert (
        sorted(
            (s.trains, s.without_alternative)
            for s in exported.segments
            if s.segment_id.startswith("santander-bilbao-concordia:")
        )
        == [(6, 6)] * 25 + [(8, 8)] * 13
    )
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith(("ribadeo-pravia:", "pravia-trubia:", "oviedo-trubia:"))
    ] == [(4, 0)] * 53
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("ferrol-ribadeo:")
    ] == [(8, 4)] * 51
    comun = _of(exported.segments, "oviedo-trubia:aguja-trubia:trubia")
    # El comparador agrupa ambos sentidos entre el mismo par de cabeceras.
    assert len(comun.groups) == 1
    grupo = comun.groups[0]
    assert {grupo.from_name, grupo.to_name} == {"Ferrol", "Oviedo"}
    assert (grupo.trains, grupo.by_operator, grupo.length_km) == (4, {"renfe": 4}, 309.3)
    for g in comun.groups:
        assert g.alternative is not None
        assert {"leon-oviedo-gijon", "betanzos-ferrol"} <= set(g.alternative.line_ids)
        assert "oviedo-trubia" not in g.alternative.line_ids
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("bobadilla-el-chorro-malaga:")
    ] == [(12, 0)] * 6
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("utrera-osuna-bobadilla:")
    ] == [(14, 2)] * 5 + [(12, 0)] * 10
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith("ciudad-real-puertollano-merida:")
    ] == [(4, 0)] * 12 + [(6, 2)] * 4 + [(8, 4)] * 6
    # La convencional ofrece un camino físico desde Calatayud, con el corte
    # del Jalón documentado. Los autobuses no son circulaciones por esa vía.
    jalon = [s for s in exported.segments if s.segment_id.startswith("guadalajara-casetas:")]
    assert len(jalon) == 35
    por_grisen = "guadalajara-casetas:aguja-plasencia-de-jalon:grisen"
    assert all(
        s.trains == s.without_alternative == 0 and not s.groups
        for s in jalon
        if s.segment_id != por_grisen
    )
    # De la aguja a Cabañas, los mismos trenes que cambian de ancho.
    for tramo_id in (por_grisen, "enlace-grisen:grisen:cabanas-de-ebro"):
        recorrido = _of(exported.segments, tramo_id)
        assert (recorrido.trains, recorrido.without_alternative) == (12, 0)
    plasencia = [
        s
        for s in exported.segments
        if s.segment_id.startswith("enlace-cambiador-plasencia-de-jalon:")
    ]
    assert [(s.trains, s.without_alternative) for s in plasencia] == [(12, 0)] * 3
    moncasi = _of(exported.segments, f"{BCN}:bif-moncasi:bif-cambiador-zaragoza")
    calatayud = next(g for g in moncasi.groups if g.from_node_id == "calatayud")
    assert (calatayud.trains, calatayud.to_node_id) == (8, "zaragoza-delicias")
    assert calatayud.alternative is not None
    assert calatayud.alternative.line_ids == [
        BCN,
        "guadalajara-casetas",
        "zaragoza-castejon-logrono",
    ]
    # El 17121 empieza en Cercedilla y no baja a Villalba.
    segovia = [s for s in exported.segments if s.segment_id.startswith("villalba-segovia:")]
    assert [(s.trains, s.without_alternative) for s in segovia] == [(7, 7)] * 5 + [(8, 8)] * 9
    # Desde Ávila los dos trenes pueden llegar a Chamartín por Ramón y Cajal.
    pasillo = [s for s in exported.segments if s.segment_id.startswith("enlace-pasillo-verde:")]
    assert len(pasillo) == 3
    for seccion in pasillo:
        assert (seccion.trains, seccion.with_alternative) == (2, 2)
        assert len(seccion.groups) == 1
        desvio = seccion.groups[0].alternative
        assert desvio is not None
        assert desvio.line_ids == ["madrid-avila-valladolid"]
    recoletos = [
        s for s in exported.segments if s.segment_id.startswith("enlace-atocha-chamartin:")
    ]
    sol = [s for s in exported.segments if s.segment_id.startswith("enlace-tunel-sol:")]
    # De los 42 servicios del 13 de noviembre, 13 paran en Recoletos y 29 van por Sol.
    # En los ocho que invierten en Mérida la bifurcación de Aljucén limita el
    # recorrido que admite este cálculo al propio tramo de cada lado del túnel.
    assert [(s.trains, s.without_alternative) for s in recoletos] == [(13, 0)] * 3
    assert [(s.trains, s.without_alternative) for s in sol] == [(29, 8)] * 2
    # La sección final desde B7801 es compartida y pertenece a la 070.
    canfranc = [s for s in exported.segments if s.segment_id.startswith("canfranc-huesca:")]
    assert len(canfranc) == 16
    assert all(s.trains == s.without_alternative == 4 for s in canfranc)
    for leg in canfranc:
        assert len(leg.groups) == 1
        group = leg.groups[0]
        assert (group.from_node_id, group.to_node_id, group.length_km) == (
            "zaragoza-delicias",
            "canfranc",
            225.8,
        )
    # El cambio de ancho se produce fuera de los andenes de Delicias.
    for segment_id, expected in {
        "lav-madrid-barcelona:bif-moncasi:bif-cambiador-zaragoza": (56, 0),
        "lav-madrid-barcelona:bif-cambiador-zaragoza:zaragoza-delicias": (63, 0),
        "zaragoza-castejon-logrono:zaragoza-delicias:aguja-cim-zaragoza": (24, 18),
        "zaragoza-castejon-logrono:aguja-cim-zaragoza:utebo": (31, 25),
        "enlace-cambiador-zaragoza:bif-cambiador-zaragoza:cambiador-zaragoza-delicias": (7, 0),
        "enlace-cambiador-zaragoza:cambiador-zaragoza-delicias:aguja-cim-zaragoza": (7, 0),
    }.items():
        segment = _of(exported.segments, segment_id)
        assert (segment.trains, segment.without_alternative) == expected
    for section in (
        "enlace-espeluy:bif-espeluy-linares:bif-espeluy-jaen",
        f"{JAEN}:bif-espeluy-estacion:bif-espeluy-jaen",
        f"{JAEN}:bif-espeluy-jaen:mengibar-artichuela",
        f"{JAEN}:mengibar-artichuela:jaen",
        f"{LBMG}:linares-baeza:jodar-ubeda",
        f"{LBMG}:jodar-ubeda:cabra-del-santo-cristo",
        f"{LBMG}:cabra-del-santo-cristo:moreda",
    ):
        assert _of(exported.segments, section).trains == 0
    assert none["portbou-iberico:portbou:frontera-portbou-iberico"] == 12
    assert not any(k.startswith("badajoz-elvas:") for k in without)
    assert not any(k.startswith("lleida-la-pobla:") for k in without)
    assert not any(k.startswith("portbou-estandar:") for k in without)
    assert sum(k.startswith(("salou-tarragona:", "tortosa-l-aldea:")) for k in none) == 3
    # En la edición del 8 de noviembre, el día 13 solo pasan 09730, 09737 y 09742.
    assert {k: v for k, v in none.items() if k.startswith("llers-frontera-pertus:")} == {
        "llers-frontera-pertus:limite-seccion-internacional:boca-sur-pertus": 3,
        "llers-frontera-pertus:boca-sur-pertus:frontera-pertus": 3,
    }
    santa_ana_gobantes = _of(exported.segments, f"{LAV_MALAGA}:antequera-santa-ana:bif-gobantes")
    assert 0 < santa_ana_gobantes.without_alternative < santa_ana_gobantes.trains == 57
    # la de Barcelona a Figueres, de Girona al límite: a Figueres-Vilafant solo llega ella. De
    # Barcelona-Sants a Girona tiene otro camino, la convencional de Portbou
    figueres = {k: n for k, n in none.items() if k.startswith(f"{LAV_FIGUERES}:")}
    assert len(figueres) == 2
    # la de Barcelona a Portbou, de Girona a Portbou: a Figueres y a Portbou solo llega ella; 43
    # trenes hasta Flaçà, 42 hasta Figueres y 22 hasta Portbou
    portbou = {k: n for k, n in none.items() if k.startswith("barcelona-girona-portbou:")}
    assert len(portbou) == 12 and sorted(set(portbou.values())) == [22, 42, 43]
    # De Ourense a Santiago ya es posible dar la vuelta por Lugo y A Coruña.
    # Se conserva la otra salida por Conxo para los pasantes del Eje Atlántico.
    assert not any(k.startswith(f"{LAV_SANTIAGO}:") for k in none)
    eje = {k: n for k, n in none.items() if k.startswith(f"{EJE_ATLANTICO}:")}
    assert len(eje) == 2 and set(eje.values()) == {36}
    norte = [s for s in exported.segments if s.segment_id.startswith(f"{EJE_ATLANTICO}:")][:4]
    assert [(s.trains, s.without_alternative) for s in norte] == [(64, 32)] * 4
    assert _of(exported.segments, f"{EJE_ATLANTICO}:santiago:bif-rio-sar").with_alternative == 42
    cadiz = {k: n for k, n in none.items() if k.startswith(f"{SEVILLA_CADIZ}:")}
    # De los 48 hasta la bifurcación Utrera, doce pueden llegar por Córdoba.
    assert len(cadiz) == 11 and set(cadiz.values()) == {34}
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith(f"{SEVILLA_CADIZ}:")
    ] == [(48, 36)] * 5 + [(34, 34)] * 11
    assert [
        (s.trains, s.without_alternative)
        for s in exported.segments
        if s.segment_id.startswith(f"{LAV_MALAGA}:")
    ][-3:] == [(63, 12)] * 3  # Los seis Avant también pueden evitar Gobantes por El Chorro.
    ramales = {
        k: n
        for k, n in none.items()
        if k.startswith(("lav-la-sagra-toledo:", "lav-zaragoza-huesca:"))
    }
    assert ramales == {
        "lav-la-sagra-toledo:bif-la-sagra:toledo": 30,
        "lav-zaragoza-huesca:tardienta:bif-hoya-de-huesca": 16,
        "lav-zaragoza-huesca:bif-hoya-de-huesca:huesca": 16,
    }
    # El cambiador del Jalón permite seguir por Casetas y Miraflores.
    # El aviso de obras impide confundir ese cálculo con un tren en servicio.
    alta = _of(exported.segments, "lav-zaragoza-huesca:bif-huesca:tardienta")
    assert (alta.trains, alta.with_alternative, alta.without_alternative) == (4, 4, 0)
    (grupo,) = alta.groups
    assert grupo.alternative is not None
    assert grupo.alternative.length_km == 392.8
    assert grupo.alternative.extra_km == 2.1
    assert grupo.alternative.time_min is None
    assert grupo.alternative.line_ids == [
        "lav-madrid-barcelona",
        "guadalajara-casetas",
        "zaragoza-castejon-logrono",
        "zaragoza-delicias-miraflores",
        "miraflores-tardienta-lleida",
        "lav-zaragoza-huesca",
    ]
    regionales = [
        s for s in exported.segments if s.segment_id.startswith("miraflores-tardienta-lleida:")
    ]
    assert [(s.trains, s.without_alternative) for s in regionales] == [(18, 2)] * 8 + [
        (6, 2)
    ] * 5 + [(4, 0)] * 2
    for linea, esperados in (
        ("valladolid-burgos", [(52, 18)] + [(50, 16)] * 6 + [(5, 0)] + [(11, 0)] * 4),
        ("venta-de-banos-palencia", [(44, 15)] + [(53, 26)] * 2),
        ("ramal-magaz", [(15, 0), (6, 0)]),
        ("enlace-cambiador-villamuriel", [(9, 0)] * 4),
        ("enlace-cambiador-burgos", [(16, 2)] * 4),
        ("enlace-cambiador-vilecha", [(12, 0)] * 2),
        ("enlace-cambiador-clasificacion", [(8, 0)] * 2),
        ("enlace-quintana-raneros", [(13, 5)] * 3),
        ("villabona-aviles", [(2, 2)] * 4),
        ("astorga-ponferrada", [(13, 5)] * 13),
        ("ponferrada-monforte", [(8, 4)] * 15),
        ("monforte-ourense", [(18, 7)] * 7),
        (LAV_SANTIAGO, [(51, 5), (45, 0), (47, 1), (45, 1)]),
        ("conv-ourense-santiago", [(6, 4)] * 3 + [(2, 0)] * 4),
        ("medina-zamora-sanabria", [(2, 2)] * 15),
        ("caceres-valencia-de-alcantara", [(2, 2)] * 4),
        ("merida-zafra-los-rosales", [(6, 6)] * 7 + [(4, 4)] + [(2, 0)] * 9),
        ("zafra-huelva", [(2, 0)] * 3 + [(3, 1)] * 9),
        (
            "cordoba-sevilla-convencional",
            [(38, 24)] * 3
            + [(22, 8)] * 2
            + [(14, 0)] * 4
            + [(16, 0)] * 2
            # Cerrado el acceso por Los Naranjos, los 14 de Córdoba a Cádiz van por San Jerónimo
            # e invierten la marcha en Benacazón.
            + [(26, 2)],
        ),
        (
            "enlace-cambiador-majarabique",
            # Los dos de Huelva sin parada en Sevilla dejan el enlace en el desvío a San Jerónimo.
            [(12, 2)] * 2 + [(10, 2)],
        ),
        ("monforte-lugo-coruna", [(12, 6)] * 8 + [(4, 0)] * 11 + [(14, 10)] * 10),
        ("betanzos-ferrol", [(10, 10)] * 10),
        ("ourense-vigo-guixar", [(4, 1)] * 13 + [(0, 0)] * 5 + [(15, 15)] * 3),
        ("angueira-vilagarcia", [(20, 0)] * 5),
        ("faxil-san-amaro", [(2, 0)] * 2),
        ("arcade-redondela", [(15, 6)] * 6),
        ("guillarei-tui", [(0, 0)] * 3),
        ("enlace-guillarei", [(0, 0)]),
    ):
        assert [
            (s.trains, s.without_alternative)
            for s in exported.segments
            if s.segment_id.startswith(linea + ":")
        ] == esperados
    vitoria = [s for s in exported.segments if s.segment_id.startswith(f"{BURGOS_VITORIA}:")]
    assert [(s.trains, s.with_alternative) for s in vitoria] == (
        [(13, 13)] + [(29, 21)] * 3 + [(33, 25)] + [(31, 23)] * 4
    )
    for tramo in ("logrono:haro", "haro:aguja-haro-miranda"):
        assert _of(exported.segments, f"logrono-miranda:{tramo}").with_alternative == 4
    # De los 16, los de un sentido van por la vía del río Lena o por la variante de Olloniego:
    # en el túnel de Villallana quedan nueve y en la vía antigua del Padrún, siete.
    # Los regionales y los trenes de la variante se separan antes de La Robla
    # y vuelven a compartir la vía en Pola de Lena.
    gijon = [s for s in exported.segments if s.segment_id.startswith(f"{LEON_GIJON}:")]
    assert [(s.trains, s.without_alternative) for s in gijon] == (
        [(16, 16)]
        + [(14, 0)] * 3
        + [(16, 16), (9, 0)]
        + [(16, 16)] * 3
        + [(7, 0)]
        + [(16, 16)] * 3
        + [(14, 14)] * 2
    )
    assert _of(gijon, f"{LEON_GIJON}:la-robla-av:campomanes-av").with_alternative == 14
    rampa = [s for s in exported.segments if s.segment_id.startswith("rampa-pajares:")]
    assert [(s.trains, s.without_alternative) for s in rampa] == [(2, 0)] * 9
    # La 800 y la 810 cierran el recorrido por el norte entre Castilla y Galicia.
    ourense = [s for s in exported.segments if s.segment_id.startswith(f"{LAV_OURENSE}:")]
    assert [(s.trains, s.without_alternative) for s in ourense] == [(30, 0), (22, 0), (24, 2)] + [
        (22, 0)
    ] * 9
    # la de Palencia a Santander, entera: a Santander solo llega ella; los 13 trenes de ese día la
    # recorren de punta a punta
    santander = {k: n for k, n in none.items() if k.startswith("palencia-santander:")}
    assert len(santander) == 21 and set(santander.values()) == {13}
    pamplona = [s for s in exported.segments if s.segment_id.startswith("castejon-pamplona:")]
    # Los diez Intercity de Madrid tienen el recorrido completo desde que está el enlace de Grisén:
    # se compara el viaje entero y pueden llegar a Pamplona por Burgos y Altsasu.
    assert [(s.trains, s.with_alternative) for s in pamplona] == [(28, 23)] * 5
    altsasu = [s for s in exported.segments if s.segment_id.startswith("pamplona-altsasu:")]
    assert [(s.trains, s.with_alternative) for s in altsasu] == [(14, 14)] * 4 + [(2, 2)]
    sur = _of(exported.segments, "enlace-altsasu-vitoria:bif-km-231-5:bif-altsasu")
    assert (sur.trains, sur.with_alternative) == (12, 12)
    # la de Miranda de Ebro a Bilbao, entera: a Bilbao solo llega ella; los trenes de ese día la
    # recorren de punta a punta
    bilbao = {k: n for k, n in none.items() if k.startswith("miranda-bilbao:")}
    assert len(bilbao) == 3 and set(bilbao.values()) == {8}
    # Al separar los anchos, la entrada a Santa Justa desde la 400
    # y el acceso a San Jerónimo no admiten un desvío por la 010.
    huelva = {k: n for k, n in none.items() if k.startswith("sevilla-huelva:")}
    # Desde San Jerónimo, los directos de Madrid tienen otro camino por Extremadura.
    assert len(huelva) == 3
    assert huelva["sevilla-huelva:sevilla-santa-justa:bif-los-naranjos"] == 38
    assert huelva["sevilla-huelva:bif-los-naranjos:bif-san-jeronimo"] == 10
    irun = {k: n for k, n in none.items() if k.startswith("vitoria-irun:")}
    assert len(irun) == 15 and set(irun.values()) == {12, 17}
    extremadura_lines = (
        f"{MADRID_PLASENCIA}:",
        f"{LAV_BADAJOZ}:",
        f"{RAMAL_MERIDA}:",
        f"{MONFRAGUE_CACERES}:",
    )
    apart = (
        f"{LAV_LEON}:",
        "medina-zamora-sanabria:",
        "caceres-valencia-de-alcantara:",
        "merida-zafra-los-rosales:",
        "zafra-huelva:",
        "cordoba-sevilla-convencional:",
        "ciudad-real-puertollano-merida:",
        "utrera-osuna-bobadilla:",
        "bobadilla-el-chorro-malaga:",
        "ferrol-ribadeo:",
        "ribadeo-pravia:",
        "pravia-trubia:",
        "oviedo-trubia:",
        "oviedo-llanes-santander:",
        "santander-bilbao-concordia:",
        "asuncion-aranguren:",
        "xativa-alcoi:",
        "bobadilla-ronda-algeciras:",
        "antequera-av-las-maravillas:",
        "enlace-cambiador-antequera:",
        "moreda-guadix-almeria:",
        "enlace-moreda:",
        "murcia-cartagena:",
        "alicante-elx-murcia:",
        "chinchilla-murcia:",
        "rampa-pajares:",
        "variante-olloniego:",
        f"{LAV_OURENSE}:",
        f"{LAV_BURGOS}:",
        f"{LEON_GIJON}:",
        f"{BURGOS_VITORIA}:",
        f"{LAV_SANTIAGO}:",
        f"{EJE_ATLANTICO}:",
        f"{SEVILLA_CADIZ}:",
        f"{LAV_FIGUERES}:",
        "llers-frontera-pertus:",
        "tortosa-l-aldea:",
        "salou-tarragona:",
        "portbou-iberico:",
        "portbou-estandar:",
        "lav-la-sagra-toledo:",
        "lav-zaragoza-huesca:",
        "canfranc-huesca:",
        "barcelona-girona-portbou:",
        f"{BCN}:",
        f"{LAV_VALENCIA}:",
        f"{LAV_ALICANTE}:",
        f"{LAV_MURCIA}:",
        f"{MEDITERRANEO}:",
        f"{LAV_VALLADOLID}:",
        f"{LINK}:",
        "madrid-avila-valladolid:",
        "villalba-segovia:",
        "villallana-ujo:",
        "palencia-santander:",
        "zaragoza-castejon-logrono:",
        "castejon-pamplona:",
        "miranda-bilbao:",
        "sevilla-huelva:",
        "enlace-soto-de-cerrato:",
        "enlace-aljucen-la-garrovilla:",
        "vitoria-irun:",
        *extremadura_lines,
    )
    # El corredor de Pamplona da otro camino a las dos ofertas que usan Soto de Cerrato.
    soto = _of(exported.segments, "enlace-soto-de-cerrato:bif-soto-de-cerrato:aguja-soto-cerrato")
    assert (soto.trains, soto.with_alternative) == (2, 2)
    (galicia,) = soto.groups
    assert (galicia.from_node_id, galicia.to_node_id, galicia.length_km) == (
        "barcelona-sants",
        "vigo-urzaiz",
        1383.7,
    )
    garrovilla = _of(exported.segments, "enlace-aljucen-la-garrovilla:aljucen:bif-la-isla")
    assert (garrovilla.trains, garrovilla.without_alternative) == (16, 10)
    assert {k: n for k, n in none.items() if not k.startswith(apart)} == {
        "enlace-jesus-joaquin-sorolla:bif-jesus:cambio-tension-jesus": 4,
        "enlace-jesus-joaquin-sorolla:cambio-tension-jesus:bif-joaquin-sorolla-uic": 4,
        "barcelona-sants-franca:bif-arago:bif-glories-clot": 76,
        "barcelona-sants-franca:bif-glories-clot:barcelona-estacio-de-franca": 76,
        f"{CONV}:alcolea-de-cordoba:rabanales": 25,
        f"{CONV}:rabanales:cordoba": 44,
        "villabona-aviles:villabona-de-asturias:salida-villabona": 2,
        "villabona-aviles:salida-villabona:fin-curva-villabona": 2,
        "villabona-aviles:fin-curva-villabona:nubledo": 2,
        "villabona-aviles:nubledo:aviles": 2,
        "betanzos-ferrol:aguja-betanzos:betanzos-cidade": 10,
        "betanzos-ferrol:betanzos-cidade:mino": 10,
        "betanzos-ferrol:mino:perbes": 10,
        "betanzos-ferrol:perbes:pontedeume": 10,
        "betanzos-ferrol:pontedeume:cabanas": 10,
        "betanzos-ferrol:cabanas:franza": 10,
        "betanzos-ferrol:franza:barallobre": 10,
        "betanzos-ferrol:barallobre:perlio": 10,
        "betanzos-ferrol:perlio:neda": 10,
        "betanzos-ferrol:neda:ferrol": 10,
        "ourense-vigo-guixar:aguja-redondela:redondela": 15,
        "ourense-vigo-guixar:redondela:bif-chapela": 15,
        "ourense-vigo-guixar:bif-chapela:vigo-guixar": 15,
    }
    # El rodeo que antes terminaba en Pinar no lleva al origen real en Príncipe Pío.
    convencional = [
        s for s in exported.segments if s.segment_id.startswith("madrid-avila-valladolid:")
    ]
    assert len(convencional) == 26  # las dos partes de Ávila–Arévalo se consultan entre estaciones
    assert [(s.trains, s.without_alternative) for s in convencional[-6:]] == [
        (19, 0),
        # Con el recorrido hasta Puebla, los dos regionales tienen un rodeo por Campillo.
        *([(70, 49)] * 5),
    ]
    # De Chamartín a Pinar los doce pueden pasar por el Pasillo Verde.
    # Quedan nueve con un desvío compatible con los grupos de vías de Ciudad Real y cuatro de
    # León a Príncipe Pío, que pueden dar la vuelta por Burgos, Logroño y Grisén.
    assert [(s.trains, s.without_alternative) for s in convencional[:-6]] == (
        [(12, 0)] * 4 + [(43, 30)] * 4 + [(36, 23)] * 12
    )
    # desde que Albacete está unida a Madrid por dos caminos, el convencional por Alcázar de San
    # Juan y el de alta velocidad por Cuenca, cada uno es el otro camino del otro: los 13 trenes
    # de Alcázar de San Juan a Albacete, los 86 de la línea de Valencia hasta la bifurcación de
    # Albacete (84 en el primer tramo) y los 44 de esa bifurcación a Albacete tienen alternativa
    for segment_id in ALBACETE_SEGMENTS:
        assert _of(exported.segments, segment_id).trains == 13
    trunk = [s for s in exported.segments if s.segment_id.startswith(f"{LAV_VALENCIA}:")]
    # los dos primeros tramos son el túnel y el acceso desde Madrid-Chamartín: 74 trenes, los que
    # salen de Chamartín; los 10 que faltan hasta 84 entran por la bifurcación de Torrejón de
    # Velasco desde Madrid-Puerta de Atocha
    assert [s.trains for s in trunk[:10]] == [74, 74, 84] + [86] * 7
    # salvo para los 2 Avant de Albacete a Toledo, que cambian de sentido en Madrid-Puerta de
    # Atocha: sus tramos no forman un camino seguido y su recorrido se queda en cada tramo
    assert all(s.without_alternative == 2 for s in trunk[2:10])
    # La línea de Valencia a Camp de Tarragona cierra un anillo con la de Madrid a Valencia y la de
    # Madrid a Barcelona, pero dar la vuelta entera no cuenta: de la bifurcación de Albacete a
    # València solo tienen otro camino los 4 AVE de Madrid a Castelló; los de Madrid a València,
    # no. Y a Madrid-Chamartín no llega ninguna otra línea cargada: sus dos tramos, sin otro camino.
    # Desde que está cargada la línea de Madrid a Valladolid lo tienen también los 7 trenes de
    # Valencia a Valladolid: su recorrido es más largo (576 km) y la vuelta por Camp de Tarragona
    # y Madrid ya no pasa del doble
    valencia = [s for s in exported.segments if s.segment_id.startswith(f"{LAV_VALENCIA}:")]
    # Y desde que está cargada la línea de València a Alicante por Xàtiva lo tienen todos los que
    # vienen de Madrid, por Albacete, Alicante y Xàtiva (273 km más): solo se quedan sin él los 10
    # de Requena-Utiel a València
    assert [(s.trains, s.without_alternative) for s in valencia[10:]] == [
        (42, 0),
        (42, 0),
        (52, 10),
        (52, 10),
        (52, 52),
    ]
    # los dos tramos de Madrid-Chamartín a Torrejón de Velasco dejaron de estar sin otro camino
    # al cargarse el túnel de Atocha a Chamartín: sus trenes lo tienen por él y la convencional
    assert {s: n for s, n in none.items() if s.startswith(f"{LAV_VALENCIA}:")} == {
        f"{LAV_VALENCIA}:bif-jesus:valencia-joaquin-sorolla": 52,
    }
    assert [(s.trains, s.without_alternative) for s in valencia[:2]] == [(74, 0), (74, 0)]
    # y en la de Albacete a Alicante, los siete que van de Albacete a Alicante: 42 trenes hasta
    # la bifurcación de Murcia, 36 de allí a Monforte del Cid (los 6 de Madrid a Murcia que no
    # entran en Alicante ya han salido) y 56 de Monforte del Cid a Alicante, con los 20 Avant de
    # Alicante a Murcia. De la bifurcación a Albacete, 44, con otro camino salvo los 2 Avant de
    # Albacete a Toledo
    alicante = [s for s in exported.segments if s.segment_id.startswith(f"{LAV_ALICANTE}:")]
    assert [(s.trains, s.without_alternative) for s in alicante] == [
        (44, 2),
        (44, 2),
        (42, 0),
        (42, 0),
        (42, 0),
        (42, 0),
        (42, 0),
        (36, 0),
        (56, 0),
    ]
    # Alicante y Murcia están unidas por Elx y por Monforte. El cálculo busca caminos
    # entre estaciones. El cambio de ancho en una de ellas exigiría material compatible.
    elx = [s for s in exported.segments if s.segment_id.startswith("alicante-elx-murcia:")]
    assert [(s.trains, s.without_alternative) for s in elx] == [(6, 5)] * 9 + [(6, 0)] + [
        (6, 5)
    ] * 2
    assert elx[9].segment_id == "alicante-elx-murcia:orihuela-miguel-hernandez:beniel"
    murcia = [s for s in exported.segments if s.segment_id.startswith(f"{LAV_MURCIA}:")]
    # En la bifurcación se suman los veinte de Cartagena. En la aguja se incorpora el
    # 14123. Los otros cinco de Elx ya se contaron al pasar por el ramal de Cartagena.
    assert [(s.trains, s.without_alternative) for s in murcia] == [(6, 0)] + [(36, 10)] * 6 + [
        (56, 30),
        (57, 50),
    ]
    assert murcia[0].by_operator == {"ouigo": 2, "renfe": 4}
    assert all(s.by_operator == {"ouigo": 6, "renfe": 30} for s in murcia[1:-2])
    assert murcia[-2].by_operator == {"ouigo": 6, "renfe": 50}
    assert murcia[-1].by_operator == {"ouigo": 6, "renfe": 51}
    link = _of(exported.segments, f"{LINK}:monforte-del-cid-av:bif-vinalopo")
    assert (link.trains, link.without_alternative) == (30, 10)
    assert link.by_operator == {"ouigo": 4, "renfe": 26}
    # Cuatro trenes de la línea de Talavera ganan un rodeo por Ciudad Real.
    # Solo la entrada a Plasencia deja a todos sin desvío en esa línea.
    extremadura = {s: n for s, n in none.items() if s.startswith(extremadura_lines)}
    assert len(extremadura) == 1 + 5 + 0 + 4
    assert [s for s in extremadura if s.startswith(extremadura_lines[0])] == [
        f"{MADRID_PLASENCIA}:bif-el-chaparral:bif-san-esteban",
    ]
    assert {s: n for s, n in without.items() if s.startswith(extremadura_lines[0])} == {
        f"{MADRID_PLASENCIA}:bif-planetario:leganes": 30,
        f"{MADRID_PLASENCIA}:leganes:fuenlabrada": 30,
        f"{MADRID_PLASENCIA}:fuenlabrada:humanes": 30,
        f"{MADRID_PLASENCIA}:humanes:illescas": 30,
        f"{MADRID_PLASENCIA}:illescas:torrijos": 20,
        f"{MADRID_PLASENCIA}:torrijos:montearagon": 20,
        f"{MADRID_PLASENCIA}:montearagon:talavera-de-la-reina": 20,
        f"{MADRID_PLASENCIA}:talavera-de-la-reina:oropesa-de-toledo": 16,
        f"{MADRID_PLASENCIA}:oropesa-de-toledo:navalmoral-de-la-mata": 16,
        f"{MADRID_PLASENCIA}:navalmoral-de-la-mata:casatejada": 16,
        f"{MADRID_PLASENCIA}:casatejada:monfrague": 16,
        f"{MADRID_PLASENCIA}:monfrague:bif-el-chaparral": 12,
        # los 12 que entran en Plasencia: la vuelta por Cañaveral y la línea nueva mide mucho
        # más del doble que los 2,6 km de este tramo, que es todo su recorrido por esta línea
        # desde la bifurcación
        f"{MADRID_PLASENCIA}:bif-el-chaparral:bif-san-esteban": 12,
    }
    lav_badajoz = {s: n for s, n in extremadura.items() if s.startswith(extremadura_lines[1])}
    assert lav_badajoz.pop(f"{LAV_BADAJOZ}:plasencia:bif-san-esteban") == 14
    caceres = _of(exported.segments, f"{LAV_BADAJOZ}:bif-casa-de-la-torre:caceres")
    assert (caceres.trains, caceres.without_alternative) == (20 + 2, 18)
    # En los tres tramos hasta Granja-Las Encinas y en el común de entrada a
    # Badajoz ninguno de los 24 tiene otro camino. Entre medias se separan.
    assert len(lav_badajoz) == 4 and set(lav_badajoz.values()) == {24}
    assert f"{LAV_BADAJOZ}:caceres:bif-la-aldihuela" in lav_badajoz
    assert f"{LAV_BADAJOZ}:bif-san-nicolas:badajoz" in lav_badajoz
    for linea, cifras in [
        (LAV_BADAJOZ, [(8, 2), (17, 6), (12, 0), (19, 0), (24, 24)]),
        ("la-isla-san-nicolas", [(7, 0)] * 2 + [(12, 4)] * 3 + [(5, 0)] * 2),
        ("enlace-bif-la-isla", [(9, 8)]),
        ("enlace-montijo-este", [(5, 4)]),
        ("enlace-montijo-oeste", [(7, 4)]),
    ]:
        valores = [
            (s.trains, s.without_alternative)
            for s in exported.segments
            if s.segment_id.startswith(f"{linea}:")
        ]
        assert (valores[-5:] if linea == LAV_BADAJOZ else valores) == cifras
    granja = _of(exported.segments, f"{RAMAL_MERIDA}:bif-granja-las-encinas:aljucen")
    assert (granja.trains, granja.without_alternative) == (16, 6)
    aljucen = _of(exported.segments, f"{RAMAL_MERIDA}:aljucen:merida")
    assert (aljucen.trains, aljucen.without_alternative) == (24, 22)
    # entre Monfragüe y Cáceres hay dos caminos, la línea nueva y el trazado antiguo, y cada uno
    # es el otro camino del otro mientras no pase del doble del recorrido del tren. En el tramo
    # largo de la línea nueva ahora pueden rodear el cierre también por la 534.
    new_line = _of(exported.segments, f"{LAV_BADAJOZ}:arroyo-de-la-herrera:bif-el-palmeral")
    assert (new_line.trains, new_line.without_alternative) == (20, 0)
    # en los tramos cortos junto a las bifurcaciones solo lo tienen los trenes cuyo recorrido
    # sigue más allá: 8 de los 20 de Monfragüe a El Chaparral (los de Madrid que no entran en
    # Plasencia), 2 de los 12 de San Esteban a Arroyo de la Herrera y 10 de los 20 de El Palmeral
    # a Casa de la Torre. De esos 10, 4 son los de Madrid que entran en Mérida: su recorrido es
    # seguido de Arroyo de la Herrera a Mérida (133,5 km) desde que no cuentan además en la curva
    # de Granja-Las Encinas a Garrovilla-Las Vegas
    in_part = {
        "enlace-el-chaparral-arroyo-de-la-herrera:bif-el-chaparral:arroyo-de-la-herrera": (8, 4),
        f"{MADRID_PLASENCIA}:monfrague:bif-el-chaparral": (20, 12),
        f"{LAV_BADAJOZ}:bif-san-esteban:arroyo-de-la-herrera": (12, 10),
        f"{LAV_BADAJOZ}:bif-el-palmeral:bif-casa-de-la-torre": (20, 10),
    }
    for segment_id, expected in in_part.items():
        some = _of(exported.segments, segment_id)
        assert (some.trains, some.without_alternative) == expected
    # y los 2 regionales del trazado antiguo, que por él solo recorren 39,6 km entre Cañaveral y
    # Casa de la Torre, no lo tienen: la vuelta por la línea nueva mide más del doble
    assert {s: n for s, n in extremadura.items() if s.startswith(extremadura_lines[3])} == {
        f"{MONFRAGUE_CACERES}:monfrague:mirabel": 2,
        f"{MONFRAGUE_CACERES}:mirabel:casas-de-millan": 2,
        f"{MONFRAGUE_CACERES}:casas-de-millan:canaveral": 2,
        f"{MONFRAGUE_CACERES}:canaveral:bif-casa-de-la-torre": 2,
    }
    # La salida de Madrid por Planetario la comparten 39 trenes de la 400 y 34 hacia
    # Leganés y Fuenlabrada. En este tramo se quedan sin desvío 46 de los 73 trenes.
    shared = _of(exported.segments, f"{CONV}:madrid-puerta-de-atocha:bif-planetario")
    assert (shared.trains, shared.without_alternative) == (39 + 34, 46)
    # De la alta velocidad de Barcelona solo quedan los tres tramos de Camp de Tarragona a
    # Barcelona-Sants, fuera del anillo, con sus 108 trenes
    # En Valladolid no se cambia de ancho en los andenes. Con la convencional de León,
    # los 81 trenes que llegan desde la bifurcación Medina tienen otro camino físico.
    valladolid = [s for s in exported.segments if s.segment_id.startswith(f"{LAV_VALLADOLID}:")]
    assert [(s.trains, s.without_alternative) for s in valladolid] == [
        (122, 11),
        (122, 11),
        (111, 0),
        (111, 0),
        (81, 0),
    ]
    # y la de Valladolid a León, que la continúa: 51 trenes hasta la bifurcación Venta de Baños,
    # donde salen los 18 de Burgos; 35 de la bifurcación Cerrato a Palencia, con los 2 que llegan
    # de Burgos, y 26 de Palencia hasta la salida de Vilecha. Doce pasan a la
    # vía ibérica. A los catorce restantes se suman dos desde Clasificación.
    leon = [s for s in exported.segments if s.segment_id.startswith(f"{LAV_LEON}:")]
    assert [(s.trains, s.without_alternative) for s in leon] == [
        (51, 0),
        (51, 0),
        (33, 0),
        (35, 0),
        (26, 0),
        (26, 0),
        (26, 0),
        (26, 0),
        (26, 0),
        (26, 0),
        (14, 0),
        (16, 0),
    ]
    assert all(set(s.by_operator) == {"renfe"} for s in leon)
    # De Palencia a León la LAV y la línea de Sahagún se ofrecen como caminos
    # físicos alternativos. El cálculo no promete un cambio de ancho en estación.
    sahagun = [s for s in exported.segments if s.segment_id.startswith("palencia-leon:")]
    assert [(s.trains, s.without_alternative) for s in sahagun] == [(8, 0)] * 14 + [(20, 0)] * 2 + [
        (33, 19)
    ] + [(25, 14)] * 2
    par = next(
        g for g in sahagun[0].groups if g.from_node_id == "palencia" and g.to_node_id == "leon"
    )
    assert par.trains == 2 and par.alternative is not None
    # La alternativa pasa por Vilecha y vuelve a la vía ibérica antes de León.
    assert par.alternative.line_ids == [LAV_LEON, "palencia-leon"]
    assert par.alternative.length_km == 114.7
    # tampoco en la alta velocidad de Barcelona, que solo comparte con las demás la cabecera de
    # Madrid; los tres de Camp de Tarragona a Barcelona-Sants, que solo tenía ella, tienen otro
    # desde que está la línea de Tarragona a Barcelona por la costa
    barcelona = [s for s in exported.segments if s.segment_id.startswith(f"{BCN}:")]
    assert len(barcelona) == 21
    assert {s: n for s, n in none.items() if s.startswith(f"{BCN}:")} == {}
    camp_sants = _of(exported.segments, f"{BCN}:camp-de-tarragona:l-arboc")
    assert (camp_sants.trains, camp_sants.without_alternative) == (108, 0)
    assert _of(exported.segments, f"{BCN}:madrid-puerta-de-atocha:bif-vallecas-av").trains == 74
    # los cinco que entran y salen de Zaragoza-Delicias y de Lleida-Pirineus tienen el baipás, y
    # solo llevan los trenes que paran en la estación o salen de la línea por ella. Con la regla
    # de giro, el baipás no vale para los trenes que acaban en la estación o salen de ella hacia
    # el otro lado. Para los cuatro AVE de Huesca no hay enlace entre las
    # dos vías de Delicias. Los 16 de Lleida disponen de otro itinerario
    # entre estaciones por la línea convencional. No obliga a cruzar de ancho en Lleida.
    stations = {
        f"{BCN}:bif-moncasi:bif-cambiador-zaragoza": 56,
        f"{BCN}:bif-cambiador-zaragoza:zaragoza-delicias": 63,
        f"{BCN}:zaragoza-delicias:bif-huesca": 55,
        f"{BCN}:bif-huesca:bif-canal-imperial": 51,
        f"{BCN}:bif-les-torres-de-sanui:lleida-pirineus": 31,
        f"{BCN}:lleida-pirineus:bif-artesa-de-lleida": 47,
    }
    without_bypass = {
        f"{BCN}:bif-moncasi:bif-cambiador-zaragoza": 0,
        f"{BCN}:bif-cambiador-zaragoza:zaragoza-delicias": 0,
        f"{BCN}:zaragoza-delicias:bif-huesca": 0,
        f"{BCN}:lleida-pirineus:bif-artesa-de-lleida": 0,
    }
    for s in barcelona:
        if s.segment_id in stations:
            assert (s.trains, s.without_alternative) == (
                stations[s.segment_id],
                without_bypass.get(s.segment_id, 0),
            )
    lleida = _of(exported.segments, f"{BCN}:lleida-pirineus:bif-artesa-de-lleida")
    regional = next(g for g in lleida.groups if g.from_node_id == "lleida-pirineus")
    assert (regional.trains, regional.to_node_id) == (16, "barcelona-sants")
    assert regional.alternative is not None
    assert regional.alternative.line_ids == ["lleida-valls-sant-vicenc", "tarragona-barcelona"]
    # los baipases llevan los que no paran: 22 el de Zaragoza y 42 el de Lleida. Con el baipás
    # cortado entrarían en la estación, 5,0 km y 6 minutos más en Zaragoza
    around_zaragoza = _of(exported.segments, "baipas-zaragoza:bif-moncasi:bif-canal-imperial")
    assert (around_zaragoza.trains, around_zaragoza.without_alternative) == (22, 0)
    assert around_zaragoza.by_operator == {"ouigo": 4, "renfe": 18}
    # el grupo más numeroso es el de Madrid a Barcelona; los demás, los que siguen por la línea
    # de Barcelona a Figueres, con un recorrido más largo
    direct, *beyond = around_zaragoza.groups
    assert direct.trains + sum(g.trains for g in beyond) == 22
    assert all(g.line_ids == [BCN, LAV_FIGUERES] for g in beyond)
    assert (direct.from_node_id, direct.to_node_id) == (MADRID, "barcelona-sants")
    assert (direct.length_km, direct.line_ids) == (620.1, [BCN])
    assert direct.alternative is not None and direct.alternative.line_ids == [BCN]
    assert (direct.alternative.extra_km, direct.alternative.extra_min) == (5.0, 6)
    around_lleida = _of(
        exported.segments, "baipas-lleida:bif-les-torres-de-sanui:bif-artesa-de-lleida"
    )
    assert (around_lleida.trains, around_lleida.without_alternative) == (42, 0)
    # lo que llega a cada bifurcación sale de ella por la estación o por el baipás
    before = _of(exported.segments, f"{BCN}:bif-plasencia-de-jalon:bif-moncasi").trains
    assert before == 78 == stations[f"{BCN}:bif-moncasi:bif-cambiador-zaragoza"] + 22
    after = _of(exported.segments, f"{BCN}:bif-artesa-de-lleida:l-espluga-de-francoli").trains
    assert after == 89 == stations[f"{BCN}:lleida-pirineus:bif-artesa-de-lleida"] + 42
    # De la línea nueva, el primer tramo, porque a València-Estació del Nord solo se llega por
    # él, y los dieciséis de Castelló a Camp de Tarragona: la vuelta por Madrid mide más del doble
    # para todos sus trenes. De la bifurcación Joaquín Sorolla UIC a Castelló solo la tienen los 4 AVE de Madrid. Los
    # dos de La Feredat a Camp de Tarragona tienen otro desde que está la línea de Tarragona a
    # Barcelona por la costa: quedan quince
    coast_none = {s: n for s, n in none.items() if s.startswith(f"{MEDITERRANEO}:")}
    # Y desde la línea de València a Alicante por Xàtiva ya no queda ninguno sin otro camino para
    # todos: los 9 trenes de Barcelona y Figueres a Alicante, y en el primer tramo también los 2
    # de Barcelona hacia Albacete, tienen la vuelta por Madrid y la alta velocidad de Albacete
    assert coast_none == {}
    first_coast = _of(
        exported.segments, f"{MEDITERRANEO}:valencia-estacio-del-nord:bif-joaquin-sorolla-uic"
    )
    # Los seis servicios de carretera de Teruel tampoco pasan por la salida del Nord.
    assert (first_coast.trains, first_coast.without_alternative) == (48, 37)
    assert f"{MEDITERRANEO}:cambiador-la-boella:camp-de-tarragona" not in coast_none
    boella = _of(exported.segments, f"{MEDITERRANEO}:cambiador-la-boella:camp-de-tarragona")
    assert (boella.trains, boella.without_alternative) == (19, 0)
    partly = _of(exported.segments, f"{MEDITERRANEO}:almassora:castello-de-la-plana")
    # El análisis topológico permite el rodeo por Teruel a seis trenes desde Barcelona
    # a València y a uno de València a Figueres. La simulación del día advierte del corte.
    assert (partly.trains, partly.without_alternative) == (52, 34)
    assert (
        sum(
            group.trains
            for group in partly.groups
            if group.alternative is not None
            and "zaragoza-teruel-sagunt" in group.alternative.line_ids
            and "valencia-estacio-del-nord" in (group.from_node_id, group.to_node_id)
        )
        == 7
    )
    # sin la C2 quedan 27 trenes de València a Xàtiva, 27 hasta la bifurcación de La Encina, 17
    # en la variante de Caudete, 21 hasta Villena y 40 de Villena a Alicante. En ninguno se quedan
    # todos sin otro camino. Desde Murcia se puede llegar a València por Cieza y Albacete.
    xativa = [s for s in exported.segments if s.segment_id.startswith("valencia-xativa-alicante:")]
    assert [s.trains for s in xativa] == [27] * 2 + [27, 17, 21] + [40] * 7
    assert [s.without_alternative for s in xativa] == [7] * 5 + [26] * 7
    # un regional de València a Vinaròs (151,0 km) no tiene otro camino: los 1.026 km por Madrid
    # no cuentan
    coast = _of(exported.segments, f"{MEDITERRANEO}:castello-de-la-plana:benicassim")
    regional = next(
        g
        for g in coast.groups
        if (g.from_node_id, g.to_node_id) == ("valencia-estacio-del-nord", "vinaros")
    )
    assert (regional.trains, regional.length_km) == (22, 151.0)
    assert regional.alternative is None
    # La convencional de Córdoba a Sevilla permite desviar también los Avant.
    tr = _of(exported.segments, f"{LAV}:bif-malaga:majarabique")
    assert (tr.trains, tr.without_alternative) == (89, 20)
    # Ocho trenes a Cádiz y Huelva salen por el cambiador. En el último
    # tramo de la 010 se puede rodear el cierre por la 016 y la 442.
    tr = _of(exported.segments, f"{LAV}:majarabique:sevilla-santa-justa")
    assert (tr.trains, tr.without_alternative) == (77, 0)
    first = _of(exported.segments, CORDOBA_BIF_MALAGA)
    assert (first.trains, first.without_alternative) == (144, 20)
    loja = _of(exported.segments, f"{LAV_GRANADA}:loja:bif-tocon")
    assert (loja.trains, loja.without_alternative) == (24, 14)
    for tramo in ("bif-tocon:pb-illora", "pb-illora:bif-la-chana"):
        paso = _of(exported.segments, f"{LAV_GRANADA}:{tramo}")
        assert (paso.trains, paso.without_alternative) == (24, 14)
    # para los 6 trenes de Madrid a Granada (los dos Alvia que siguen a Almería cuentan con
    # ese destino, no con Granada), el otro camino, por Moreda, es 81,9 km más corto
    to_granada = next(
        g for g in loja.groups if (g.from_node_id, g.to_node_id) == (MADRID, "granada")
    )
    assert to_granada.trains == 6 and to_granada.alternative is not None
    assert to_granada.alternative.line_ids == [CONV, LBMG]
    assert to_granada.alternative.extra_km == -81.9
    assert _of(exported.segments, f"{LAV_MALAGA}:bif-malaga:la-marota").trains == 75
    # entre la estación de Moreda y la bifurcación no pasa ningún tren de los horarios
    assert _of(exported.segments, f"{LBMG}:moreda:bif-almeria").trains == 0
    # el grupo más numeroso de Adamuz – Córdoba: los 37 trenes entre Madrid y Sevilla (eran 41,
    # con los 2 Alvia de Cádiz, que siguen ahora por la línea de Sevilla a Cádiz, y los 2
    # Intercity de Huelva que paran en Santa Justa, que siguen por la línea de Sevilla a Huelva)
    top = _of(exported.segments, ADAMUZ_CORDOBA).groups[0]
    assert (top.trains, top.from_node_id, top.to_node_id) == (37, MADRID, SEVILLA)
    assert top.alternative is not None
    assert (top.alternative.extra_km, top.alternative.extra_min) == (99.5, 125)
