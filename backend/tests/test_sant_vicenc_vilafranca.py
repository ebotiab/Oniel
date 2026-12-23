"""La 240 recoge los dos sentidos. El paso por la 276 se acredita tren a tren."""

import datetime as dt
import json
from collections import Counter
from itertools import pairwise

import pytest
from conftest import DATA_DIR, SOURCES, TARRAGONA_BARCELONA_SPEC

from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_feeds, load_network_spec, load_sources
from oniel.sim.passes import LineSegment, SegmentPass, resolve_passes
from oniel.validate import loaded_line

CALDERS = "sant-vicenc-de-calders"
VILA = "sant-vicenc-vilafranca"
ACCESS = "hospitalet-sants"
NUMBERS = {"15032", "15035", "17050", "17056", "17501", "17505", "18093", "18096"}


def _build(name: str) -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / "curated" / f"{name}.json"), DATA_DIR)


def test_joins_and_attributes() -> None:
    coast = build_network(load_network_spec(TARRAGONA_BARCELONA_SPEC), DATA_DIR)
    line, link = _build(VILA), _build(ACCESS)
    tunnel = _build("barcelona-sants-franca")
    assert not any(c.id == VILA for c in coast.spec.connections)
    assert not line.line.gaps_km and not link.line.gaps_km
    arrival = next(s for s in coast.segments if s.to_node.spec.id == CALDERS)
    assert arrival.coords[-1] == line.segments[0].coords[0]
    assert line.segments[-1].coords[-1] == link.segments[0].coords[0]
    assert link.segments[-1].coords[-1] == tunnel.segments[0].coords[0]
    assert line.spec.line.reference_length_km == 70.979
    assert link.spec.line.reference_length_km == 3.964
    assert line.line.polyline.length_km == pytest.approx(70.940, abs=0.006)
    assert link.line.polyline.length_km == pytest.approx(3.856, abs=0.006)
    assert [n.spec.adif_code for n in line.nodes] == [
        "71600",
        "72204",
        "72209",
        "72210",
        "A7220",
        "A7229",
        "72305",
    ]
    assert [n.spec.kind for n in line.nodes] == [
        "estacion",
        "referencia",
        "referencia",
        "referencia",
        "bifurcacion",
        "bifurcacion",
        "referencia",
    ]
    assert link.spec.line.link_of == VILA
    assert [n.spec.adif_code for n in link.nodes if n.spec.shared] == ["72305", "71801"]
    assert line.nodes[1].spec.id != "vilafranca-del-penedes"
    for net in (line, link):
        assert net.spec.line.gauge_mm == 1668 and net.spec.line.electrification == "3 kV CC"
        for s in net.segments:
            assert s.tracks == 2
            assert s.max_speed_kmh == (140 if net is line else None)
            assert s.attributes["proteccion_tren"].value == "asfa"
            assert s.attributes["mando"].value == "ctc"
            assert s.attributes["bloqueo"].value == "bab"


def _passes(
    trip: GtfsTrip, feed: GtfsFeed, net: BuiltNetwork, other: BuiltNetwork
) -> list[SegmentPass]:
    own = loaded_line(net)
    route = route_for_trip(net.spec, trip)
    assert route
    calls = calls_on_line(
        calls_for_trip(
            trip, feed, net.spec, nodes=own.nodes, others=[loaded_line(other)], route=route
        ),
        route,
    )
    assert [c.stop_id for c in calls] == (
        ["71801", "71600"] if route.reversed else ["71600", "71801"]
    )
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in net.segments]
    passes, resolution = resolve_passes(calls, own.nodes, segments)
    assert resolution == "completa" and len(passes) == len(segments)
    assert {p.segment_id for p in passes} == {s.id for s in net.segments}
    assert all(
        p.kind == "estimado" and p.km_increasing != route.reversed and not p.later_passes
        for p in passes
    )
    assert all(
        p.enter_s is not None and p.exit_s is not None and p.enter_s < p.exit_s for p in passes
    )
    return sorted(passes, key=lambda p: p.enter_s or 0)


