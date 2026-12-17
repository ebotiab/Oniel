"""Los regionales de Ávila que cruzan Madrid por la 910 y el túnel de Recoletos."""

from __future__ import annotations

import datetime as dt
from collections import Counter

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import resolve_passes
from oniel.validate import loaded_line


def test_solo_los_dos_regionales_a_chamartin_sin_duplicar_el_acceso_ni_el_tunel() -> None:
    name = "enlace-pasillo-verde"
    line = load_network_spec(DATA_DIR / f"curated/{name}.json")
    own = loaded_line(build_network(line, DATA_DIR))
    access = load_network_spec(DATA_DIR / "curated/enlace-principe-pio-pinar.json")
    tunnel = load_network_spec(DATA_DIR / "curated/enlace-atocha-chamartin.json")
    editions = {
        (11, 8): (12, 51),
        (11, 12): (12, 48),
        (11, 17): (12, 45),
        (12, 16): (8, 26),
        (12, 17): (8, 24),
    }
    seen = set()
    files = RegionalFiles()
    for spec in load_feeds(SOURCES):
        if spec.operator_id != "renfe" or spec.retrieved_on > dt.date(2026, 12, 17):
            continue
        key = spec.retrieved_on.month, spec.retrieved_on.day
        seen.add(key)
        variants, dates = editions[key]
        feed = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=files,
        )
        trains = list(select_trips_for_spec(feed, line))
        assert len(trains) == variants
        ids = {t.trip_id for t in trains}
        assert ids == {t.trip_id for t in select_trips_for_spec(feed, access)} & {
            t.trip_id for t in select_trips_for_spec(feed, tunnel)
        }
        days: Counter[tuple[str, dt.date]] = Counter()
        for t in trains:
            number = t.train_number
            assert number in {"17106", "17100"} and t.product == "Regional"
            assert [r.stop_id for r in t.stop_times[-5:]] == [
                "10000",
                "18000",
                "18001",
                "18002",
                "17000",
            ]
            assert t.stop_times[0].stop_id == "10400"
            days.update((number, d) for d in feed.service_dates[t.service_id])
            route = route_for_trip(line, t)
            assert route and route.override.id == "principe-pio-atocha"
            calls = calls_for_trip(t, feed, line, route=route)
            passes, status = resolve_passes(calls_on_line(calls, route), own.nodes, own.segments)
            assert status == "completa"
            assert [p.segment_id for p in passes] == [s.id for s in own.segments]
            assert len(passes) == 3 and all(
                p.km_increasing and p.kind == "estimado" and not p.later_passes for p in passes
            )
            assert (passes[0].enter_s, passes[-1].exit_s) == {
                "17106": (27_840, 28_560),
                "17100": (29_580, 30_300),
            }[number]
        assert set(days.values()) == {1}
        assert Counter(n for n, _ in days) == {"17106": dates, "17100": dates}
    assert seen == editions.keys()
