"""Geometría, lados de las agujas y circulaciones fechadas de la 842."""

from __future__ import annotations

import csv
import datetime as dt
import gzip
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo

import pytest
from conftest import CONXO_SPEC, DATA_DIR, EJE_ATLANTICO_SPEC, LAV_SANTIAGO_SPEC

from oniel.geo import haversine_km
from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_network_spec, load_sources


def test_la_842_une_las_agujas_sin_duplicar_el_acceso_compartido() -> None:
    enlace, ourense, eje = (
        build_network(load_network_spec(path), DATA_DIR)
        for path in (CONXO_SPEC, LAV_SANTIAGO_SPEC, EJE_ATLANTICO_SPEC)
    )
    assert enlace.spec.line.link_of == eje.spec.line.id
    assert enlace.spec.line.link_reversal_at == "santiago"
    assert all(n.spec.shared and n.spec.kind == "bifurcacion" for n in enlace.nodes)
    assert len(enlace.segments) == 1
    tramo = enlace.segments[0]
    assert len(tramo.coords) == 32
    assert (tramo.tracks, tramo.max_speed_kmh, enlace.spec.line.gauge_mm) == (1, 50, 1668)
    assert tramo.length_km == pytest.approx(1.011, abs=0.001)
    assert enlace.spec.line.reference_length_km == 1.054
    for node, madre, km in ((enlace.nodes[0], ourense, 85.701), (enlace.nodes[-1], eje, 63.568)):
        propietario = madre.node(node.spec.id)
        assert propietario.spec.position == node.spec.position
        assert propietario.km == pytest.approx(km, abs=0.001)
        assert propietario.offset_m < 5
    assert ourense.node("bif-conxo").km - ourense.node("bif-a-grandeira").km == pytest.approx(
        0.735, abs=0.001
    )
    assert not any(c.id == enlace.spec.line.id for c in ourense.spec.connections)
    for madre, km in ((ourense, 88.001), (eje, 155.252)):
        assert sum(t.length_km for t in madre.segments) == pytest.approx(km, abs=0.001)


NUMEROS = {"04515", "04384"}
PARADAS = ["17000", "30200", "22100", "23008", "23004", "08223"]


def _ediciones() -> list[str]:
    return sorted(p.name for p in (DATA_DIR / "raw/renfe").glob("google_transit_av_ld_md_*.zip"))


@pytest.mark.parametrize("edicion", _ediciones())
def test_los_dos_ave_pasan_por_conxo_en_todas_las_ediciones(edicion: str) -> None:
    spec = load_network_spec(CONXO_SPEC)
    feed = read_feed(DATA_DIR / "raw/renfe" / edicion)
    trenes = [t for t in feed.trips.values() if t.train_number in NUMEROS]
    assert {t.train_number for t in trenes} == NUMEROS
    assert {t.trip_id for t in select_trips_for_spec(feed, spec)} == {t.trip_id for t in trenes}
    oferta: Counter[tuple[str, dt.date]] = Counter()
    for tren in trenes:
        ida = tren.train_number == "04515"
        assert [s.stop_id for s in tren.stop_times] == (PARADAS if ida else PARADAS[::-1])
        ruta = route_for_trip(spec, tren)
        assert ruta is not None
        assert ruta.first_stop_id == ("22100" if ida else "23008")
        assert ruta.override.observations is None
        oferta.update((tren.train_number, d) for d in feed.service_dates[tren.service_id])
    assert set(oferta.values()) == {1}


@pytest.mark.parametrize(
    ("fecha", "con_parada"), [("08", (29, 18)), ("12", (28, 17)), ("17", (28, 17))]
)
def test_los_trenes_que_paran_en_santiago_no_usan_el_enlace(
    fecha: str, con_parada: tuple[int, int]
) -> None:
    spec = load_network_spec(CONXO_SPEC)
    feed = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_2026-11-{fecha}.zip")
    en_santiago: Counter[bool] = Counter()
    for trip in feed.trips.values():
        ids = [s.stop_id for s in trip.stop_times]
        if {"22100", "31400", "08223"} <= set(ids):
            en_santiago[ids.index("22100") < ids.index("08223")] += 1
            assert route_for_trip(spec, trip) is None
    assert (en_santiago[True], en_santiago[False]) == con_parada


def test_las_posiciones_quedan_en_el_enlace_y_nunca_en_la_estacion() -> None:
    enlace, *vecinas = (
        build_network(load_network_spec(path), DATA_DIR)
        for path in (CONXO_SPEC, LAV_SANTIAGO_SPEC, EJE_ATLANTICO_SPEC)
    )
    estacion = vecinas[0].node("santiago").spec.position
    fuente = next(
        s
        for s in load_sources(DATA_DIR / "curated/sources.json")
        if s.id == "renfe-conxo-valfiguer-20261223"
    )
    assert fuente.file
    viajes: dict[tuple[str, str], list[float]] = defaultdict(list)
    with gzip.open(DATA_DIR / fuente.file, "rt", encoding="utf-8") as fichero:
        for fila in csv.DictReader(fichero):
            punto = float(fila["lon"]), float(fila["lat"])
            assert estacion.lon is not None and estacion.lat is not None
            assert haversine_km(punto, (estacion.lon, estacion.lat)) > 0.3
            dia = dt.datetime.fromtimestamp(int(fila["reported_at"]), ZoneInfo("Europe/Madrid"))
            otras = min(v.line.polyline.project(punto).offset_m for v in vecinas)
            if otras > 50:
                viajes[fila["trip_id"][:5], f"{dia:%m-%d}"].append(
                    enlace.line.polyline.project(punto).offset_m
                )
    # Las posiciones vienen ajustadas al eje de Adif, que en la curva se separa del de
    # OpenStreetMap. Ninguna otra vía pasa entre las dos ramas.
    assert len(viajes) == 69
    assert Counter(tren for tren, _ in viajes) == {"04384": 39, "04515": 30}
    assert max(min(d) for d in viajes.values()) < 85


