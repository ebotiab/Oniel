"""Los regionales de Ávila que cruzan Madrid por la 910 y el túnel de Recoletos."""

from __future__ import annotations

import datetime as dt
from collections import Counter

from conftest import DATA_DIR, SOURCES

from oniel.geo import haversine_km
from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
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


def test_sin_saltos_entre_pio_piramides_atocha_y_chamartin() -> None:
    def red(nombre: str) -> BuiltNetwork:
        return build_network(load_network_spec(DATA_DIR / f"curated/{nombre}.json"), DATA_DIR)

    llegada = red("enlace-principe-pio-pinar")
    pasillo = red("enlace-pasillo-verde")
    tunel = red("enlace-atocha-chamartin")
    salida = red("madrid-guadalajara")
    for red_madrid in (pasillo, tunel):
        assert not red_madrid.line.gaps_km and not red_madrid.line.joins_km
        a, b, c = red_madrid.segments
        assert a.coords[-1] == b.coords[0] and b.coords[-1] == c.coords[0]
    assert llegada.segments[0].coords[0] == pasillo.segments[0].coords[0]
    assert pasillo.segments[-1].coords[-1] == tunel.segments[0].coords[0]
    assert pasillo.segments[0].source_id == "ign-pasillo-verde-910"
    assert [round(s.length_km, 3) for s in pasillo.segments] == [2.471, 1.994, 2.715]
    assert [round(s.length_km, 3) for s in tunel.segments] == [1.926, 2.655, 3.378]
    # El límite de la 200 y el extremo de la 900 quedan a la misma altura en andenes distintos.
    assert salida.segments[0].coords[0] == (-3.681719, 40.474281)
    andén = tunel.segments[-1].coords
    assert (-3.6820618, 40.4728335) in andén
    assert (-3.6822763, 40.4728859) not in andén
    assert 0.020 < haversine_km(andén[-1], salida.segments[0].coords[0]) < 0.022
