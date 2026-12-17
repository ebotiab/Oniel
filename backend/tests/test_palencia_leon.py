"""La línea 130 por Sahagún y la vía de alta velocidad a León."""

from __future__ import annotations

import datetime as dt
from collections import Counter

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import (
    calls_for_trip,
    calls_on_line,
    link_far_node,
    route_for_trip,
    select_trips_for_spec,
)
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import resolve_passes
from oniel.validate import loaded_line


def test_por_sahagun_hasta_leon_sin_desviar_los_regionales_a_la_lav() -> None:
    lineas = [
        load_network_spec(DATA_DIR / ("curated/" + n + ".json"))
        for n in (
            "palencia-leon",
            "lav-valladolid-leon",
            "leon-oviedo-gijon",
            "venta-de-banos-palencia",
            "palencia-santander",
            "madrid-avila-valladolid",
            "valladolid-burgos",
        )
    ]
    red = [loaded_line(build_network(q, DATA_DIR)) for q in lineas]
    via = red[0]
    segmentos = [s.id for s in via.segments]
    assert len(segmentos) == 18
    assert segmentos[8] == "palencia-leon:sahagun:el-burgo-ranero"
    referencia = dt.date(2026, 12, 18)
    # Variantes, variantes que continúan por el puerto de Pajares y días de tren.
    ediciones = {
        (11, 8): (46, 19, 625),
        (11, 12): (45, 18, 593),
        (11, 17): (45, 18, 553),
        (12, 16): (36, 13, 321),
        (12, 17): (34, 12, 304),
    }
    fuentes = RegionalFiles()
    vistos = set()
    for fichero in load_feeds(SOURCES):
        if fichero.operator_id != "renfe" or fichero.retrieved_on > dt.date(2026, 12, 17):
            continue
        clave = fichero.retrieved_on.month, fichero.retrieved_on.day
        vistos.add(clave)
        feed = read_feed(
            DATA_DIR / fichero.file,
            trip_changes=fichero.trip_changes,
            active_from=fichero.active_from,
            regional_files=fuentes,
        )
        trenes = [list(select_trips_for_spec(feed, q)) for q in lineas[:3]]
        local, rapida, asturias = ({t.trip_id for t in grupo} for grupo in trenes)
        assert not local & rapida
        assert (
            len(local),
            len(local & asturias),
            sum(len(feed.service_dates[t.service_id]) for t in trenes[0]),
        ) == ediciones[clave]
        assert {t.train_number for t in trenes[0]} == {
            "12100",
            "12101",
            "12602",
            "18002",
            "18003",
            "18005",
            "18006",
            "18214",
            "18215",
        }
        sentidos: Counter[bool] = Counter()
        for tren in trenes[0]:
            ruta = route_for_trip(lineas[0], tren)
            paradas = calls_for_trip(tren, feed, lineas[0], nodes=via.nodes, others=red, route=ruta)
            pasos, estado = resolve_passes(
                calls_on_line(paradas, ruta),
                via.nodes,
                via.segments,
                (),
                link_far_node(via, red),
            )
            assert estado == "completa", tren.trip_id
            assert Counter(p.segment_id for p in pasos) == Counter(segmentos)
            assert all(not p.later_passes for p in pasos)
            (sentido,) = {p.km_increasing for p in pasos}
            assert sentido is not None
            if referencia in feed.service_dates[tren.service_id]:
                sentidos[sentido] += 1
        if clave == (12, 17):
            assert sentidos == {True: 4, False: 4}
    assert vistos == set(ediciones)
