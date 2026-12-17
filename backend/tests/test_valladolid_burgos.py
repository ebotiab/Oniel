"""Una estación en común no convierte en equivalentes las líneas de Burgos."""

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


def test_las_tres_rutas_de_valladolid_a_burgos_y_los_dos_pasos_por_villalobon() -> None:
    lineas = [
        load_network_spec(DATA_DIR / ("curated/" + n + ".json"))
        for n in (
            "valladolid-burgos",
            "venta-de-banos-palencia",
            "ramal-magaz",
            "lav-venta-de-banos-burgos",
            "lav-valladolid-leon",
            "palencia-santander",
            "madrid-avila-valladolid",
            "burgos-miranda-vitoria",
        )
    ]
    red = [loaded_line(build_network(q, DATA_DIR)) for q in lineas]
    referencia = dt.date(2026, 12, 18)
    ediciones = {
        (11, 8): ((224, 3584), (187, 3122), (14, 361)),
        (11, 12): ((216, 3395), (183, 2955), (14, 338)),
        (11, 17): ((221, 3328), (188, 2918), (17, 396)),
        (12, 16): ((182, 1930), (160, 1690), (22, 230)),
        (12, 17): ((192, 1826), (168, 1598), (20, 218)),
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
        por_linea = [list(select_trips_for_spec(feed, q)) for q in lineas[:5]]
        por_100, por_130, por_164, por_080, por_084 = (
            {t.trip_id for t in grupo} for grupo in por_linea
        )
        assert not (por_100 | por_130 | por_164) & (por_080 | por_084)
        assert por_164 <= por_100 & por_130
        assert {t.train_number for t in por_linea[0]} >= {"00631", "00632", "37631", "37632"}
        assert {t.train_number for t in por_linea[3]} >= {"37167", "37267", "37086", "37186"}
        for i, grupo in enumerate(por_linea[:3]):
            linea = lineas[i]
            via = red[i]
            assert (
                len(grupo),
                sum(len(feed.service_dates[t.service_id]) for t in grupo),
            ) == ediciones[clave][i]
            ids = [s.id for s in via.segments]
            recuento: Counter[str] = Counter()
            for tren in grupo:
                ruta = route_for_trip(linea, tren)
                paradas = calls_for_trip(tren, feed, linea, nodes=via.nodes, others=red, route=ruta)
                pasos, estado = resolve_passes(
                    calls_on_line(paradas, ruta),
                    via.nodes,
                    via.segments,
                    (),
                    link_far_node(via, red),
                )
                assert estado == "completa", tren.trip_id
                cantidad = {p.segment_id: 1 + len(p.later_passes) for p in pasos}
                if tren.trip_id in por_164:
                    # Desde Valladolid entra por Venta de Baños, vuelve de Palencia y
                    # sale hacia Magaz. La vía directa de Venta a Magaz queda libre.
                    assert [cantidad.get(k, 0) for k in ids] == (
                        [1] * 7 + [0] + [1] * 4,
                        [1, 2, 2],
                        [1, 1],
                    )[i]
                else:
                    assert all(v == 1 for v in cantidad.values())
                if referencia in feed.service_dates[tren.service_id]:
                    recuento.update(cantidad)
            if clave == (12, 17):
                assert [recuento[k] for k in ids] == (
                    [52] + [50] * 6 + [5] + [11] * 4,
                    [44, 50, 50],
                    [6, 6],
                )[i]
        if clave == (12, 17):
            assert {t.train_number for t in por_linea[2]} == {
                "18010",
                "18012",
                "18014",
                "18061",
                "18063",
                "18065",
            }
    assert vistos == set(ediciones)
