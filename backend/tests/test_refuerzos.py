from __future__ import annotations

import datetime as dt

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import LineSegment, SegmentPass, resolve_passes
from oniel.validate import loaded_line

IDA = {"35816", "35822", "35824", "35832"}
VUELTA = {"35817", "35825", "35835", "35845"}


def _linea(line_id: str) -> BuiltNetwork:
    spec = load_network_spec(DATA_DIR / f"curated/{line_id}.json")
    return build_network(spec, DATA_DIR)


def _pasos(
    trip: GtfsTrip, feed: GtfsFeed, net: BuiltNetwork, otra: BuiltNetwork
) -> list[SegmentPass]:
    own = loaded_line(net)
    route = route_for_trip(net.spec, trip)
    assert route is not None
    assert route.override.id == "refuerzos-ciudad-real-diciembre-2026"
    calls = calls_on_line(
        calls_for_trip(
            trip, feed, net.spec, nodes=own.nodes, others=[loaded_line(otra)], route=route
        ),
        route,
    )
    segs = [LineSegment(s.id, s.km_from, s.km_to) for s in net.segments]
    passes, resolution = resolve_passes(calls, own.nodes, segs)
    assert resolution == "completa", trip.train_number
    return passes


def test_por_manzanares_sin_pasar_por_la_alta_velocidad() -> None:
    ref = next(
        f
        for f in load_feeds(SOURCES)
        if f.operator_id == "renfe" and f.retrieved_on == dt.date(2026, 12, 16)
    )
    feed = read_feed(DATA_DIR / ref.file, trip_changes=ref.trip_changes)
    principal = _linea("convencional-madrid-alcazar-cordoba")
    enlace = _linea("manzanares-ciudad-real")
    directa = _linea("lav-madrid-sevilla")
    for line in (principal, enlace):
        selected = select_trips_for_spec(feed, line.spec)
        numbers = {t.train_number for t in selected}
        assert IDA | VUELTA | {"17041", "18170"} <= numbers
        assert len([t for t in selected if t.train_number in IDA | VUELTA]) == 8
    assert not {t.train_number for t in select_trips_for_spec(feed, directa.spec)} & (IDA | VUELTA)
    for trip in feed.trips.values():
        if trip.train_number not in IDA | VUELTA:
            continue
        ida = trip.train_number in IDA
        first = _pasos(trip, feed, principal, enlace)
        second = _pasos(trip, feed, enlace, principal)
        assert len(first) == 11 and len(second) == 3
        assert {p.segment_id for p in first} == {s.id for s in principal.segments[:11]}
        assert {p.segment_id for p in second} == {s.id for s in enlace.segments}
        assert all(p.kind == "estimado" and p.km_increasing == ida for p in first + second)
        ordered = sorted(first + second, key=lambda p: p.enter_s or 0)
        assert ordered[0].enter_s == pytest.approx(trip.stop_times[0].departure_s, abs=0.01)
        assert ordered[-1].exit_s == pytest.approx(trip.stop_times[-1].arrival_s, abs=0.01)
        for previous, following in zip(ordered, ordered[1:], strict=False):
            assert previous.exit_s is not None
            assert following.enter_s == pytest.approx(previous.exit_s, abs=0.01, rel=0)
