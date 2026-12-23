"""Trenes que cambian de línea a mitad de recorrido: los Intercity y Alvia Madrid-Atocha Cercanías –
Andalucía del GTFS van por la convencional hasta Manzanares, por la línea Manzanares – Ciudad Real
hasta Ciudad Real y por la alta velocidad desde allí."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

import pytest
from conftest import (
    ALBACETE_SPEC,
    BARCELONA_PORTBOU_SPEC,
    BCN_SPEC,
    BURGOS_VITORIA_SPEC,
    BYPASS_LLEIDA_SPEC,
    BYPASS_ZARAGOZA_SPEC,
    CASTEJON_PAMPLONA_SPEC,
    CONV_SPEC,
    DATA_DIR,
    EJE_ATLANTICO_SPEC,
    FEED,
    HUESCA_SPEC,
    JAEN_SPEC,
    LAV_ALICANTE_SPEC,
    LAV_BADAJOZ_SPEC,
    LAV_BURGOS_SPEC,
    LAV_FIGUERES_SPEC,
    LAV_GRANADA_SPEC,
    LAV_LEON_SPEC,
    LAV_MALAGA_SPEC,
    LAV_MURCIA_SPEC,
    LAV_OURENSE_SPEC,
    LAV_SANTIAGO_SPEC,
    LAV_VALENCIA_SPEC,
    LAV_VALLADOLID_SPEC,
    LBMG_SPEC,
    LEON_GIJON_SPEC,
    LINK_ALJUCEN_SPEC,
    LINK_CERRATO_SPEC,
    LINK_MADRID_SPEC,
    LINK_MONFORTE_SPEC,
    MADRID_AVILA_VALLADOLID_SPEC,
    MADRID_PLASENCIA_SPEC,
    MEDITERRANEO_SPEC,
    MIRANDA_BILBAO_SPEC,
    MONFRAGUE_CACERES_SPEC,
    MZCR_SPEC,
    PALENCIA_SANTANDER_SPEC,
    RAMAL_MERIDA_SPEC,
    SEVILLA_CADIZ_SPEC,
    SEVILLA_HUELVA_SPEC,
    SOURCES,
    SPEC,
    SPECS,
    TARRAGONA_BARCELONA_SPEC,
    TOLEDO_SPEC,
    VALENCIA_ALICANTE_SPEC,
    ZARAGOZA_LOGRONO_SPEC,
)
from pydantic import ValidationError

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed, GtfsStopTime, GtfsTrip
from oniel.gtfs.trips import (
    LoadedLine,
    MatchedRoute,
    calls_for_trip,
    calls_on_line,
    match_override,
    route_for_trip,
    select_trips_for_spec,
    via_legs,
)
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import (
    NetworkSpec,
    RouteOverride,
    StopMapping,
    load_feeds,
    load_network_spec,
)
from oniel.sim.passes import LineSegment, SegmentPass, StopCall, resolve_passes
from oniel.validate import ValidationLine, loaded_line, validate_all, validate_feed

LAV, CONV, MZCR = (
    "lav-madrid-sevilla",
    "convencional-madrid-alcazar-cordoba",
    "manzanares-ciudad-real",
)
RULES = {
    "atocha-cercanias-ciudad-real-por-manzanares": 20,
}
#: La alta velocidad de Sevilla tiene además la de los directos de Madrid a Málaga, que no paran
#: en Córdoba y no pasan su filtro de corredor.
MALAGA_RULES = {"madrid-malaga-sin-paradas": 13}
#: El fichero del 8 de noviembre aún no incluye los ocho refuerzos del 15 y 16 de diciembre.
REFUERZOS_DICIEMBRE = {"refuerzos-ciudad-real-diciembre-2026": 0}
#: Y, desde la línea de Sevilla a Cádiz, las de los trenes de Madrid a Sevilla y a Cádiz que tampoco
#: paran en Córdoba: 10 AVE y 8 Alvia sin paradas hasta Santa Justa, y 5 Alvia hasta Jerez.
CADIZ_RULES = {
    "madrid-sevilla-sin-paradas": 10,
    "cadiz-por-cordoba": 12,
    "cadiz-via-sevilla": 8,
    "madrid-jerez-sin-paradas": 5,
}
#: Y la de los Avant de Madrid a Toledo, que solo paran en Madrid-Puerta de Atocha.
TOLEDO_RULES = {
    "madrid-toledo": 115,
    "cuenca-atocha-toledo": 17,
    "atocha-cuenca": 40,
    "atocha-murcia": 0,
}
#: La convencional tiene además la regla de los trenes de Jaén que solo paran una vez en ella.
#: Y las de los trenes de la línea de Extremadura, que solo la recorren de Madrid-Atocha Cercanías
#: a la bifurcación Planetario: 260 con Leganés como primera parada y 7 regionales de Talavera de
#: la Reina que no paran allí y tienen Fuenlabrada.
EXTREMADURA_RULES = {
    "atocha-cercanias-leganes-linea-de-extremadura": 260,
    "atocha-cercanias-fuenlabrada-linea-de-extremadura": 7,
}
#: La alta velocidad Madrid – Sevilla tiene además las de los AVE que no paran en Madrid: los de
#: Barcelona entran por la bifurcación Los Gavilanes y los de Valencia, por la de Yeles.
AWAY_RULES = {
    "huelva-con-parada-en-santa-justa": 4,
    "huelva-sin-parada-en-sevilla": 12,
    "barcelona-cordoba-sin-parar-en-madrid": 8,
    "barcelona-ciudad-real-sin-parar-en-madrid": 8,
    "valencia-ciudad-real-sin-parar-en-madrid": 4,
}


def hm(h: int, m: int) -> int:
    return h * 3600 + m * 60


# --- reglas en abstracto ---------------------------------------------------------------------


def rule(**kwargs: object) -> RouteOverride:
    base: dict[str, object] = {
        "id": "r",
        "description": "prueba",
        "consecutive_stop_ids": ["a", "b", "c"],
    }
    return RouteOverride.model_validate({**base, **kwargs})


def test_match_is_consecutive_and_works_in_both_directions() -> None:
    r = rule(from_stop_id="b")
    assert match_override(r, ["x", "a", "b", "c", "y"]) is False
    assert match_override(r, ["y", "c", "b", "a"]) is True
    assert match_override(r, ["a", "x", "b", "c"]) is None  # no van seguidas
    assert match_override(r, ["a", "b"]) is None


def test_el_numero_se_aplica_junto_a_la_edicion_y_las_paradas_en_los_dos_sentidos(
    spec: NetworkSpec,
) -> None:
    condicion = rule(from_stop_id="b", train_numbers=["00631", "37632"], trip_ids=["t1", "t2"])
    elegida = spec.model_copy(update={"route_overrides": [condicion]})
    for orden, numero in (("abc", "00631"), ("cba", "37632")):
        paradas = [GtfsStopTime(i, k, i * 60, i * 60, 0, 0) for i, k in enumerate(orden)]
        tren = GtfsTrip("t1", "r", "s", numero, "Regional", paradas)
        via = route_for_trip(elegida, tren)
        assert via is not None
        assert via.reversed == (orden == "cba")
        tren.trip_id = "otra-edicion"
        assert route_for_trip(elegida, tren) is None
        tren.trip_id = "t2"
        tren.train_number = "37167"
        assert route_for_trip(elegida, tren) is None
        tren.train_number = numero
        tren.stop_times.pop(1)
        assert route_for_trip(elegida, tren) is None


def test_calls_on_line_keeps_the_declared_span_in_the_trip_direction() -> None:
    def call(seq: int, stop: str) -> StopCall:
        return StopCall(seq, stop, stop, 0, 0)

    forward = [call(i, s) for i, s in enumerate(["x", "a", "b", "c", "y"])]
    backward = [call(i, s) for i, s in enumerate(["y", "c", "b", "a", "x"])]
    r = rule(from_stop_id="b")
    assert [c.stop_id for c in calls_on_line(forward, MatchedRoute(r, False))] == ["b", "c", "y"]
    assert [c.stop_id for c in calls_on_line(backward, MatchedRoute(r, True))] == ["y", "c", "b"]
    r = rule(to_stop_id="b")
    assert [c.stop_id for c in calls_on_line(forward, MatchedRoute(r, False))] == ["x", "a", "b"]
    assert [c.stop_id for c in calls_on_line(backward, MatchedRoute(r, True))] == ["b", "a", "x"]
    assert calls_on_line(forward, None) == forward


def test_rule_validation() -> None:
    with pytest.raises(ValidationError, match="misma parada"):
        rule(from_stop_id="a", to_stop_id="a")
    with pytest.raises(ValidationError, match="consecutive_stop_ids"):
        rule(from_stop_id="z")
    with pytest.raises(ValidationError, match="no cambia nada"):
        rule()
    with pytest.raises(ValidationError, match="solo tiene sentido"):
        StopMapping.model_validate({"node": "n", "via": {"line": "l", "node": "m"}})


def test_track_km_only_goes_with_an_exit_that_has_no_via() -> None:
    """La distancia por vía de una fuente es para una parada a la que no llega ninguna línea
    cargada: no vale en un nodo de la línea ni junto a un «via», que ya mide el camino."""
    assert StopMapping.model_validate({"exits": ["n"], "track_km": 36.1}).track_km == 36.1
    assert StopMapping.model_validate({"exits": ["n"]}).track_km is None
    for wrong in (
        {"node": "n", "track_km": 36.1},
        {"exits": ["n"], "via": {"line": "l", "node": "m"}, "track_km": 36.1},
        {"exits": ["n"], "track_km": 0},
    ):
        with pytest.raises(ValidationError):
            StopMapping.model_validate(wrong)


def test_aside_needs_two_exits() -> None:
    """«A un lado» describe una parada de la que se entra por una salida y se sale por otra: con
    una sola salida, o en un nodo de la línea, no dice nada."""
    two = StopMapping.model_validate({"exits": ["n", "m"], "aside": True})
    assert two.aside is True
    assert StopMapping.model_validate({"exits": ["n", "m"]}).aside is False
    for wrong in ({"exits": ["n"], "aside": True}, {"node": "n", "aside": True}):
        with pytest.raises(ValidationError, match="«aside» solo tiene sentido"):
            StopMapping.model_validate(wrong)


def test_via_is_one_leg_or_a_chain_of_them() -> None:
    one = StopMapping.model_validate({"exits": ["n"], "via": {"line": "l", "node": "m"}})
    assert [(v.line, v.node) for v in one.via] == [("l", "m")]
    chain = StopMapping.model_validate(
        {"exits": ["n"], "via": [{"line": "l", "node": "m"}, {"line": "k", "node": "o"}]}
    )
    assert [(v.line, v.node) for v in chain.via] == [("l", "m"), ("k", "o")]
    assert StopMapping.model_validate({"exits": ["n"]}).via == []
    with pytest.raises(ValidationError, match="repite la misma línea"):
        StopMapping.model_validate(
            {"exits": ["n"], "via": [{"line": "l", "node": "m"}, {"line": "l", "node": "o"}]}
        )


def test_spec_rejects_rules_that_point_nowhere(spec: NetworkSpec) -> None:
    raw = spec.model_dump(by_alias=True, exclude_none=True)
    bad = {
        **raw,
        "route_overrides": [
            {
                "id": "x",
                "description": "",
                "consecutive_stop_ids": ["18000", "99999"],
                "to_stop_id": "99999",
            }
        ],
    }
    with pytest.raises(ValidationError, match="no tiene asignación"):
        NetworkSpec.model_validate(bad)
    bad = {
        **raw,
        "route_overrides": [
            {
                "id": "x",
                "description": "",
                "consecutive_stop_ids": ["18000", "50500"],
                "stop_mappings": {
                    "18000": {"exits": ["ciudad-real"], "via": {"line": LAV, "node": "cordoba"}}
                },
            }
        ],
    }
    with pytest.raises(ValidationError, match="esta misma línea"):
        NetworkSpec.model_validate(bad)


# --- con los datos reales --------------------------------------------------------------------

Lines = dict[str, tuple[BuiltNetwork, LoadedLine]]


@pytest.fixture(scope="module")
def conv_spec() -> NetworkSpec:
    return load_network_spec(CONV_SPEC)


@pytest.fixture(scope="module")
def mzcr_spec() -> NetworkSpec:
    return load_network_spec(MZCR_SPEC)


@pytest.fixture(scope="module")
def lines(spec: NetworkSpec, conv_spec: NetworkSpec, mzcr_spec: NetworkSpec) -> Lines:
    nets = {s.line.id: build_network(s, DATA_DIR) for s in (spec, conv_spec, mzcr_spec)}
    return {k: (net, loaded_line(net)) for k, net in nets.items()}


def others_of(line_id: str, lines: Lines) -> list[LoadedLine]:
    return [ln for k, (_, ln) in lines.items() if k != line_id]


def passes_for(
    trip: GtfsTrip, feed: GtfsFeed, line_id: str, lines: Lines
) -> tuple[list[StopCall], dict[str, SegmentPass]]:
    """Pasos del viaje por una línea, por id corto de tramo («ciudad-real:puertollano»)."""
    net, loaded = lines[line_id]
    route = route_for_trip(loaded.spec, trip)
    calls = calls_for_trip(
        trip, feed, loaded.spec, nodes=loaded.nodes, others=others_of(line_id, lines), route=route
    )
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in net.segments]
    passes, resolution = resolve_passes(calls_on_line(calls, route), loaded.nodes, segments)
    assert resolution == "completa"
    return calls, {p.segment_id.split(":", 1)[1]: p for p in passes}


def trip_named(feed: GtfsFeed, number: str, first_stop: str, last_stop: str) -> GtfsTrip:
    trips = [
        t
        for t in feed.trips.values()
        if t.train_number == number
        and t.stop_times[0].stop_id == first_stop
        and t.stop_times[-1].stop_id == last_stop
    ]
    assert len(trips) == 1, number
    return trips[0]


def ids(passes: Iterable[str]) -> set[str]:
    return set(passes)


MZCR_SEGMENTS = {"manzanares:daimiel", "daimiel:almagro", "almagro:ciudad-real"}


def test_the_diverted_trains_enter_the_three_lines(
    trenes_noviembre: GtfsFeed, spec: NetworkSpec, conv_spec: NetworkSpec, mzcr_spec: NetworkSpec
) -> None:
    feed = trenes_noviembre
    lav_trips = select_trips_for_spec(feed, spec)
    conv_trips = select_trips_for_spec(feed, conv_spec)
    mzcr_trips = select_trips_for_spec(feed, mzcr_spec)
    # 311 ya entraban por el filtro; 47 no paran en Madrid y 36 no paran en Córdoba: 13 van
    # directos a Málaga, 10 a Sevilla y 13 a Cádiz; 132 son los Avant de Toledo
    assert len(lav_trips) == 311 + 47 + 36 + 132 + 40
    # los 20 desviados y los 267 de la línea de Extremadura entran por las reglas
    assert len(conv_trips) == 290 + 20 + 267
    assert len(mzcr_trips) == 124 + 20  # los desviados entran por la regla de Ciudad Real
    for line_spec, trips in ((spec, lav_trips), (conv_spec, conv_trips), (mzcr_spec, mzcr_trips)):
        matched = [route_for_trip(line_spec, t) for t in trips]
        by_rule = {
            r.id: sum(1 for m in matched if m is not None and m.override.id == r.id)
            for r in line_spec.route_overrides
        }
        lav_rules = AWAY_RULES | MALAGA_RULES | CADIZ_RULES | TOLEDO_RULES
        conv_rules = EXTREMADURA_RULES
        extra = conv_rules if line_spec is conv_spec else lav_rules if line_spec is spec else {}
        if line_spec is not spec:
            extra = extra | REFUERZOS_DICIEMBRE
        assert by_rule == RULES | extra
    diverted = (
        {t.trip_id for t in conv_trips}
        & {t.trip_id for t in lav_trips}
        & {t.trip_id for t in mzcr_trips}
    )
    assert len(diverted) == 20
    assert {feed.trips[t].product for t in diverted} == {"Intercity"}
    numeros = {feed.trips[t].train_number for t in diverted}
    assert {"10182", "11393"} <= numeros
    assert {"09331", "09366"}.isdisjoint(numeros)


def test_intercity_10270_runs_madrid_manzanares_on_the_conventional_line(
    feed: GtfsFeed, lines: Lines
) -> None:
    """Madrid-Atocha Cercanías 6:00 → Ciudad Real 8:35/8:50 → Córdoba 9:45/9:50 → Sevilla 10:53."""
    trip = trip_named(feed, "10270", "18000", "51003")
    calls, conv = passes_for(trip, feed, CONV, lines)
    conv_nodes = [n.spec.id for n in lines[CONV][0].nodes]
    up_to_manzanares = {f"{a}:{b}" for a, b in zip(conv_nodes, conv_nodes[1:], strict=False)}
    up_to_manzanares = {
        s
        for s in up_to_manzanares
        if conv_nodes.index(s.split(":")[0]) < conv_nodes.index("manzanares")
    }
    assert ids(conv) == up_to_manzanares  # 11 tramos, ninguno más allá de Manzanares
    assert all(p.kind == "estimado" and p.km_increasing for p in conv.values())
    first, last = conv["madrid-puerta-de-atocha:bif-planetario"], conv["cinco-casas:manzanares"]
    assert first.enter_s == hm(6, 0) and first.enter_margin_s == 0  # sale a hora publicada
    # 2 h 35 hasta Ciudad Real repartidas entre 196,1 km por esta línea y 64,4 km por la de
    # Manzanares a Ciudad Real: sale de Manzanares a los 155 × 196,1 / 260,5 = 116,7 min
    mzcr_km = lines[MZCR][0].line.polyline.length_km
    by_conv = lines[CONV][1].nodes["manzanares"].km
    expected = hm(6, 0) + 155 * 60 * by_conv / (by_conv + mzcr_km)
    assert last.exit_s is not None and last.exit_s == pytest.approx(expected, abs=1)
    assert hm(7, 56) < expected < hm(7, 58)
    assert last.exit_margin_s == pytest.approx(0.3 * (last.exit_s - hm(6, 0)))
    assert "Ciudad Real está en la línea convencional Manzanares – Ciudad Real;" in last.basis
    assert "sale de esta línea por Manzanares" in last.basis
    assert (
        "usa 196 km por la línea y, desde Manzanares, 64 km por esa línea hasta Ciudad Real;"
        in (last.basis)
    )
    assert not any("línea recta" in p.basis for p in conv.values())
    # Ciudad Real se alcanza por la línea de Manzanares a Ciudad Real, entera
    ciudad_real = next(c for c in calls if c.stop_id == "37200")
    assert ciudad_real.exit_node_ids == ("manzanares",)
    assert ciudad_real.exit_distances["manzanares"].km == pytest.approx(mzcr_km, abs=0.01)


def test_intercity_10270_crosses_manzanares_ciudad_real_on_the_third_line(
    feed: GtfsFeed, lines: Lines
) -> None:
    """No para en Daimiel ni en Almagro: entra por Manzanares a la hora en que sale de la
    convencional y llega a Ciudad Real a su hora publicada."""
    trip = trip_named(feed, "10270", "18000", "51003")
    _, conv = passes_for(trip, feed, CONV, lines)
    calls, mzcr = passes_for(trip, feed, MZCR, lines)
    assert ids(mzcr) == MZCR_SEGMENTS
    assert all(p.kind == "estimado" and p.km_increasing for p in mzcr.values())
    first, last = mzcr["manzanares:daimiel"], mzcr["almagro:ciudad-real"]
    assert first.enter_s == pytest.approx(conv["cinco-casas:manzanares"].exit_s, abs=1)
    assert last.exit_s == hm(8, 35) and last.exit_margin_s == 0  # llega a hora publicada
    assert first.enter_s is not None
    assert first.enter_margin_s == pytest.approx(0.3 * (hm(8, 35) - first.enter_s))
    assert (
        "Madrid-Atocha Cercanías está en la línea convencional Madrid – Alcázar de San Juan –"
        " Córdoba; el tren entra en esta línea por Manzanares" in first.basis
    )
    assert "usa 64 km por la línea y, desde Manzanares, 196 km por esa línea hasta" in first.basis
    assert not any("línea recta" in p.basis for p in mzcr.values())
    madrid = next(c for c in calls if c.stop_id == "18000")
    assert madrid.node_id is None and madrid.exit_node_ids == ("manzanares",)


def test_intercity_10270_runs_ciudad_real_sevilla_on_the_high_speed_line(
    feed: GtfsFeed, lines: Lines
) -> None:
    trip = trip_named(feed, "10270", "18000", "51003")
    _, lav = passes_for(trip, feed, LAV, lines)
    assert ids(lav) == {
        "ciudad-real:puertollano",
        "puertollano:villanueva-de-cordoba",
        "villanueva-de-cordoba:adamuz",
        "adamuz:cordoba",
        "cordoba:bif-malaga",
        "bif-malaga:majarabique",
        "majarabique:sevilla-santa-justa",
    }
    assert "urda:ciudad-real" not in lav and "bif-la-sagra:urda" not in lav
    cr_pu, ad_co = lav["ciudad-real:puertollano"], lav["adamuz:cordoba"]
    assert cr_pu.enter_s == hm(8, 50) and cr_pu.enter_margin_s == 0
    assert ad_co.exit_s == hm(9, 45) and ad_co.exit_margin_s == 0
    assert lav["majarabique:sevilla-santa-justa"].exit_s == hm(10, 53)


def test_the_return_trip_is_resolved_mirrored(feed: GtfsFeed, lines: Lines) -> None:
    """Intercity 10261: Sevilla 5:48 → Córdoba 6:31/6:41 → Ciudad Real 7:42/7:58 → Madrid-Atocha Cercanías 10:44."""
    trip = trip_named(feed, "10261", "51003", "18000")
    _, conv = passes_for(trip, feed, CONV, lines)
    _, mzcr = passes_for(trip, feed, MZCR, lines)
    _, lav = passes_for(trip, feed, LAV, lines)
    assert "cinco-casas:manzanares" in conv and "manzanares:valdepenas" not in conv
    assert all(p.km_increasing is False for p in conv.values())
    arrival = conv["madrid-puerta-de-atocha:bif-planetario"]
    assert arrival.exit_s == hm(10, 44) and arrival.exit_margin_s == 0
    assert "entra en esta línea por Manzanares" in conv["cinco-casas:manzanares"].basis
    # la línea de Manzanares a Ciudad Real, de Ciudad Real hacia Manzanares
    assert ids(mzcr) == MZCR_SEGMENTS
    assert all(p.km_increasing is False for p in mzcr.values())
    departure = mzcr["almagro:ciudad-real"]
    assert departure.enter_s == hm(7, 58) and departure.enter_margin_s == 0
    assert "sale de esta línea por Manzanares" in mzcr["manzanares:daimiel"].basis
    assert mzcr["manzanares:daimiel"].exit_s == pytest.approx(
        conv["cinco-casas:manzanares"].enter_s, abs=1
    )
    assert "urda:ciudad-real" not in lav and "majarabique:sevilla-santa-justa" in lav
    assert lav["ciudad-real:puertollano"].exit_s == hm(7, 42)
    assert all(p.km_increasing is False for p in lav.values())


# Las ofertas 09331 y 09366 omiten Ciudad Real. El tren real sí para allí.
# El caso sin parada sigue probando un paso por tres líneas, sin asignar
# los billetes combinados a un segundo tren en los datos de explotación.
SIN_PARADA = {
    "lav-madrid-sevilla": {
        "id": "atocha-cercanias-cordoba-por-manzanares",
        "description": "Caso de prueba de un tren que cruza Ciudad Real sin parar.",
        "consecutive_stop_ids": ["18000", "50500"],
        "stop_mappings": {
            "18000": {
                "exits": ["ciudad-real"],
                "via": [
                    {"line": "manzanares-ciudad-real", "node": "ciudad-real"},
                    {"line": "convencional-madrid-alcazar-cordoba", "node": "manzanares"},
                ],
            }
        },
    },
    "convencional-madrid-alcazar-cordoba": {
        "id": "atocha-cercanias-cordoba-por-manzanares",
        "description": "Caso de prueba de un tren que cruza Ciudad Real sin parar.",
        "consecutive_stop_ids": ["18000", "50500"],
        "to_stop_id": "50500",
        "stop_mappings": {
            "50500": {
                "exits": ["manzanares"],
                "via": [
                    {"line": "manzanares-ciudad-real", "node": "manzanares"},
                    {"line": "lav-madrid-sevilla", "node": "ciudad-real"},
                ],
            }
        },
    },
    "manzanares-ciudad-real": {
        "id": "atocha-cercanias-cordoba-por-manzanares",
        "description": "Caso de prueba de un tren que cruza Ciudad Real sin parar.",
        "consecutive_stop_ids": ["18000", "50500"],
        "to_stop_id": "50500",
        "stop_mappings": {
            "50500": {
                "exits": ["ciudad-real"],
                "via": {"line": "lav-madrid-sevilla", "node": "ciudad-real"},
            }
        },
    },
}


@pytest.fixture
def sin_parada(lines: Lines) -> Lines:
    copia = {}
    for key, (net, _) in lines.items():
        variante = net.spec.model_copy(deep=True)
        variante.route_overrides.append(RouteOverride.model_validate(SIN_PARADA[key]))
        red = build_network(variante, DATA_DIR)
        copia[key] = (red, loaded_line(red))
    return copia


def test_oferta_sin_parada_en_ciudad_real_por_tres_lineas(
    feed: GtfsFeed, sin_parada: Lines
) -> None:
    """Billete 09366: Madrid-Atocha Cercanías 6:00 → Córdoba 9:45/10:05 → Antequera → Ronda → Algeciras.

    Sin parada en Ciudad Real, las 3 h 45 se reparten entre las tres líneas: 196,1 km por la
    convencional hasta Manzanares, 64,4 km por la de Manzanares a Ciudad Real y 172,9 km por la
    alta velocidad hasta Córdoba. En la convencional, Córdoba es una salida por Manzanares; en la
    LAV, Madrid-Atocha Cercanías es una salida por Ciudad Real, y en los dos casos el camino cruza
    la tercera línea. En esta, el tren pasa de largo: las dos paradas están en las otras.
    """
    lines = sin_parada
    trip = trip_named(feed, "09366", "18000", "55020")  # termina en Algeciras
    lav_nodes, conv_nodes = lines[LAV][1].nodes, lines[CONV][1].nodes
    mzcr_km = lines[MZCR][0].line.polyline.length_km
    by_conv = conv_nodes["manzanares"].km - conv_nodes["madrid-puerta-de-atocha"].km
    by_lav = lav_nodes["cordoba"].km - lav_nodes["ciudad-real"].km
    total = by_conv + mzcr_km + by_lav
    at_manzanares = hm(6, 0) + 225 * 60 * by_conv / total
    at_ciudad_real = hm(6, 0) + 225 * 60 * (by_conv + mzcr_km) / total
    assert hm(7, 40) < at_manzanares < hm(7, 44) and hm(8, 13) < at_ciudad_real < hm(8, 17)

    conv_calls, conv = passes_for(trip, feed, CONV, lines)
    cordoba = next(c for c in conv_calls if c.stop_id == "50500")
    assert cordoba.node_id is None and cordoba.exit_node_ids == ("manzanares",)
    assert cordoba.exit_distances["manzanares"].km == pytest.approx(mzcr_km + by_lav, abs=0.01)
    assert cordoba.exit_note == "está en la línea de alta velocidad Madrid – Sevilla"
    assert "cinco-casas:manzanares" in conv and "manzanares:valdepenas" not in conv
    assert (
        "desde Manzanares, 64 km por la línea convencional Manzanares – Ciudad Real hasta Ciudad"
        " Real y 173 km por la línea de alta velocidad Madrid – Sevilla hasta Córdoba-Julio"
        " Anguita;" in conv["cinco-casas:manzanares"].basis
    )
    assert conv["cinco-casas:manzanares"].exit_s == pytest.approx(at_manzanares, abs=1)

    mzcr_calls, mzcr = passes_for(trip, feed, MZCR, lines)
    assert [c.stop_id for c in mzcr_calls if c.node_id is not None] == []  # no para en la línea
    assert ids(mzcr) == MZCR_SEGMENTS
    assert all(p.kind == "estimado" and p.km_increasing for p in mzcr.values())
    assert mzcr["manzanares:daimiel"].enter_s == pytest.approx(at_manzanares, abs=1)
    assert mzcr["almagro:ciudad-real"].exit_s == pytest.approx(at_ciudad_real, abs=1)
    # margen: 30 % del mayor de los tiempos fuera de la línea (aquí, el de Madrid a Manzanares)
    margin = 0.3 * max(at_manzanares - hm(6, 0), hm(9, 45) - at_ciudad_real)
    assert all(
        p.enter_margin_s == pytest.approx(margin, abs=1)
        and p.exit_margin_s == pytest.approx(margin, abs=1)
        for p in mzcr.values()
    )
    basis = mzcr["daimiel:almagro"].basis
    assert "recorre la línea sin parar en ella; entra por Manzanares y sale por Ciudad Real" in (
        basis
    )
    assert "usa 196 km antes de Manzanares, 64 km por la línea y 173 km después de Ciudad Real" in (
        basis
    )

    lav_calls, lav = passes_for(trip, feed, LAV, lines)
    madrid = next(c for c in lav_calls if c.stop_id == "18000")
    assert madrid.exit_node_ids == ("ciudad-real",)
    assert madrid.exit_distances["ciudad-real"].km == pytest.approx(mzcr_km + by_conv, abs=0.01)
    assert madrid.exit_distances["ciudad-real"].how == (
        "64 km por la línea convencional Manzanares – Ciudad Real hasta Manzanares y 196 km por"
        " la línea convencional Madrid – Alcázar de San Juan – Córdoba hasta Madrid-Atocha"
        " Cercanías"
    )
    assert ids(lav) >= {"ciudad-real:puertollano", "adamuz:cordoba", "cordoba:bif-malaga"}
    assert "urda:ciudad-real" not in lav and "majarabique:sevilla-santa-justa" not in lav
    assert lav["ciudad-real:puertollano"].enter_s == pytest.approx(at_ciudad_real, abs=1)
    assert lav["adamuz:cordoba"].exit_s == hm(9, 45)


def test_no_diverted_train_is_explained_with_a_straight_line(
    feed: GtfsFeed, sin_parada: Lines
) -> None:
    """Las 22 ofertas originales se miden por las líneas cargadas, nunca en línea recta."""
    lines = sin_parada
    spec = lines[LAV][0].spec
    # (las otras reglas de la línea son las de los AVE de Barcelona y Valencia que no paran en Madrid)
    diverted = [
        t
        for t in select_trips_for_spec(feed, spec)
        if (route := route_for_trip(spec, t)) and route.override.id.startswith("atocha-cercanias")
    ]
    assert len(diverted) == 22
    lav_nodes = [n.spec.id for n in lines[LAV][0].nodes]
    up_to_cordoba = {
        f"{a}:{b}"
        for a, b in zip(lav_nodes, lav_nodes[1:], strict=False)
        if lav_nodes.index(b) <= lav_nodes.index("cordoba")
    }
    for trip in diverted:
        for line_id in (CONV, MZCR, LAV):
            _, passes = passes_for(trip, feed, line_id, lines)
            checked = {
                k: p for k, p in passes.items() if line_id != LAV or k in up_to_cordoba
            }  # más allá de Córdoba, Málaga o Algeciras sí quedan fuera de la red
            assert checked, (trip.train_number, line_id)
            assert not any("línea recta" in p.basis for p in checked.values())
            assert all(p.kind in ("publicado", "estimado") for p in checked.values())
        _, mzcr = passes_for(trip, feed, MZCR, lines)
        assert ids(mzcr) == MZCR_SEGMENTS


def test_an_exit_that_is_not_the_joining_node_adds_the_straight_link(
    feed: GtfsFeed, lines: Lines
) -> None:
    """Sin la tercera línea, el camino de Manzanares a Córdoba enlazaría con la LAV en Ciudad
    Real a 47 km en línea recta: la regla general sigue cubriendo ese caso."""
    trip = trip_named(feed, "09366", "18000", "55020")
    _, loaded = lines[CONV]
    override = RouteOverride.model_validate(
        {
            "id": "prueba",
            "description": "prueba",
            "consecutive_stop_ids": ["18000", "50500"],
            "to_stop_id": "50500",
            "stop_mappings": {
                "50500": {"exits": ["manzanares"], "via": {"line": LAV, "node": "ciudad-real"}}
            },
        }
    )
    calls = calls_for_trip(
        trip,
        feed,
        loaded.spec,
        nodes=loaded.nodes,
        others=others_of(CONV, lines),
        route=MatchedRoute(override, False),
    )
    cordoba = next(c for c in calls if c.stop_id == "50500")
    lav_nodes = lines[LAV][1].nodes
    link = haversine_km(
        (loaded.nodes["manzanares"].lon, loaded.nodes["manzanares"].lat),
        (lav_nodes["ciudad-real"].lon, lav_nodes["ciudad-real"].lat),
    )
    by_lav = lav_nodes["cordoba"].km - lav_nodes["ciudad-real"].km
    assert cordoba.exit_distances["manzanares"].km == pytest.approx(link + by_lav, abs=0.01)
    assert re.fullmatch(
        r"4\d km en línea recta hasta Ciudad Real y 173 km por esa línea hasta Córdoba-Julio"
        r" Anguita",
        cordoba.exit_distances["manzanares"].how,
    )
    assert cordoba.exit_note == (
        "está en la línea de alta velocidad Madrid – Sevilla, con la que este tren enlaza en"
        " Ciudad Real"
    )


def test_via_legs_say_why_a_chain_cannot_be_followed(lines: Lines) -> None:
    others = others_of(CONV, lines)

    def legs(stop_id: str, via: list[dict[str, str]]) -> object:
        mapping = StopMapping.model_validate({"exits": ["manzanares"], "via": via})
        return via_legs(stop_id, mapping, others)

    good = legs(
        "50500", [{"line": MZCR, "node": "manzanares"}, {"line": LAV, "node": "ciudad-real"}]
    )
    assert isinstance(good, list)
    assert [(leg.line.line_id, leg.join.id, leg.end.id) for leg in good] == [
        (MZCR, "manzanares", "ciudad-real"),
        (LAV, "ciudad-real", "cordoba"),
    ]
    assert legs("50500", [{"line": "otra", "node": "x"}]) == (
        "la línea otra no está entre las líneas cargadas"
    )
    assert legs("50500", [{"line": MZCR, "node": "cordoba"}]) == (
        f"cordoba no es un nodo de la línea {MZCR}"
    )
    # el enlace con el trecho siguiente tiene que ser un nodo de las dos líneas
    assert legs(
        "50500", [{"line": MZCR, "node": "manzanares"}, {"line": LAV, "node": "cordoba"}]
    ) == (f"cordoba no es un nodo de la línea {MZCR}")
    assert legs("94002", [{"line": LAV, "node": "ciudad-real"}]) == (
        f"la parada no es un nodo de la línea {LAV}"
    )


def test_validate_reports_the_rules_and_no_problems() -> None:
    lines = [ValidationLine(path, DATA_DIR) for path in SPECS]
    config = next(f for f in load_feeds(SOURCES) if DATA_DIR / f.file == FEED)
    line_reports, _ = validate_feed(lines, lines, FEED, trip_changes=config.trip_changes)
    reports = {line.path.name: report for line, report in zip(lines, line_reports, strict=True)}
    expected = {
        "vitoria-irun.json": {
            "barcelona-san-sebastian-por-altsasu": 9,
            "vitoria-por-venta-de-banos": 6,
        },
        SPEC.name: RULES | AWAY_RULES | MALAGA_RULES | CADIZ_RULES | TOLEDO_RULES,
        CONV_SPEC.name: RULES | EXTREMADURA_RULES | REFUERZOS_DICIEMBRE,
        MZCR_SPEC.name: RULES | REFUERZOS_DICIEMBRE,
        JAEN_SPEC.name: {},
        "enlace-espeluy.json": {},
        # El transbordo a Almería en esta edición no da pasos en tren por Moreda.
        LBMG_SPEC.name: {},
        ALBACETE_SPEC.name: {},
        # la de Málaga: los directos de Madrid y los Avant de Málaga a Granada, que la dejan en
        # la bifurcación Gobantes
        LAV_MALAGA_SPEC.name: MALAGA_RULES | {"malaga-granada-por-gobantes": 6},
        LAV_GRANADA_SPEC.name: {},
        "enlace-gobantes-bobadilla.json": {},
        "enlace-conxo.json": {"ourense-vilagarcia-observado": 5},
        # la alta velocidad de Barcelona: los trenes que la dejan por Plasencia de Jalón, los de
        # Huesca y el Alvia que sale por Camp de Tarragona hacia València y Córdoba
        BCN_SPEC.name: {
            "plazas-regional-delicias-cambiador": 0,
            "plazas-regional-delicias-cambiador-transbordo-logrono": 5,
            "delicias-cambiador-tudela": 35,
            "calatayud-tudela-por-plasencia-de-jalon": 24,
            "calatayud-pamplona-por-plasencia-de-jalon": 3,
            "madrid-tudela-por-plasencia-de-jalon": 53,
            "zaragoza-huesca": 11,
            "barcelona-andalucia-con-parada-en-madrid": 0,
            "barcelona-ciudad-real-por-atocha": 0,
            "barcelona-cordoba-por-perales": 8,
            "barcelona-ciudad-real-por-perales": 8,
            "barcelona-cordoba-por-valencia": 14,
        },
        # los trenes que recorren la línea de Valencia sin parar en Cuenca ni en Requena-Utiel
        LAV_VALENCIA_SPEC.name: {
            "madrid-valencia-sin-parada": 62,
            "madrid-albacete-sin-parada": 31,
            "madrid-alicante-sin-parada": 27,
            "madrid-elche-sin-parada": 20,
            "madrid-murcia-sin-parada": 0,
        },
        # los que recorren la de Albacete a Alicante sin parar en Cuenca, Villena ni Elche, y los
        # de Madrid a Murcia que no entran en Alicante
        LAV_ALICANTE_SPEC.name: {
            "albacete-elche-sin-alicante": 0,
            "madrid-albacete-sin-cuenca": 31,
            "madrid-alicante-sin-parada": 27,
            "madrid-elche-sin-parada": 20,
            "madrid-murcia-sin-parada": 0,
        },
        # los que llegan a la de Monforte del Cid a Murcia por la bifurcación de Murcia, sin
        # entrar en Alicante
        LAV_MURCIA_SPEC.name: {
            "acceso-cartagena": 56,
            "elx-murcia-cartagena": 52,
            "acceso-desde-callosa-convencional": 37,
            "albacete-elche-sin-alicante": 0,
            "madrid-elche-sin-parada": 20,
            "madrid-murcia-sin-parada": 0,
        },
        # Extremadura: los trenes que entran en Plasencia recorren la convencional hasta la
        # bifurcación San Esteban y empiezan la línea nueva en la estación. Los 13 que siguen a
        # Cáceres por el trazado antiguo y los que entran en Mérida no necesitan regla: esas
        # paradas quedan «a un lado» de la línea nueva. La línea de Aljucén a Mérida y el trazado
        # antiguo no tienen reglas
        MADRID_PLASENCIA_SPEC.name: {
            "a-plasencia-desde-navalmoral": 37,
            "a-plasencia-desde-monfrague": 46,
            "plasencia-entre-monfrague-y-mirabel": 13,
        },
        LAV_BADAJOZ_SPEC.name: {
            "desde-plasencia-tras-navalmoral": 37,
            "desde-plasencia-tras-monfrague": 59,
            "por-guadiana": 34,
            "desde-el-molino": 16,
            "caceres-sin-itinerario-confirmado": 6,
        },
        RAMAL_MERIDA_SPEC.name: {},
        MONFRAGUE_CACERES_SPEC.name: {},
        # los baipases no tienen reglas: sus trenes salen de resolver la línea de Barcelona
        BYPASS_ZARAGOZA_SPEC.name: {},
        BYPASS_LLEIDA_SPEC.name: {},
        # los trenes que dejan la línea de la costa en la bifurcación La Feredat, hacia Tarragona
        MEDITERRANEO_SPEC.name: {
            "cambrils-vila-seca-por-la-feredat": 22,
            "castello-tarragona-por-la-feredat": 4,
            "l-aldea-tarragona-por-la-feredat": 2,
        },
        # los que recorren la de Madrid a Valladolid sin parar en Segovia-Guiomar
        LAV_VALLADOLID_SPEC.name: {
            "madrid-valladolid-sin-parada": 188,
            "madrid-leon-sin-parada": 4,
            "madrid-medina-sin-parada": 14,
            "madrid-vigo-por-zamora": 10,
            "madrid-zamora-sin-parada": 105,
            "madrid-ourense-sin-parada": 6,
        },
        # los que recorren la de Olmedo a Ourense sin parar en sus estaciones propias: los
        # mismos que la de Valladolid recoge con las reglas del mismo nombre
        LAV_OURENSE_SPEC.name: {
            "madrid-vigo-por-zamora": 10,
            "madrid-zamora-sin-parada": 105,
            "madrid-ourense-sin-parada": 6,
        },
        # el enlace de Monforte del Cid tampoco: le basta su filtro
        LINK_MONFORTE_SPEC.name: {},
        # En León se distinguen las dos salidas hacia la vía ibérica.
        LAV_LEON_SPEC.name: {
            "burgos-palencia-leon": 6,
            "por-vilecha-10600-15211": 8,
            "por-vilecha-14100-15122": 51,
            "villamuriel-aguilar": 28,
            "por-vilecha-14100-15203": 21,
            "por-vilecha-14100-15211": 12,
            "villamuriel-reinosa": 17,
            "por-vilecha-17000-15211": 4,
            "por-vilecha-10600-15203": 12,
            "clasificacion-veguellina": 3,
            "clasificacion-astorga": 6,
        },
        # los mismos seis, en la de Burgos: de Palencia a Burgos, por el ramal de Soto de Cerrato,
        # y a Miranda de Ebro
        LAV_BURGOS_SPEC.name: {"palencia-burgos-miranda": 6},
        # Los regionales por La Robla y Palanquinos llegan por la 130 al sur de León.
        LEON_GIJON_SPEC.name: {"regional-palanquinos": 19},
        # ni la de Burgos a Vitoria: todos sus trenes paran en dos de sus estaciones
        BURGOS_VITORIA_SPEC.name: {
            "miranda-por-la-convencional-sin-paradas": 12,
            "cambiador-burgos-valladolid": 93,
            "palencia-burgos-por-soto-de-cerrato": 6,
        },
        # las dos de Galicia, la de los trenes de Ourense a Vilagarcía que no entran en Santiago
        LAV_SANTIAGO_SPEC.name: {"ourense-vilagarcia-sin-santiago": 10},
        EJE_ATLANTICO_SPEC.name: {"ourense-vilagarcia-sin-santiago": 10},
        # los Alvia de Cádiz que llegan a Santa Justa por la alta velocidad desde Córdoba
        SEVILLA_CADIZ_SPEC.name: {"cordoba-por-la-alta-velocidad": 12, "cadiz-sin-paradas": 5},
        # la de Barcelona a Figueres no tiene reglas: todos sus trenes paran en Figueres-Vilafant
        LAV_FIGUERES_SPEC.name: {},
        # En la 070 entran también los regionales del tramo de ancho mixto.
        TOLEDO_SPEC.name: {},
        HUESCA_SPEC.name: {"regional-huesca-miraflores": 5, "regional-huesca-villanueva": 23},
        # la de Barcelona a Portbou tampoco: ningún tren pasa de ella a otra línea
        BARCELONA_PORTBOU_SPEC.name: {},
        # los regionales de Lleida por Valls, que dejan la línea de la costa de Tarragona en Sant
        # Vicenç de Calders camino de Roda de Mar
        TARRAGONA_BARCELONA_SPEC.name: {
            "lleida-por-valls": 8,
            "por-vilafranca-diciembre-2026": 0,
        },
        # ni la de València a Alicante: las paradas del lado de La Encina llevan dos salidas
        VALENCIA_ALICANTE_SPEC.name: {"almansa-caudete": 49, "almansa-villena": 29},
        "enlace-la-encina-caudete.json": {},
        "enlace-principe-pio-pinar.json": {
            "principe-pio-aravaca": 12,
            "principe-pio-villalba": 141,
        },
        # los trenes de Salamanca que llegan por Medina del Campo, no por Ávila, y los regionales de
        # Ávila que siguen de Príncipe Pío a Atocha y Chamartín por el túnel de Recoletos
        MADRID_AVILA_VALLADOLID_SPEC.name: {
            "salamanca-por-medina-30100": 23,
            "salamanca-por-medina-32002": 16,
            "salamanca-por-medina-32001": 5,
            "principe-pio-atocha": 12,
        },
        # la de Palencia a Santander no tiene reglas: todos sus trenes la recorren entera
        PALENCIA_SANTANDER_SPEC.name: {"villamuriel-aguilar": 28, "villamuriel-reinosa": 17},
        # Los trenes que siguen a Miranda por Logroño y los del cambiador de Delicias.
        # Los autobuses del Jalón quedan fuera de los recuentos en Casetas.
        ZARAGOZA_LOGRONO_SPEC.name: {
            "regional-miranda-por-cambiador": 0,
            "regional-miranda-por-cambiador-transbordo-logrono": 5,
            "miranda-por-logrono": 9,
            "tudela-cambiador-delicias": 28,
            "cambiador-y-miranda-por-logrono": 7,
        },
        CASTEJON_PAMPLONA_SPEC.name: {},
        # la de Miranda de Ebro a Bilbao tampoco: todos sus trenes paran en Miranda y en Bilbao
        MIRANDA_BILBAO_SPEC.name: {},
        # en la de Sevilla a Huelva, los regionales que solo recorren su primer tramo, hacia Córdoba y
        # Extremadura, y los de Zafra y Jabugo, que solo recorren el último
        SEVILLA_HUELVA_SPEC.name: {
            "regionales-por-lora-del-rio": 72,
            "regionales-por-los-rosales": 41,
            "regionales-de-zafra-por-los-rosales": 17,
            "regionales-de-zafra-y-jabugo": 13,
        },
        # de los tres enlaces de #260 solo el túnel de Madrid lleva una regla: los regionales que
        # llegan a Atocha desde Príncipe Pío
        LINK_CERRATO_SPEC.name: {},
        "enlace-blancales-yeles.json": {},
        "enlace-perales-del-rio.json": {},
        "enlace-jesus-joaquin-sorolla.json": {},
        "lleida-valls-sant-vicenc.json": {},
        "la-plana-reus.json": {},
        "reus-bif-vila-seca.json": {},
        "zaragoza-delicias-miraflores.json": {},
        "miraflores-caspe-reus.json": {},
        "miraflores-tardienta-lleida.json": {},
        "canfranc-huesca.json": {},
        "zaragoza-teruel-sagunt.json": {},
        "enlace-pasillo-verde.json": {"principe-pio-atocha": 12},
        "enlace-tunel-sol.json": {},
        "villalba-segovia.json": {},
        "torralba-soria.json": {},
        "valladolid-burgos.json": {"sin-paradas-valladolid-burgos": 12},
        "venta-de-banos-palencia.json": {"villamuriel-aguilar": 28, "villamuriel-reinosa": 17},
        "ramal-magaz.json": {"villamuriel-aguilar": 28, "villamuriel-reinosa": 17},
        "enlace-cambiador-villamuriel.json": {"villamuriel-aguilar": 28, "villamuriel-reinosa": 17},
        "palencia-leon.json": {
            "clasificacion-astorga": 12,
            "por-vilecha-10600-15211": 8,
            "por-vilecha-14100-15122": 51,
            "por-vilecha-14100-15203": 21,
            "clasificacion-veguellina": 27,
            "por-vilecha-14100-15211": 12,
            "por-vilecha-17000-15211": 4,
            "por-vilecha-10600-15203": 12,
            "regional-raneros": 12,
            "regional-veguellina": 2,
        },
        "enlace-cambiador-vilecha.json": {
            "por-vilecha-10600-15211": 8,
            "por-vilecha-14100-15122": 51,
            "por-vilecha-14100-15203": 21,
            "por-vilecha-14100-15211": 12,
            "por-vilecha-17000-15211": 4,
            "por-vilecha-10600-15203": 12,
        },
        "enlace-cambiador-clasificacion.json": {
            "clasificacion-astorga": 12,
            "clasificacion-veguellina": 27,
        },
        "enlace-quintana-raneros.json": {
            "clasificacion-astorga": 12,
            "clasificacion-veguellina": 27,
            "regional-raneros": 12,
            "regional-veguellina": 2,
        },
        "astorga-ponferrada.json": {
            "clasificacion-astorga": 12,
            "clasificacion-veguellina": 27,
            "regional-raneros": 12,
            "regional-veguellina": 2,
        },
        "villabona-aviles.json": {},
        "ponferrada-monforte.json": {},
        "monforte-ourense.json": {},
        "monforte-lugo-coruna.json": {},
        "betanzos-ferrol.json": {},
        "ourense-vigo-guixar.json": {},
        "guillarei-tui.json": {},
        "enlace-guillarei.json": {},
        "angueira-vilagarcia.json": {},
        "faxil-san-amaro.json": {},
        "arcade-redondela.json": {},
        "conv-ourense-santiago.json": {},
        "medina-zamora-sanabria.json": {},
        "caceres-valencia-de-alcantara.json": {},
        "merida-zafra-los-rosales.json": {"madrid-zafra": 17, "regionales-de-zafra-a-huelva": 6},
        "zafra-huelva.json": {},
        "cordoba-sevilla-convencional.json": {"regionales-entre-los-rosales-y-sevilla": 24},
        "ciudad-real-puertollano-merida.json": {},
        "utrera-osuna-bobadilla.json": {},
        "bobadilla-el-chorro-malaga.json": {},
        "ferrol-ribadeo.json": {},
        "ribadeo-pravia.json": {},
        "pravia-trubia.json": {},
        "oviedo-trubia.json": {},
        "oviedo-llanes-santander.json": {},
        "santander-bilbao-concordia.json": {},
        "asuncion-aranguren.json": {},
        "xativa-alcoi.json": {},
        "bobadilla-ronda-algeciras.json": {},
        "antequera-av-las-maravillas.json": {},
        "enlace-cambiador-antequera.json": {},
        "moreda-guadix-almeria.json": {},
        "enlace-moreda.json": {},
        "murcia-cartagena.json": {"desde-murcia": 108},
        "alicante-elx-murcia.json": {},
        "chinchilla-murcia.json": {},
        "rampa-pajares.json": {},
        "variante-olloniego.json": {
            "olloniego-15-04060": 0,
            "olloniego-17-04060": 0,
            "olloniego-16-04110": 0,
            "olloniego-16-04140": 0,
            "olloniego-20-04170": 0,
            "olloniego-04060": 0,
            "olloniego-04170": 0,
            "olloniego-19-04110": 0,
            "olloniego-20-04140": 0,
            "olloniego-21-04080": 0,
            "olloniego-22-04060": 0,
            "olloniego-22-04110": 0,
        },
        "villallana-ujo.json": {
            "villallana-15-16-04060": 0,
            "villallana-16-04080": 0,
            "villallana-17-04080": 0,
            "villallana-15-16-04110": 0,
            "villallana-17-04110": 0,
            "villallana-16-04140": 0,
            "villallana-17-04140": 0,
            "villallana-16-04170": 0,
            "villallana-20-04170": 0,
            "villallana-15-16-04190": 0,
            "villallana-19-20-04190": 0,
            "villallana-17-04060": 0,
            "villallana-17-04170": 0,
            "villallana-17-04190": 0,
            "villallana-18-04060": 0,
            "villallana-18-04080": 0,
            "villallana-18-04110": 0,
            "villallana-18-04140": 0,
            "villallana-18-04170": 0,
            "villallana-18-04190": 0,
            "villallana-19-04280": 0,
            "villallana-19-20-04110": 0,
            "villallana-19-04140": 0,
            "villallana-20-04140": 0,
            "villallana-21-04080": 0,
            "villallana-22-04060": 0,
            "villallana-22-04080": 0,
            "villallana-22-04110": 0,
            "villallana-22-04140": 0,
            "villallana-22-04170": 0,
            "villallana-22-04190": 0,
        },
        "enlace-cambiador-burgos.json": {
            "cambiador-burgos-valladolid": 93,
            "cambiador-burgos-palencia": 6,
        },
        "guadalajara-casetas.json": {
            "calatayud-tudela-por-grisen": 24,
            "calatayud-pamplona-por-grisen": 3,
            "madrid-tudela-por-grisen": 53,
        },
        "enlace-grisen.json": {
            "calatayud-tudela-por-la-702": 24,
            "calatayud-pamplona-por-la-702": 3,
            "madrid-tudela-por-la-702": 53,
        },
        "madrid-guadalajara.json": {},
        "enlace-cambiador-zaragoza.json": {
            "regional-zaragoza-miranda": 0,
            "regional-zaragoza-miranda-transbordo-logrono": 5,
            "lleida-tudela-cambiador-zaragoza": 35,
        },
        "enlace-cambiador-plasencia-de-jalon.json": {
            "calatayud-tudela-por-el-cambiador": 24,
            "calatayud-pamplona-por-el-cambiador": 3,
            "madrid-tudela-por-el-cambiador": 53,
        },
        LINK_ALJUCEN_SPEC.name: {},
        LINK_MADRID_SPEC.name: {"principe-pio-atocha": 12},
    }
    # la regla de los Ouigo de Barcelona a Andalucía y la de los Ouigo de Albacete a Elche no
    # encajan con ningún viaje de Renfe, y la del AVE de Madrid-Puerta de Atocha a Murcia sin
    # paradas aparece desde el fichero del 12 de noviembre: lo dice el informe de este fichero,
    # y el de todos los ficheros juntos ya no (validate de la CLI)
    not_in_this_feed = {
        SPEC.name: ["atocha-murcia"],
        "portbou-estandar.json": ["portbou-cerbere-estandar"],
        "badajoz-elvas.json": ["raiano-badajoz-elvas"],
        # El desvío del 15 al 21 de diciembre aún no existía en el GTFS del 8 de noviembre.
        TARRAGONA_BARCELONA_SPEC.name: ["por-vilafranca-diciembre-2026"],
        "sant-vicenc-vilafranca.json": ["trenes-desviados-por-vilafranca"],
        "hospitalet-sants.json": ["paso-acreditado-por-la-276"],
        "variante-olloniego.json": [
            "olloniego-04060",
            "olloniego-04170",
            "olloniego-19-04110",
            "olloniego-20-04140",
            "olloniego-15-04060",
            "olloniego-17-04060",
            "olloniego-16-04110",
            "olloniego-16-04140",
            "olloniego-20-04170",
            "olloniego-21-04080",
            "olloniego-22-04060",
            "olloniego-22-04110",
        ],
        "villallana-ujo.json": [
            "villallana-17-04060",
            "villallana-17-04170",
            "villallana-17-04190",
            "villallana-18-04060",
            "villallana-18-04080",
            "villallana-18-04110",
            "villallana-18-04140",
            "villallana-18-04170",
            "villallana-18-04190",
            "villallana-19-04280",
            "villallana-19-20-04110",
            "villallana-19-04140",
            "villallana-20-04140",
            "villallana-15-16-04060",
            "villallana-16-04080",
            "villallana-17-04080",
            "villallana-15-16-04110",
            "villallana-17-04110",
            "villallana-16-04140",
            "villallana-17-04140",
            "villallana-16-04170",
            "villallana-20-04170",
            "villallana-15-16-04190",
            "villallana-19-20-04190",
            "villallana-21-04080",
            "villallana-22-04060",
            "villallana-22-04080",
            "villallana-22-04110",
            "villallana-22-04140",
            "villallana-22-04170",
            "villallana-22-04190",
        ],
        CONV_SPEC.name: list(REFUERZOS_DICIEMBRE),
        MZCR_SPEC.name: list(REFUERZOS_DICIEMBRE),
        ZARAGOZA_LOGRONO_SPEC.name: ["regional-miranda-por-cambiador"],
        "enlace-cambiador-zaragoza.json": ["regional-zaragoza-miranda"],
        BCN_SPEC.name: [
            "plazas-regional-delicias-cambiador",
            "barcelona-andalucia-con-parada-en-madrid",
            "barcelona-ciudad-real-por-atocha",
        ],
        LAV_VALENCIA_SPEC.name: ["madrid-murcia-sin-parada"],
        LAV_ALICANTE_SPEC.name: ["albacete-elche-sin-alicante", "madrid-murcia-sin-parada"],
        LAV_MURCIA_SPEC.name: ["albacete-elche-sin-alicante", "madrid-murcia-sin-parada"],
    }
    expected["sant-vicenc-vilafranca.json"] = {"trenes-desviados-por-vilafranca": 0}
    expected["hospitalet-sants.json"] = {"paso-acreditado-por-la-276": 0}
    expected["barcelona-sants-franca.json"] = {"tunel-de-arago-hasta-franca": 83}
    expected["logrono-miranda.json"] = {}
    expected["pamplona-altsasu.json"] = {}
    expected["enlace-altsasu-vitoria.json"] = {}
    expected["llers-frontera-pertus.json"] = {"figueres-perpinan": 54}
    expected["tortosa-l-aldea.json"] = {}
    expected["salou-tarragona.json"] = {}
    expected["lleida-la-pobla.json"] = {}
    expected["bilbao-pasaia.json"] = {}
    expected["pasaia-frontera-bidasoa.json"] = {}
    expected["la-isla-san-nicolas.json"] = {
        "por-guadiana": 34,
        "por-el-molino": 16,
        "solo-montijo": 41,
    }
    majarabique = {
        "cadiz-por-cordoba": 12,
        "cadiz-via-sevilla": 8,
        "cadiz-sin-paradas": 5,
        "huelva-via-sevilla": 4,
    }
    expected["enlace-cambiador-majarabique.json"] = majarabique
    expected["cordoba-sevilla-convencional.json"].update(majarabique)
    expected[SEVILLA_HUELVA_SPEC.name].update(majarabique | {"huelva-sin-parada-en-sevilla": 12})
    expected["enlace-bif-la-isla.json"] = {"directo": 37, "hasta-montijo": 41}
    expected["enlace-montijo-este.json"] = {"lado-merida": 41}
    expected["enlace-montijo-oeste.json"] = {"desde-montijo": 41, "desde-el-molino": 16}
    expected["badajoz-elvas.json"] = {"raiano-badajoz-elvas": 0}
    expected["portbou-iberico.json"] = {"portbou-cerbere-iberico": 37}
    expected["portbou-estandar.json"] = {"portbou-cerbere-estandar": 0}
    expected["medina-del-campo-salamanca.json"] = {"incorporacion-desde-medina-av": 50}
    expected["enlace-el-chaparral-arroyo-de-la-herrera.json"] = {}
    expected["enlace-medina-av-salamanca.json"] = {"medina-av-salamanca": 50}
    expected["avila-salamanca.json"] = {
        "acceso-desde-medina-08240": 50,
        "acceso-desde-medina-10500": 23,
        "acceso-desde-medina-32004": 6,
        "acceso-desde-medina-32008": 7,
        "acceso-desde-medina-32009": 8,
    }
    for name, r in reports.items():
        unused = [
            f"la regla de recorrido {rule} no encaja con ningún viaje del GTFS"
            for rule in not_in_this_feed.get(name, [])
        ]
        assert r["problems"] == unused
        assert r["gtfs"]["route_overrides"] == expected[name]
        assert "indeterminado" not in r["gtfs"]["passes"]
    granada = reports[LBMG_SPEC.name]["gtfs"]
    assert granada["trips"] == 22 and granada["passes"] == {"publicado": 6, "estimado": 38}
    assert reports[CONV_SPEC.name]["gtfs"]["trips"] == 290 + 20 + 267
    assert reports[SPEC.name]["gtfs"]["trips"] == 311 + 47 + 36 + 132 + 40
    assert reports[MZCR_SPEC.name]["gtfs"]["trips"] == 144
    assert reports[BCN_SPEC.name]["gtfs"]["trips"] == 571 + 2 + 5
    assert reports[MADRID_PLASENCIA_SPEC.name]["gtfs"]["trips"] == 267
    assert reports[LAV_BADAJOZ_SPEC.name]["gtfs"]["trips"] == 330
    assert reports[RAMAL_MERIDA_SPEC.name]["gtfs"]["trips"] == 198
    assert reports[MONFRAGUE_CACERES_SPEC.name]["gtfs"]["trips"] == 13
    assert reports[BYPASS_ZARAGOZA_SPEC.name]["gtfs"]["trips"] == 97
    assert reports[BYPASS_LLEIDA_SPEC.name]["gtfs"]["trips"] == 224
    assert reports[MZCR_SPEC.name]["gtfs"]["passes"] == {"publicado": 124 * 3, "estimado": 20 * 3}


def test_validate_reports_a_via_that_cannot_be_followed(tmp_path: Path) -> None:
    """Un «via» mal encadenado volvería a la línea recta sin avisar: validate lo señala."""
    raw = json.loads(CONV_SPEC.read_text(encoding="utf-8"))
    rule = json.loads(json.dumps(SIN_PARADA[CONV]))
    raw["route_overrides"].append(rule)
    rule["stop_mappings"]["50500"]["via"] = [
        {"line": MZCR, "node": "manzanares"},
        {"line": LAV, "node": "cordoba"},
    ]
    broken = tmp_path / CONV_SPEC.name
    broken.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    # (con la de Madrid a Plasencia, por la que sigue la regla de la línea de Extremadura)
    report = validate_all(
        broken,
        FEED,
        DATA_DIR,
        [path for path in SPECS if path != CONV_SPEC],
    )
    assert report["problems"] == [
        "la regla de recorrido refuerzos-ciudad-real-diciembre-2026 no encaja con ningún viaje del GTFS",
        f"la regla {rule['id']}: el «via» de la parada 50500 no se sostiene: cordoba no es un"
        f" nodo de la línea {MZCR}",
    ]
