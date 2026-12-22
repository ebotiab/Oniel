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
from oniel.network.build import BuiltNetwork, build_network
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
            "enlace-cambiador-burgos",
            "enlace-cambiador-villamuriel",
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
        # La 136 solo une los trenes que usan tanto la 080 como el acceso a Miranda.
        # Los de la convencional de Valladolid ya llegan en ancho ibérico.
        hacia_miranda = list(select_trips_for_spec(feed, lineas[7]))
        por_burgos = list(select_trips_for_spec(feed, lineas[-2]))
        ids_cambio = {t.trip_id for t in por_burgos}
        assert ids_cambio == por_080.intersection(t.trip_id for t in hacia_miranda)
        assert not ids_cambio.intersection(por_100)
        assert (
            len(por_burgos),
            len({t.train_number for t in por_burgos}),
            sum(len(feed.service_dates[t.service_id]) for t in por_burgos),
        ) == {
            (11, 8): (99, 19, 1141),
            (11, 12): (96, 19, 1080),
            (11, 17): (94, 19, 1008),
            (12, 16): (68, 20, 588),
            (12, 17): (68, 20, 568),
        }[clave]
        for j, trenes in ((7, hacia_miranda), (-2, por_burgos)):
            principal = red[j]
            segmentos = [s.id for s in principal.segments]
            cuenta: Counter[str] = Counter()
            for tren in trenes:
                ruta = route_for_trip(lineas[j], tren)
                llamadas = calls_for_trip(
                    tren, feed, lineas[j], nodes=principal.nodes, others=red, route=ruta
                )
                pasos, estado = resolve_passes(
                    calls_on_line(llamadas, ruta),
                    principal.nodes,
                    principal.segments,
                    (),
                    link_far_node(principal, red),
                )
                assert estado == "completa", tren.trip_id
                segmentos_usados = {p.segment_id for p in pasos}
                if j == -2:
                    assert segmentos_usados == set(segmentos)
                    assert len(segmentos) == 4
                elif tren.trip_id in ids_cambio:
                    assert segmentos[0] not in segmentos_usados
                    assert segmentos[1] in segmentos_usados
                elif tren.trip_id in por_100:
                    assert segmentos[0] in segmentos_usados
                if referencia in feed.service_dates[tren.service_id]:
                    cuenta.update(segmentos_usados)
            if clave == (12, 17):
                assert [cuenta[s] for s in segmentos] == (
                    [16] * 4 if j == -2 else [13] + [29] * 4 + [31] * 4
                )
        cambio = list(select_trips_for_spec(feed, lineas[-1]))
        villamuriel = {t.trip_id for t in cambio}
        assert (len(cambio), sum(len(feed.service_dates[t.service_id]) for t in cambio)) == {
            (11, 8): (45, 608),
            (11, 12): (44, 578),
            (11, 17): (44, 538),
            (12, 16): (32, 308),
            (12, 17): (32, 298),
        }[clave]
        assert not por_100 & (por_080 | por_084)
        assert (por_130 | por_164) & (por_080 | por_084) == villamuriel
        assert villamuriel == por_130 & por_164 & por_084
        assert not por_080 & villamuriel
        if clave == (12, 17):
            por_dia = {
                (t.train_number, dia): t.stop_times
                for t in cambio
                for dia in feed.service_dates[t.service_id]
            }
            # Dos ofertas para el mismo horario entre Valladolid y Santander. Solo
            # en la terminal de la oferta corta se omite la hora de continuación.
            for corto, largo in (("37072", "04072"), ("37193", "04193")):
                dias = {d for n, d in por_dia if n == corto}
                assert len(dias) == 37
                for d in dias:
                    local = por_dia[corto, d]
                    todo = por_dia[largo, d]
                    compartido = todo[: len(local)] if corto == "37072" else todo[-len(local) :]
                    assert [s.stop_id for s in local] == [s.stop_id for s in compartido]
                    assert [s.departure_s for s in local[:-1]] == [
                        s.departure_s for s in compartido[:-1]
                    ]
                    assert [s.arrival_s for s in local[1:]] == [s.arrival_s for s in compartido[1:]]
        assert por_164 - villamuriel <= por_100 & por_130
        assert {t.train_number for t in por_linea[0]} >= {"00631", "00632", "37631", "37632"}
        assert {t.train_number for t in por_linea[3]} >= {"37167", "37267", "37086", "37186"}
        for i, grupo in enumerate(por_linea[:3]):
            linea = lineas[i]
            via = red[i]
            sin_cambio = [t for t in grupo if t.trip_id not in villamuriel]
            assert (
                len(sin_cambio),
                sum(len(feed.service_dates[t.service_id]) for t in sin_cambio),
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
                if tren.trip_id in villamuriel:
                    assert i in (1, 2)
                    assert [cantidad.get(k, 0) for k in ids] == ([0, 1, 1] if i == 1 else [1, 0])
                elif tren.trip_id in por_164:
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
                    [44, 59, 59],
                    [15, 6],
                )[i]
        if clave == (12, 17):
            assert {t.train_number for t in por_linea[2] if t.trip_id not in villamuriel} == {
                "18010",
                "18012",
                "18014",
                "18061",
                "18063",
                "18065",
            }
    assert vistos == set(ediciones)


def test_la_linea_100_atraviesa_el_anden_de_valladolid_sin_saltar_a_la_080() -> None:
    def red(linea: str) -> BuiltNetwork:
        return build_network(load_network_spec(DATA_DIR / f"curated/{linea}.json"), DATA_DIR)

    llegada = red("madrid-avila-valladolid").segments[-1]
    salida = red("valladolid-burgos").segments[0]
    parada = (-4.7268608, 41.6418742)
    assert llegada.coords[-1] == salida.coords[0] == parada
    assert salida.coords[1:6] == [
        (-4.7260222, 41.642164),
        (-4.7257365, 41.6422714),
        (-4.7250995, 41.6425108),
        (-4.7232958, 41.6431323),
        (-4.7228394, 41.6433142),
    ]
    assert salida.source_id == "adif-tramos-v68"
    assert salida.other_geometry_source_ids == ["osm-way-1284411034", "osm-way-1284411035"]
    assert round(salida.length_km, 3) == 2.909
    # La máxima del mapa de Adif y la velocidad de las vías con dato son distintas.
    assert salida.max_speed_kmh == 160
    assert salida.typical_speed_kmh == 90
    assert red("lav-madrid-valladolid").segments[-1].coords[-1] != parada
    assert red("lav-valladolid-leon").segments[0].coords[0] != parada
