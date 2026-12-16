"""La 024 lleva los AVE entre Cuenca y Ciudad Real sin pasar por Madrid."""

from collections import Counter

import pytest
from conftest import DATA_DIR, LAV_VALENCIA_SPEC

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import calls_for_trip, link_far_node, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

LINK = "enlace-blancales-yeles"
FIRST, LAST = "bif-blancales", "bif-yeles"


def test_blancales_meets_both_lines_at_their_own_nodes(built: BuiltNetwork) -> None:
    curve = build_network(load_network_spec(DATA_DIR / "curated" / f"{LINK}.json"), DATA_DIR)
    valencia = build_network(load_network_spec(LAV_VALENCIA_SPEC), DATA_DIR)
    assert curve.spec.line.link_of == valencia.spec.line.id
    assert curve.spec.line.reference_length_km == 5.665
    (segment,) = curve.segments
    assert segment.id == f"{LINK}:{FIRST}:{LAST}"
    assert (segment.tracks, segment.max_speed_kmh) == (2, 160)
    assert segment.length_km == pytest.approx(5.722, abs=0.001)
    for key, owner, end in [(FIRST, valencia, 0), (LAST, built, -1)]:
        point = owner.node(key)
        assert not point.spec.shared and curve.node(key).spec.shared
        assert haversine_km(segment.coords[end], (point.lon, point.lat)) < 0.001
        assert not any(c.node_id == key for c in owner.spec.connections)


def test_one_estimated_pass_per_train_in_either_direction(
    built: BuiltNetwork, feed: GtfsFeed, ouigo_feed: GtfsFeed
) -> None:
    curve = build_network(load_network_spec(DATA_DIR / "curated" / f"{LINK}.json"), DATA_DIR)
    valencia = build_network(load_network_spec(LAV_VALENCIA_SPEC), DATA_DIR)
    own = loaded_line(curve)
    others = [loaded_line(valencia), loaded_line(built)]
    spans = [LineSegment(s.id, s.km_from, s.km_to) for s in curve.segments]
    trips = select_trips_for_spec(feed, curve.spec)
    assert len(trips) == 4
    assert not select_trips_for_spec(ouigo_feed, curve.spec)
    directions: Counter[bool] = Counter()
    for train in trips:
        stops = [s.stop_id for s in train.stop_times]
        assert "60000" not in stops and "17000" not in stops
        assert abs(stops.index("03208") - stops.index("37200")) == 1
        calls = calls_for_trip(train, feed, curve.spec, nodes=own.nodes, others=others)
        passes, resolution = resolve_passes(
            calls, own.nodes, spans, link_far_node=link_far_node(own, others)
        )
        assert resolution == "completa"
        (step,) = passes
        assert step.km_increasing is not None
        assert step.km_increasing == (stops.index("03208") < stops.index("37200"))
        assert step.kind == "estimado" and "línea recta" not in step.basis
        assert "Cuenca-Fernando Zóbel" in step.basis and "Ciudad Real" in step.basis
        directions[step.km_increasing] += 1
    assert directions == {True: 2, False: 2}
