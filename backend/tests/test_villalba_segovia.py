"""La 110 comparte el acceso a Madrid y tiene servicios con cabecera en Cercedilla."""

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


def test_los_regionales_de_segovia_no_duplican_el_tramo_de_madrid_ni_usan_la_via_estrecha() -> None:
    linea = load_network_spec(DATA_DIR / "curated/villalba-segovia.json")
    red = loaded_line(build_network(linea, DATA_DIR))
    acceso = load_network_spec(DATA_DIR / "curated/madrid-avila-valladolid.json")
    tunel = load_network_spec(DATA_DIR / "curated/enlace-atocha-chamartin.json")
    ediciones = {
        (11, 8): (103, 611, 10),
        (11, 12): (94, 584, 9),
        (11, 17): (94, 544, 9),
        (12, 16): (72, 322, 6),
        (12, 17): (72, 300, 6),
    }
    vistas = set()
    fuentes = RegionalFiles()
    for spec in load_feeds(SOURCES):
        if spec.operator_id != "renfe" or spec.retrieved_on > dt.date(2026, 12, 17):
            continue
        clave = spec.retrieved_on.month, spec.retrieved_on.day
        vistas.add(clave)
        variantes, dias, cortos = ediciones[clave]
        feed = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=fuentes,
        )
        trenes = list(select_trips_for_spec(feed, linea))
        assert len(trenes) == variantes
        assert {t.train_number for t in trenes} == {str(i) for i in range(17120, 17137)} | {"17139"}
        por_villalba = {t.trip_id for t in select_trips_for_spec(feed, acceso)}
        por_recoletos = {t.trip_id for t in select_trips_for_spec(feed, tunel)}
        jornadas: Counter[tuple[str, dt.date]] = Counter()
        desde_cercedilla = 0
        sentidos = set()
        for tren in trenes:
            a = tren.stop_times[0].stop_id
            b = tren.stop_times[-1].stop_id
            assert tren.product == "Regional"
            assert "12100" in {a, b}
            sentidos.add((a, b))
            corto = "12006" in {a, b}
            assert (tren.trip_id in por_villalba) == (not corto)
            assert (tren.trip_id in por_recoletos) == (not corto)
            if corto:
                desde_cercedilla += 1
                assert tren.train_number in {"17121", "17136"}
            jornadas.update((tren.train_number, d) for d in feed.service_dates[tren.service_id])
            recorrido = route_for_trip(linea, tren)
            paradas = calls_for_trip(tren, feed, linea, route=recorrido)
            assert all(p.node_id or p.exit_node_ids for p in paradas)
            pasos, estado = resolve_passes(
                calls_on_line(paradas, recorrido), red.nodes, red.segments
            )
            assert estado == "completa"
            tramos = red.segments[5:] if corto else red.segments
            assert len(pasos) == (9 if corto else 14)
            assert all(p.km_increasing == (b == "12100") and not p.later_passes for p in pasos)
            assert {p.segment_id for p in pasos} == {s.id for s in tramos}
        assert sentidos == {
            ("12006", "12100"),
            ("12100", "12006"),
            ("18000", "12100"),
            ("12100", "18000"),
        }
        assert (desde_cercedilla, len(jornadas)) == (cortos, dias)
        assert set(jornadas.values()) == {1}
    assert vistas == ediciones.keys()