def test_el_permiso_solo_vale_entre_los_brazos_de_santiago() -> None:
    from oniel.domain.schemas import NetworkIndexOut, SegmentOut
    from oniel.routing.graph import build_graph, find_routes
    from oniel.routing.scenario import Scenario

    index = NetworkIndexOut.model_validate_json(
        (DATA_DIR.parents[1] / "frontend/public/data/index.json").read_bytes()
    )
    segments = [SegmentOut(id=f.id, **f.properties) for f in index.segment_features.features]
    graph = build_graph(index.lines, index.nodes, segments, index.turns)
    enlace = "enlace-conxo:bif-conxo:bif-rio-sar"
    desvio = "monforte-lugo-coruna:sarria:pedrelo-celtigos"
    mino = "ourense-vigo-guixar:ourense:barbantes"
    for aguja, brazo, otro in (
        ("bif-conxo", "lav-ourense-santiago:bif-conxo:santiago", "bif-rio-sar"),
        ("bif-rio-sar", "eje-atlantico:santiago:bif-rio-sar", "bif-conxo"),
    ):
        for a, b in ((aguja, "santiago"), ("santiago", aguja)):
            # La otra aguja no permite dar la vuelta por el enlace.
            # Solo quedan los rodeos de Redondela y A Coruña.
            vueltas = find_routes(graph, a, b, Scenario(closures=[brazo]))
            por_redondela = [r for r in vueltas if mino in r.segment_ids]
            por_lugo = [r for r in vueltas if desvio in r.segment_ids]
            assert len(vueltas) == 10
            assert len(por_redondela) == 8
            assert all(r.reverse_node_ids == ["redondela"] for r in por_redondela)
            assert all(brazo not in r.segment_ids for r in vueltas)
            assert all(r.reverse_node_ids == ["a-coruna"] for r in por_lugo)
            assert [r.length_km for r in por_lugo] == (
                [380.7, 422.1] if aguja == "bif-conxo" else [381.7, 423.2]
            )
            assert all((enlace in r.segment_ids) == (aguja == "bif-rio-sar") for r in por_lugo)
            for tramo, resto in [(desvio, por_redondela), (mino, por_lugo)]:
                assert find_routes(graph, a, b, Scenario(closures=[brazo, tramo])) == resto
            assert find_routes(graph, a, b, Scenario(closures=[brazo, desvio, mino])) == []
        assert [r.segment_ids for r in find_routes(graph, aguja, otro)] == [[enlace]]
    sin_permiso = [
        line.model_copy(update={"link_reversal_at": None}) if line.id == "enlace-conxo" else line
        for line in index.lines
    ]
    ordinario = build_graph(sin_permiso, index.nodes, segments, index.turns)
    for a, b in (("ourense", "vigo-urzaiz"), ("vigo-urzaiz", "ourense")):
        giros = ["redondela", "arcade"] if a == "ourense" else ["arcade", "redondela"]
        rutas = find_routes(graph, a, b)
        assert [(r.length_km, r.time_min, r.reverse_node_ids) for r in rutas] == [
            (146.0, 57, giros),
            (178.4, 51, []),
            (178.6, 53, []),
            (180.3, 56, []),
            (180.5, 58, []),
            (181.8, 54, ["santiago"]),
            (182.0, 56, ["santiago"]),
            (183.7, 59, ["santiago"]),
            (183.9, 61, ["santiago"]),
            (219.9, 95, []),
            (220.1, 96, []),
            (221.7, 99, []),
        ]
        # El límite es de doce. Al quitar las cuatro inversiones de Santiago,
        # se ve también el camino por O Carballiño, Padrón y Portela.
        directas = find_routes(ordinario, a, b)
        assert directas[:-1] == [r for r in rutas if "santiago" not in r.reverse_node_ids]
        ultima = directas[-1]
        assert (ultima.length_km, ultima.time_min, ultima.reverse_node_ids) == (221.9, 101, [])
        assert {"conv-ourense-santiago", "angueira-vilagarcia", "faxil-san-amaro"} <= set(
            ultima.line_ids
        )
        assert find_routes(ordinario, a, b, Scenario(closures=[enlace])) == [rutas[0]]
        # Con el Miño cortado tampoco se pasa por Santiago sin permiso de inversión.
        vueltas = find_routes(ordinario, a, b, Scenario(closures=[enlace, mino]))
        assert [r.length_km for r in vueltas] == [388.8, 389.0, 390.6, 390.9]
        for vuelta in vueltas:
            assert vuelta.reverse_node_ids == ["a-coruna"]
            assert desvio in vuelta.segment_ids and enlace not in vuelta.segment_ids
        assert find_routes(ordinario, a, b, Scenario(closures=[enlace, mino, desvio])) == []
