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
            "enlace-cambiador-vilecha",
            "enlace-cambiador-clasificacion",
            "enlace-quintana-raneros",
            "lav-madrid-valladolid",
            "lav-venta-de-banos-burgos",
            "enlace-soto-de-cerrato",
            "ramal-magaz",
            "enlace-cambiador-villamuriel",
        )
    ]
    red = [loaded_line(build_network(q, DATA_DIR)) for q in lineas]
    via = red[0]
    segmentos = [s.id for s in via.segments]
    assert len(segmentos) == 19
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
    # Variantes y trenes-día por Vilecha, Clasificación y Quintana, respectivamente.
    enlaces = {
        (11, 8): ((108, 867), (39, 571), (53, 910)),
        (11, 12): ((99, 822), (37, 541), (51, 863)),
        (11, 17): ((99, 767), (37, 505), (51, 805)),
        (12, 16): ((70, 444), (25, 293), (37, 468)),
        (12, 17): ((70, 424), (25, 280), (37, 446)),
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
        regionales = {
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
        completos = [t for t in trenes[0] if t.train_number in regionales]
        local = {t.trip_id for t in completos}
        ibericos, rapida, asturias = ({t.trip_id for t in grupo} for grupo in trenes)
        assert not local & rapida
        elegidos = [list(select_trips_for_spec(feed, q)) for q in lineas[7:10]]
        vilecha, clasificacion, quintana = ({t.trip_id for t in grupo} for grupo in elegidos)
        assert not vilecha & quintana
        assert clasificacion < quintana
        assert rapida & asturias == vilecha
        assert rapida & ibericos == vilecha | clasificacion
        assert ibericos == local | vilecha | quintana
        assert {t.train_number for t in completos} == regionales
        for i, grupo in enumerate(elegidos):
            spec, ramal = lineas[7 + i], red[7 + i]
            assert (
                len(grupo),
                sum(len(feed.service_dates[t.service_id]) for t in grupo),
            ) == enlaces[clave][i]
            assert (
                sum(referencia in feed.service_dates[t.service_id] for t in grupo) == (12, 8, 13)[i]
            )
            zonas = {s.id for s in ramal.segments}
            ambos = set()
            for tren in grupo:
                ruta = route_for_trip(spec, tren)
                paradas = calls_for_trip(
                    tren, feed, spec, nodes=ramal.nodes, others=red, route=ruta
                )
                pasos, estado = resolve_passes(
                    calls_on_line(paradas, ruta),
                    ramal.nodes,
                    ramal.segments,
                    (),
                    link_far_node(ramal, red),
                )
                assert estado == "completa" and Counter(p.segment_id for p in pasos) == Counter(
                    zonas
                )
                assert all(not p.later_passes for p in pasos)
                (sentido,) = {p.km_increasing for p in pasos}
                ambos.add(sentido)
            assert ambos == {True, False}
        assert (
            len(local),
            len(local & asturias),
            sum(len(feed.service_dates[t.service_id]) for t in completos),
        ) == ediciones[clave]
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
            if tren.trip_id in vilecha:
                cubiertos = segmentos[-5:]
            elif tren.trip_id in clasificacion:
                cubiertos = segmentos[-3:-2]
            elif tren.trip_id in local:
                cubiertos = segmentos
            else:
                cubiertos = segmentos[-3:]
            assert Counter(p.segment_id for p in pasos) == Counter(cubiertos)
            regresos = {p.segment_id for p in pasos if p.later_passes}
            assert regresos == (set(segmentos[-3:]) if tren.train_number == "12602" else set())
            for paso in pasos:
                if paso.later_passes:
                    (segundo,) = paso.later_passes
                    assert segundo.km_increasing is not None
                    assert segundo.km_increasing != paso.km_increasing
                    assert paso.exit_s is not None and segundo.enter_s is not None
                    assert paso.exit_s <= segundo.enter_s
            # Para el 12602 se toma el sentido en la parte de Sahagún. El acceso
            # a los andenes se recorre una vez en cada sentido en el mismo viaje.
            (sentido,) = {p.km_increasing for p in pasos if p.segment_id not in regresos}
            assert sentido is not None
            for paso in pasos:
                if paso.segment_id in regresos:
                    assert [visita.km_increasing for visita in paso.visits] == [True, False]
            if tren.trip_id in local and referencia in feed.service_dates[tren.service_id]:
                sentidos[sentido] += 1
        if clave == (12, 17):
            assert sentidos == {True: 4, False: 4}
    assert vistos == set(ediciones)
