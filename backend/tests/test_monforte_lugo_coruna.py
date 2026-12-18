"""Los tres recorridos de la línea 800 entre Monforte, Lugo y A Coruña."""

from __future__ import annotations

import pytest
from conftest import DATA_DIR

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed, GtfsTrip
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

LUGO = "monforte-lugo-coruna"
MONFORTE = "monforte-de-lemos"
CORUNA = "a-coruna"


def network(k: str) -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)


def test_la_800_comparte_monforte_y_el_fondo_de_saco_de_a_coruna() -> None:
    line = network(LUGO)
    via = network("ponferrada-monforte")
    eje = network("eje-atlantico")
    assert haversine_km(via.segments[-1].coords[-1], line.segments[0].coords[0]) < 1e-7
    assert haversine_km(eje.segments[0].coords[0], line.segments[-1].coords[-1]) < 1e-7
    assert line.node(MONFORTE).spec.shared and line.node(CORUNA).spec.shared
    assert not line.line.gaps_km
    assert [s.max_speed_kmh for s in line.segments] == [160] * 19 + [105] * 9
    assert {s.tracks for s in line.segments} == {1}
    assert [s.attributes["electrification"].value for s in line.segments] == ["3 kV CC"] + [
        "Sin electrificar"
    ] * 26 + ["25 kV 50 Hz"]
    assert "conv-a-coruna-betanzos" not in {c.id for c in eje.spec.connections}
    assert {
        n.spec.adif_code for n in line.nodes if n.spec.kind == "referencia" and n.spec.adif_code
    } == {"20303", "20304", "20324", "20308", "20323"}


@pytest.mark.parametrize(
    ("origin", "end", "total", "start", "stop"),
    [("20300", "20309", 30, 0, 8), ("20300", "31412", 4, 0, 28), ("20400", "31412", 20, 19, 28)],
)
def test_recorridos_en_ambos_sentidos_aun_sin_paradas_intermedias(
    feed: GtfsFeed, origin: str, end: str, total: int, start: int, stop: int
) -> None:
    line = network(LUGO)

    def extremos(t: GtfsTrip) -> set[str]:
        ids = [s.stop_id for s in t.stop_times if s.stop_id in {"20300", "20309", "20400", "31412"}]
        return set() if not ids else {ids[0], ids[-1]}

    ids = {t.trip_id for t in feed.trips.values() if extremos(t) == {origin, end}}
    all_trips = select_trips_for_spec(feed, line.spec)
    assert len(all_trips) == 54 and len({t.train_number for t in all_trips}) == 22
    trips = [t for t in all_trips if t.trip_id in ids]
    assert {t.trip_id for t in trips} == ids and len(ids) == total
    own = loaded_line(line)
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in line.segments]
    senses = set()
    directos = set()
    for t in trips:
        route = route_for_trip(line.spec, t)
        assert route is None
        calls = calls_on_line(
            calls_for_trip(t, feed, line.spec, nodes=own.nodes, others=[], route=route), route
        )
        passes, resolution = resolve_passes(calls, own.nodes, segments)
        assert resolution == "completa"
        assert len(passes) == stop - start
        assert {p.segment_id for p in passes} == {s.id for s in line.segments[start:stop]}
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
    if origin == "20400":
        assert directos == {True, False}
