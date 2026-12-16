"""Los regionales de Girona y los de Estació de França comparten solo el túnel de Aragó."""

from itertools import pairwise

import pytest
from conftest import BARCELONA_PORTBOU_SPEC, DATA_DIR, SOURCES

from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

LINE = "barcelona-sants-franca"
OWNER = "barcelona-girona-portbou"
ARAGO = "bif-arago"
PASS = "barcelona-passeig-de-gracia"
SANTS = "barcelona-sants"
END = "barcelona-estacio-de-franca"
GLORIES = "bif-glories-clot"
EXPECTED = [
    f"{OWNER}:{SANTS}:{PASS}",
    f"{OWNER}:{PASS}:{ARAGO}",
    f"{LINE}:{ARAGO}:{GLORIES}",
    f"{LINE}:{GLORIES}:{END}",
]


@pytest.fixture(scope="module")
def line() -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / "curated" / f"{LINE}.json"), DATA_DIR)


def test_joins_at_the_physical_fork(line: BuiltNetwork) -> None:
    girona = build_network(load_network_spec(BARCELONA_PORTBOU_SPEC), DATA_DIR)
    coast = build_network(
        load_network_spec(DATA_DIR / "curated" / "tarragona-barcelona.json"), DATA_DIR
    )
    assert coast.segments[-1].coords[-1] == line.segments[0].coords[0]
    assert not line.line.gaps_km
    assert line.spec.line.reference_length_km == 7.495
    assert line.line.polyline.length_km == pytest.approx(7.477, abs=0.005)
    assert [n.spec.adif_code for n in line.nodes] == ["71801", "71802", "B7181", "B7183", "79400"]
    assert [n.spec.id for n in line.nodes if n.spec.shared] == [SANTS, PASS, ARAGO]
    assert [s.id for s in line.segments] == EXPECTED
    assert [s.id for s in girona.segments[:2]] == EXPECTED[:2]
    for a, b in zip(line.segments[:2], girona.segments[:2], strict=True):
        assert a.coords == b.coords
        assert a.length_km == pytest.approx(b.length_km)
        assert a.to_node.spec.segment_owner == OWNER
    assert girona.segments[2].to_node.spec.id == "barcelona-el-clot"
    assert line.segments[2].coords[0] == girona.segments[2].coords[0]
    assert all(s.to_node.spec.segment_owner is None for s in line.segments[2:])
    assert line.node(END).offset_m < 1
    assert line.node(GLORIES).offset_m < 2


def test_branch_has_its_own_signalling_and_speed(line: BuiltNetwork) -> None:
    assert [s.max_speed_kmh for s in line.segments] == [60, 55, 60, 40]
    assert line.spec.line.gauge_mm == 1668 and line.spec.line.electrification == "3 kV CC"
    for i, s in enumerate(line.segments):
        assert s.tracks == 2
        assert s.attributes["proteccion_tren"].value == "asfa"
        assert s.attributes["bloqueo"].value == ("bab" if i < 2 else "sin_dato_publicado")
        assert s.attributes["mando"].value == ("ctc" if i < 2 else "sin_dato_publicado")
        if i >= 2:
            assert s.source_id == "osm-relation-5913127"
            assert s.attributes["proteccion_tren"].source_id == s.source_id


def _check_services(feed: GtfsFeed, line: BuiltNetwork, expected: int) -> None:
    trips = select_trips_for_spec(feed, line.spec)
    girona = select_trips_for_spec(feed, load_network_spec(BARCELONA_PORTBOU_SPEC))
    ids = {t.trip_id for t in trips}
    assert len(ids) == expected
    assert ids.isdisjoint(t.trip_id for t in girona)
    assert ids == {
        t.trip_id for t in feed.trips.values() if "79400" in {s.stop_id for s in t.stop_times}
    }
    own = loaded_line(line)
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in line.segments]
    directions = set()
    for t in trips:
        route = route_for_trip(line.spec, t)
        assert route is not None and route.override.id == "tunel-de-arago-hasta-franca"
        calls = calls_on_line(
            calls_for_trip(t, feed, line.spec, nodes=own.nodes, others=[], route=route), route
        )
        incoming = t.stop_times[-1].stop_id == "79400"
        directions.add(incoming)
        stations = [SANTS, PASS, END]
        assert [c.node_id for c in calls] == (stations if incoming else stations[::-1])
        passes, result = resolve_passes(calls, own.nodes, segments)
        assert result == "completa" and len(passes) == 4
        assert {p.segment_id for p in passes} == set(EXPECTED)
        assert all(p.km_increasing is incoming and not p.later_passes for p in passes)
        journey = sorted(passes, key=lambda p: EXPECTED.index(p.segment_id), reverse=not incoming)
        assert all(
            p.enter_s is not None and p.exit_s is not None and p.enter_s <= p.exit_s
            for p in journey
        )
        assert journey[0 if incoming else -1].kind == "publicado"
        for a, b in pairwise(journey):
            if EXPECTED[0] not in (a.segment_id, b.segment_id):
                assert a.exit_s == b.enter_s
    assert directions == {True, False}


def test_historical_trips_in_both_directions(feed: GtfsFeed, line: BuiltNetwork) -> None:
    _check_services(feed, line, 83)


def test_december_trips_including_diversions(line: BuiltNetwork) -> None:
    config = next(
        i for i in load_feeds(SOURCES) if i.file.endswith("google_transit_av_ld_md_2026-12-16.zip")
    )
    feed = read_feed(
        DATA_DIR / config.file,
        stop_id_prefix=config.stop_id_prefix,
        stop_id_aliases=config.stop_id_aliases,
        train_number_field=config.train_number_field,
        trip_changes=config.trip_changes,
    )
    _check_services(feed, line, 171)
