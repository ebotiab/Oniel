"""Servicios de larga distancia de Villabona de Asturias a Avilés por la 144."""

from __future__ import annotations

import pytest
from conftest import DATA_DIR, LEON_GIJON_SPEC

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

SPEC = DATA_DIR / "curated" / "villabona-aviles.json"
VILLABONA = "villabona-de-asturias"


@pytest.fixture(scope="module")
def line() -> BuiltNetwork:
    return build_network(load_network_spec(SPEC), DATA_DIR)


def test_the_line_leaves_the_130_at_villabona_and_ends_in_aviles(line: BuiltNetwork) -> None:
    tronco = build_network(load_network_spec(LEON_GIJON_SPEC), DATA_DIR)
    assert not line.line.gaps_km
    assert line.node(VILLABONA).km == pytest.approx(0.0, abs=1e-10)
    assert line.node("aviles").km == pytest.approx(17.378, abs=0.001)
    assert [s.tracks for s in line.segments] == [2, 2, 2, 1]
    assert [s.max_speed_kmh for s in line.segments] == [85, 80, 85, 85]
    assert line.node("nubledo").km == pytest.approx(10.497, abs=0.001)
    assert tronco.spec.stop_mappings["16403"].exits == [VILLABONA]
    empalme = tronco.node(VILLABONA)
    assert haversine_km(line.segments[0].coords[0], (empalme.lon, empalme.lat)) < 1e-7


def test_only_the_trains_for_aviles_take_the_branch(feed: GtfsFeed, line: BuiltNetwork) -> None:
    ids = {
        t.trip_id for t in feed.trips.values() if any(s.stop_id == "16403" for s in t.stop_times)
    }
    trips = select_trips_for_spec(feed, line.spec)
    assert {t.trip_id for t in trips} == ids
    assert len(ids) == 20
    assert {t.product for t in trips} == {"Alvia"}
    assert {t.train_number for t in trips} == {"04091", "04170"}
    own = loaded_line(line)
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in line.segments]
    for trip in trips:
        route = route_for_trip(line.spec, trip)
        calls = calls_on_line(
            calls_for_trip(trip, feed, line.spec, nodes=own.nodes, others=[], route=route), route
        )
        passes, resolution = resolve_passes(calls, own.nodes, segments)
        assert resolution == "completa"
        assert len(passes) == 4
        assert {p.segment_id for p in passes} == {s.id for s in line.segments}
        assert {p.km_increasing for p in passes} == {trip.stop_times[-1].stop_id == "16403"}
        assert all(
            p.enter_s is not None and p.exit_s is not None and not p.later_passes for p in passes
        )
