"""La 800 entre Quintana-Raneros y Ponferrada, incluido el lazo de Brañuelas."""

from __future__ import annotations

import pytest
from conftest import DATA_DIR

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

RANEROS = "quintana-raneros"
ACCESO = "enlace-quintana-raneros"
TRONCO = "astorga-ponferrada"


def network(line_id: str) -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / "curated" / f"{line_id}.json"), DATA_DIR)


@pytest.fixture(scope="module")
def line() -> BuiltNetwork:
    return network(TRONCO)


def test_la_800_empieza_donde_termina_el_acceso_de_leon(line: BuiltNetwork) -> None:
    acceso = network(ACCESO)
    assert not acceso.spec.connections
    assert not line.line.gaps_km
    assert line.node(RANEROS).km == pytest.approx(0, abs=1e-9)
    assert haversine_km(line.segments[0].coords[0], acceso.segments[-1].coords[-1]) < 1e-7
    assert line.node("astorga").km == pytest.approx(41.811, abs=0.001)
    assert line.node("ponferrada").km == pytest.approx(118.351, abs=0.001)
    assert [s.max_speed_kmh for s in line.segments] == [155] * 5 + [135] * 8
    assert [s.tracks for s in line.segments] == [1] * 13
    assert [c.node_id for c in line.spec.connections] == ["ponferrada"]
    # La vuelta de la vía bajo sí misma no es una bifurcación.
    lazo = line.segments[8]
    assert (lazo.from_node.spec.id, lazo.to_node.spec.id) == (
        "branuelas",
        "la-granja-de-san-vicente",
    )
    assert lazo.length_km == pytest.approx(11.629, abs=0.001)
    # El catálogo de Adif sitúa dos pasos a distinta altura en el mismo punto.
    cruce = (-6.2768777, 42.6079875)
    # La Granja queda entre los dos pasos, en el interior de la vuelta.
    salida = line.segments[9]
    assert salida.to_node.spec.id == "torre-del-bierzo"
    assert salida.coords[0] == lazo.coords[-1]
    for tramo in (lazo, salida):
        assert tramo.coords[1:-1].count(cruce) == 1
        assert cruce not in (tramo.coords[0], tramo.coords[-1])
    assert haversine_km(lazo.coords[0], lazo.coords[-1]) == pytest.approx(8.215, abs=0.001)


def test_ambos_sentidos_y_los_pasos_sin_parada(feed: GtfsFeed, line: BuiltNetwork) -> None:
    ids = {
        t.trip_id
        for t in feed.trips.values()
        if {"15100", "20200"} <= {s.stop_id for s in t.stop_times}
    }
    trips = select_trips_for_spec(feed, line.spec)
    assert {t.trip_id for t in trips} == ids
    assert len(ids) == 53
    assert len({t.train_number for t in trips}) == 15
    own = loaded_line(line)
    others = [
        loaded_line(network(k))
        for k in (ACCESO, "palencia-leon", "enlace-cambiador-clasificacion", "lav-valladolid-leon")
    ]
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in line.segments]
    senses = set()
    for trip in trips:
        route = route_for_trip(line.spec, trip)
        assert route is not None
        calls = calls_on_line(
            calls_for_trip(trip, feed, line.spec, nodes=own.nodes, others=others, route=route),
            route,
        )
        passes, resolution = resolve_passes(calls, own.nodes, segments)
        assert resolution == "completa"
        assert len(passes) == 13
        assert {p.segment_id for p in passes} == {s.id for s in line.segments}
        stops = [s.stop_id for s in trip.stop_times]
        towards_ponferrada = stops.index("15100") < stops.index("20200")
        senses.add(towards_ponferrada)
        assert {"20100", "20111", "20200"} <= set(stops)
        assert {p.km_increasing for p in passes} == {towards_ponferrada}
        assert all(
            p.enter_s is not None and p.exit_s is not None and not p.later_passes for p in passes
        )
    assert senses == {True, False}


def test_las_dos_entradas_a_leon_conservan_el_camino_hasta_astorga(line: BuiltNetwork) -> None:
    assert [hop.line for hop in line.spec.stop_mappings["15100"].via] == [ACCESO, "palencia-leon"]
    for ov in line.spec.route_overrides:
        if ov.id.startswith("clasificacion-"):
            assert [hop.line for hop in ov.stop_mappings["15100"].via] == [
                ACCESO,
                "palencia-leon",
                "enlace-cambiador-clasificacion",
                "lav-valladolid-leon",
            ]
    for k in (ACCESO, "palencia-leon", "enlace-cambiador-clasificacion", "lav-valladolid-leon"):
        mapping = network(k).spec.stop_mappings["20100"]
        assert mapping.via[-1].line == TRONCO
        assert mapping.via[-1].node == RANEROS
        assert mapping.via[-1].external_exit is None
