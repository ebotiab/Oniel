"""El camino del Sil y la inversión en Monforte de Lemos."""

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

SIL = "ponferrada-monforte"
MINO = "monforte-ourense"
MONFORTE = "monforte-de-lemos"


def network(k: str) -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)


def test_monforte_comparte_un_solo_nodo_y_la_810_enlaza_con_ourense() -> None:
    p = network(SIL)
    o = network(MINO)
    astorga = network("astorga-ponferrada")
    olmedo = network("lav-olmedo-ourense")
    for left, right in ((astorga, p), (p, o), (o, olmedo)):
        b = right.segments[-1].coords[-1] if right is olmedo else right.segments[0].coords[0]
        assert haversine_km(left.segments[-1].coords[-1], b) < 1e-7
    santiago = network("lav-ourense-santiago")
    assert haversine_km(o.segments[-1].coords[-1], santiago.segments[0].coords[0]) < 1e-7
    assert not p.node(MONFORTE).spec.shared and o.node(MONFORTE).spec.shared
    assert not p.line.gaps_km and not o.line.gaps_km
    assert [s.max_speed_kmh for s in p.segments] == [160] * 3 + [120] * 12
    assert [s.max_speed_kmh for s in o.segments] == [155] * 7
    assert {s.tracks for s in [*p.segments, *o.segments]} == {1}
    assert not {c.id for line in (astorga, olmedo) for c in line.spec.connections} & {
        "conv-ponferrada-galicia",
        "conv-ourense-monforte",
    }
    assert {n.spec.adif_code for n in p.nodes if n.spec.kind == "referencia"} == {
        "20201",
        "20215",
        "20217",
    }


@pytest.mark.parametrize(
    ("line_id", "origin", "end", "total", "numbers", "count"),
    [(SIL, "20200", "20300", 16, 8, 15), (MINO, "20300", "22100", 48, 18, 7)],
)
def test_ambos_sentidos_incluyen_los_trenes_sin_paradas_intermedias(
    feed: GtfsFeed, line_id: str, origin: str, end: str, total: int, numbers: int, count: int
) -> None:
    line = network(line_id)
    ids = {
        t.trip_id for t in feed.trips.values() if {origin, end} <= {s.stop_id for s in t.stop_times}
    }
    trips = select_trips_for_spec(feed, line.spec)
    assert {t.trip_id for t in trips} == ids
    assert len(ids) == total
    assert len({t.train_number for t in trips}) == numbers
    own = loaded_line(line)
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in line.segments]
    senses = set()
    directos = set()
    for t in trips:
        route = route_for_trip(line.spec, t)
        assert route is None  # Los dos extremos figuran en el horario, sin reglas adicionales.
        calls = calls_on_line(
            calls_for_trip(t, feed, line.spec, nodes=own.nodes, others=[], route=route), route
        )
        passes, resolution = resolve_passes(calls, own.nodes, segments)
        assert resolution == "completa"
        assert len(passes) == count
        assert {p.segment_id for p in passes} == {s.id for s in line.segments}
        stops = [s.stop_id for s in t.stop_times]
        direction = stops.index(origin) < stops.index(end)
        senses.add(direction)
        assert {p.km_increasing for p in passes} == {direction}
        assert all(
            p.enter_s is not None and p.exit_s is not None and not p.later_passes for p in passes
        )
        if abs(stops.index(origin) - stops.index(end)) == 1:
            directos.add(direction)
    assert senses == {True, False}
    if line_id == MINO:
        assert directos == {True, False}
