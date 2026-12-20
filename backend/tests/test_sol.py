"""Las dos líneas de ancho ibérico que cruzan Madrid no comparten túnel."""

from __future__ import annotations

import datetime as dt
from collections import Counter

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import SegmentPass, resolve_passes
from oniel.validate import loaded_line

SOL = DATA_DIR / "curated/enlace-tunel-sol.json"
RECOLETOS = DATA_DIR / "curated/enlace-atocha-chamartin.json"
ATOCHA, CHAMARTIN = "18000", "17000"


def test_dos_itinerarios_por_nuevos_ministerios_sin_salto_entre_tuneles() -> None:
    sol = build_network(load_network_spec(SOL), DATA_DIR)
    otro = build_network(load_network_spec(RECOLETOS), DATA_DIR)
    assert sol.line.polyline.length_km == pytest.approx(8.723, abs=0.005)
    assert [n.spec.id for n in sol.nodes] == [
        "madrid-puerta-de-atocha",
        "paso-nuevos-ministerios-sol",
        "madrid-chamartin",
    ]
    assert sol.nodes[1].spec.kind == "referencia"
    assert {n.spec.id for n in sol.nodes} & {n.spec.id for n in otro.nodes} == {
        "madrid-puerta-de-atocha",
        "madrid-chamartin",
    }
    assert all(n.offset_m < 2 for n in sol.nodes)
    assert [(s.tracks, s.max_speed_kmh) for s in sol.segments] == [(2, 80), (2, 85)]
    assert [round(s.length_km, 1) for s in sol.segments] == [5.4, 3.4]


def entrada(paso: SegmentPass) -> float:
    assert paso.enter_s is not None and paso.exit_s is not None
    assert paso.enter_s < paso.exit_s and not paso.later_passes
    return paso.enter_s


def test_los_trenes_de_chamartin_a_atocha_se_reparten_sin_huecos_ni_duplicados() -> None:
    sol, otro = load_network_spec(SOL), load_network_spec(RECOLETOS)
    own = loaded_line(build_network(sol, DATA_DIR))
    files = RegionalFiles()
    cifras = {
        (11, 8): (185, 129),
        (11, 12): (183, 121),
        (11, 17): (185, 121),
        (12, 16): (137, 93),
        (12, 17): (134, 93),
        (12, 18): (134, 93),
        (12, 19): (130, 84),
    }
    seen = set()
    for spec in load_feeds(SOURCES):
        if spec.operator_id != "renfe":
            continue
        feed = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=files,
        )
        directos = select_trips_for_spec(feed, sol)
        con_paradas = select_trips_for_spec(feed, otro)
        if spec.retrieved_on <= dt.date(2026, 12, 19):
            key = spec.retrieved_on.month, spec.retrieved_on.day
            seen.add(key)
            assert (len(directos), len(con_paradas)) == cifras[key]
        ambos = {
            t.trip_id
            for t in feed.trips.values()
            if {ATOCHA, CHAMARTIN} <= {s.stop_id for s in t.stop_times}
        }
        assert Counter(t.trip_id for t in [*directos, *con_paradas]) == Counter(ambos)
        for t in con_paradas:
            ids = [s.stop_id for s in t.stop_times]
            i, j = sorted((ids.index(ATOCHA), ids.index(CHAMARTIN)))
            assert ids[i + 1 : j] == (
                ["18001", "18002"] if ids[i] == ATOCHA else ["18002", "18001"]
            )
        sentidos = set()
        for t in directos:
            ids = [s.stop_id for s in t.stop_times]
            i, j = ids.index(ATOCHA), ids.index(CHAMARTIN)
            assert abs(j - i) == 1
            sentidos.add(i < j)
            route = route_for_trip(sol, t)
            assert route is None
            calls = calls_for_trip(t, feed, sol, route=route)
            passes, status = resolve_passes(calls_on_line(calls, route), own.nodes, own.segments)
            assert status == "completa"
            passes.sort(key=entrada)
            tramos = [s.id for s in own.segments]
            assert [p.segment_id for p in passes] == (tramos if i < j else tramos[::-1])
            assert all(p.km_increasing == (i < j) and p.kind == "estimado" for p in passes)
            assert passes[0].exit_s == passes[1].enter_s
        assert sentidos == {False, True}
    assert seen == cifras.keys()
