"""El tronco de Pamplona y los itinerarios comerciales por las dos salidas de Altsasu."""

import datetime as dt

import pytest
from conftest import DATA_DIR, SPECS

from oniel.gtfs.reader import parse_gtfs_time, read_feed
from oniel.gtfs.trips import (
    LoadedLine,
    calls_for_trip,
    calls_on_line,
    route_for_trip,
    select_trips_for_spec,
)
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

TRONCO = "pamplona-altsasu"
SUR = "enlace-altsasu-vitoria"
AGUJA = "bif-km-231-5"
CASOS = {
    "00530": ("80100", "18:46", "11300", "19:23", "11511", "21:01"),
    "00533": ("11511", "06:53", "11300", "08:20", "80100", "08:58"),
    "18021": (
        "80100",
        "15:26",
        "80005",
        "15:54",
        "80003",
        "16:03",
        "80001",
        "16:10",
        "11208",
        "16:43",
    ),
    "18029": (
        "11208",
        "15:22",
        "80001",
        "15:53",
        "80003",
        "15:59",
        "80005",
        "16:11",
        "80100",
        "16:38",
    ),
    "00622": ("80100", "13:08", "11208", "14:01"),
    "00621": ("11208", "16:23", "80100", "17:21"),
}


def test_pamplona_une_la_710_y_altsasu_llega_al_anden_de_navarra() -> None:
    def linea(identificador: str) -> BuiltNetwork:
        spec = load_network_spec(DATA_DIR / "curated" / f"{identificador}.json")
        return build_network(spec, DATA_DIR)

    llegada = linea("castejon-pamplona")
    salida = linea(TRONCO)
    tronco = linea("vitoria-irun")
    p = (-1.6615534, 42.8250987)
    assert llegada.segments[-1].coords[-1] == salida.segments[0].coords[0] == p
    assert salida.node("pamplona").km == pytest.approx(0, abs=1e-8)
    assert salida.segments[-1].coords[-1] == (-2.1812233, 42.8955541)
    assert salida.segments[-1].length_km == pytest.approx(1.479799, abs=0.00001)
    assert salida.length_km == pytest.approx(51.929648, abs=0.00001)
    (siguiente,) = [s for s in tronco.segments if s.from_node.spec.id == "altsasu"]
    assert siguiente.coords[0] != salida.segments[-1].coords[-1]
    assert siguiente.from_node.spec.adif_code == salida.nodes[-1].spec.adif_code == "11300"


def test_la_aguja_y_altsasu_pueblo_son_nodos_distintos() -> None:
    linea = build_network(load_network_spec(DATA_DIR / "curated" / f"{TRONCO}.json"), DATA_DIR)
    enlace = build_network(load_network_spec(DATA_DIR / "curated" / f"{SUR}.json"), DATA_DIR)
    assert linea.nodes[0].spec.id == "pamplona"
    assert linea.nodes[-1].spec.id == "altsasu"
    assert enlace.nodes[0].spec.id == AGUJA
    assert enlace.nodes[-1].spec.id == "bif-altsasu"
    assert linea.node("altsasu-pueblo").spec.adif_code == "80001"
    assert linea.node("altsasu").spec.adif_code == "11300"
    assert linea.segments[-2].length_km == pytest.approx(0.034, abs=0.001)
    assert linea.node(AGUJA).km == pytest.approx(50.45, abs=0.01)
    assert enlace.length_km == pytest.approx(1.889, abs=0.001)
    assert not linea.line.joins_km and not enlace.line.joins_km
    assert {s.id for s in linea.segments}.isdisjoint(s.id for s in enlace.segments)


@pytest.fixture(scope="module")
def redes() -> dict[str, LoadedLine]:
    return {
        spec.line.id: loaded_line(build_network(spec, DATA_DIR))
        for path in SPECS
        for spec in [load_network_spec(path)]
    }


@pytest.mark.parametrize("edition", [8, 12, 17])
def test_los_viernes_del_plan_conservan_paradas_horas_y_brazo(
    edition: int, redes: dict[str, LoadedLine]
) -> None:
    feed = read_feed(
        DATA_DIR / "raw" / "renfe" / f"google_transit_av_ld_md_2026-11-{edition:02}.zip"
    )
    for line_id in (TRONCO, SUR):
        spec = load_network_spec(DATA_DIR / "curated" / f"{line_id}.json")
        built = build_network(spec, DATA_DIR)
        own = loaded_line(built)
        segments = [LineSegment(s.id, s.km_from, s.km_to) for s in built.segments]
        trips = select_trips_for_spec(feed, spec)
        assert not any({"17000", "11600"} <= {s.stop_id for s in t.stop_times} for t in trips)
        for day in (dt.date(2026, 11, 20), dt.date(2026, 12, 11)):
            published = [t for t in trips if day in feed.service_dates[t.service_id]]
            expected = CASOS.keys() - ({"00530", "00533"} if line_id == SUR else set())
            assert {t.train_number for t in published} & CASOS.keys() == expected
            for trip in published:
                if trip.train_number not in expected:
                    continue
                case = CASOS[trip.train_number]
                control_ids = case[::2]
                times = case[1::2]
                calls = [s for s in trip.stop_times if s.stop_id in control_ids]
                assert [s.stop_id for s in calls] == list(control_ids)
                assert [calls[0].departure_s, *(s.arrival_s for s in calls[1:])] == [
                    parse_gtfs_time(f"{t}:00") for t in times
                ]
                if trip.train_number in {"00530", "00533"}:
                    altsasu = next(s for s in calls if s.stop_id == "11300")
                    hora = "19:25:00" if trip.train_number == "00530" else "08:21:00"
                    assert altsasu.departure_s == parse_gtfs_time(hora)
                route = route_for_trip(spec, trip)
                line_calls = calls_on_line(
                    calls_for_trip(
                        trip,
                        feed,
                        spec,
                        nodes=own.nodes,
                        others=[line for id_, line in redes.items() if id_ != line_id],
                        route=route,
                    ),
                    route,
                )
                passes, resolution = resolve_passes(line_calls, own.nodes, segments)
                assert resolution == "completa"
                used = segments if line_id == SUR or "11300" in control_ids else segments[:-1]
                assert {p.segment_id for p in passes} == {s.id for s in used}
                assert len(passes) == len(used)
                assert all(p.kind != "indeterminado" for p in passes)