def test_works_and_observations_are_limited_to_their_dates() -> None:
    line, link = _build(VILA), _build(ACCESS)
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
    trips = select_trips_for_spec(feed, line.spec)
    assert len(trips) == 9 and {t.train_number for t in trips} == NUMBERS
    candidates = select_trips_for_spec(feed, link.spec, include_unconfirmed=True)
    assert {t.trip_id for t in trips} == {t.trip_id for t in candidates}
    counts: Counter[tuple[dt.date, bool]] = Counter()
    sources = {s.id: s for s in load_sources(DATA_DIR / "curated/sources.json")}
    confirmed: set[tuple[str, int]] = set()
    for t in trips:
        route = route_for_trip(link.spec, t)
        assert route
        days = feed.service_dates[t.service_id]
        counts.update((day, route.reversed) for day in days)
        part = _passes(t, feed, line, link)
        assert all("km de referencia" in p.basis and "por esa línea" not in p.basis for p in part)
        assert not route.observed_sources(t, days, "ouigo")
        for day, source in route.observed_sources(t, days, "renfe").items():
            confirmed.add((t.train_number, day.day))
            assert route.reversed == (t.train_number == "18093") and day.month == 12
            assert source == f"renfe-276-{day.day}-{t.train_number}"
            file = sources[source].file
            assert file
            data = json.loads((DATA_DIR / file).read_text())
            if "filas" in data:
                assert data["salida"] == day.isoformat()
                assert {r["trip_id"][:5] for r in data["filas"]} == {t.train_number}
                if day.day == 21:
                    cifras = {"15032": 9, "17050": 12, "17056": 10, "18093": 5, "18096": 5}
                    assert data["consulta"] == "2026-12-22"
                    sufijo = "2026-12-22" if t.train_number == "18096" else "2026-12-20"
                    assert {r["trip_id"] for r in data["filas"]} == {t.train_number + "1" + sufijo}
                else:
                    cifras = {"15032": 2, "17050": 9, "17056": 10, "18096": 7}
                    assert data["consulta"] == "2026-12-21"
                assert len(data["filas"]) == cifras[t.train_number]
                assert "Valfiguer" in data["fuente"]
                assert all(r["source"] == "renfe_ld" for r in data["filas"])
                for fila in data["filas"]:
                    recibida = dt.datetime.fromtimestamp(
                        int(fila["received_at"]), dt.timezone(dt.timedelta(hours=1))
                    )
                    assert recibida.date() == day + dt.timedelta(days=t.train_number == "18096")
            elif "tr" in data:
                assert data["tr"][0][0] == t.train_number and data["tr"][0][4:6] == [
                    "71600",
                    "71801",
                ]
            else:
                assert any(i["id"] == f"VP_{t.train_number}" for i in data["entity"])
            access = _passes(t, feed, link, line)
            whole = access + part if route.reversed else part + access
            assert all(a.exit_s == pytest.approx(b.enter_s, abs=1) for a, b in pairwise(whole))
    assert counts == {
        (dt.date(2026, 12, d), reverse): 4 for d in range(15, 22) for reverse in (True, False)
    }
    assert confirmed == {
        (number, day)
        for day, numbers in {
            15: ("17050", "18096"),
            16: ("15032", "17050", "17056", "18096"),
            17: ("17050", "17056", "18096"),
            18: ("15032", "17050", "17056", "18096"),
            19: ("15032", "17050", "17056", "18096"),
            20: ("15032", "17050", "17056", "18093", "18096"),
            21: ("15032", "17050", "17056", "18093", "18096"),
        }.items()
        for number in numbers
    }


def test_historical_feed_is_not_diverted(feed: GtfsFeed) -> None:
    for net in (_build(VILA), _build(ACCESS)):
        assert not select_trips_for_spec(feed, net.spec, include_unconfirmed=True)


@pytest.mark.parametrize("first", [17, 18, 19])
def test_cada_relevo_conserva_los_desvios_sin_heredar_accesos(first: int) -> None:
    line, link = _build(VILA), _build(ACCESS)
    config = next(
        i
        for i in load_feeds(SOURCES)
        if i.file.endswith(f"google_transit_av_ld_md_2026-12-{first}.zip")
    )
    feed = read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )
    trips = select_trips_for_spec(feed, line.spec)
    assert {t.train_number for t in trips} == NUMBERS
    expected = {
        (number, dt.date(2026, 12, day))
        for day, numbers in {
            17: ("17050", "17056", "18096"),
            18: ("15032", "17050", "17056", "18096"),
            19: ("15032", "17050", "17056", "18096"),
            20: ("15032", "17050", "17056", "18093", "18096"),
            21: ("15032", "17050", "17056", "18093", "18096"),
        }.items()
        if day >= first
        for number in numbers
    }
    assert {t.train_number for t in select_trips_for_spec(feed, link.spec)} == {
        number for number, _ in expected
    }
    seen: set[tuple[str, dt.date]] = set()
    counts: Counter[tuple[dt.date, bool]] = Counter()
    for t in trips:
        route = route_for_trip(link.spec, t)
        assert route
        days = feed.service_dates[t.service_id]
        found = route.observed_sources(t, days, "renfe")
        assert found == {
            d: f"renfe-276-{d.day}-{t.train_number}"
            for d in days
            if (t.train_number, d) in expected
        }
        if found:
            assert route.reversed == (t.train_number == "18093")
            seen.update((t.train_number, d) for d in found)
        counts.update((day, route.reversed) for day in days)
        _passes(t, feed, line, link)
    assert seen == expected
    assert counts == {
        (dt.date(2026, 12, d), reverse): 4 for d in range(first, 22) for reverse in (True, False)
    }
