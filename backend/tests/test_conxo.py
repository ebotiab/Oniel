"""Geometría, lados de las agujas y circulaciones fechadas de la 842."""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from pathlib import Path

import pytest
from conftest import CONXO_SPEC, DATA_DIR, EJE_ATLANTICO_SPEC, LAV_SANTIAGO_SPEC

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_network_spec, load_sources

NOVIEMBRE = dt.date(2026, 11, 17)
DICIEMBRE = dt.date(2026, 12, 11)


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


@pytest.mark.parametrize(
    ("fecha", "con_parada"), [("08", (29, 18)), ("12", (28, 17)), ("17", (28, 17))]
)
def test_ediciones_de_renfe_y_vigencia_de_las_posiciones(
    fecha: str, con_parada: tuple[int, int]
) -> None:
    spec = load_network_spec(CONXO_SPEC)
    feed = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_2026-11-{fecha}.zip")
    candidatas = select_trips_for_spec(feed, spec, include_unconfirmed=True)
    assert Counter(t.train_number for t in candidatas) == {"04515": 6, "04384": 4}
    en_santiago: Counter[bool] = Counter()
    for trip in feed.trips.values():
        ids = [s.stop_id for s in trip.stop_times]
        if {"22100", "31400", "08223"} <= set(ids):
            en_santiago[ids.index("22100") < ids.index("08223")] += 1
    assert (en_santiago[True], en_santiago[False]) == con_parada
    observados = select_trips_for_spec(feed, spec)
    fuentes = {s.id: s for s in load_sources(DATA_DIR / "curated/sources.json")}
    esperados = {
        (r.train_number, r.date): r.source_id
        for r in spec.route_overrides[0].observations or ()
        if feed.feed_start <= r.date <= feed.feed_end
    }
    hallados: dict[tuple[str, dt.date], str] = {}
    for trip in observados:
        regla = route_for_trip(spec, trip)
        assert regla is not None
        dias = feed.service_dates[trip.service_id]
        fuentes_viaje = regla.observed_sources(trip, dias, "renfe")
        assert fuentes_viaje
        for dia, fuente in fuentes_viaje.items():
            clave = (trip.train_number, dia)
            assert clave not in hallados
            hallados[clave] = fuente
        assert regla.observed_sources(trip, dias, "ouigo") == {}
        assert regla.observed_sources(trip, {dt.date(2026, 12, 10)}, "renfe") == {}
        assert regla.observed_sources(trip, {DICIEMBRE}, "renfe") == {
            DICIEMBRE: "renfe-conxo-valfiguer-20261220"
        }
        if NOVIEMBRE not in fuentes_viaje:
            continue
        assert fuentes_viaje[NOVIEMBRE] == f"renfe-conxo-{trip.train_number}"
        assert regla.first_stop_id == ("22100" if trip.train_number == "04515" else "23008")
        fichero = fuentes[f"renfe-conxo-{trip.train_number}"].file
        assert fichero
        captura = json.loads((DATA_DIR / Path(fichero)).read_text())
        registro = next(r for r in captura["tr"] if r[0] == trip.train_number)
        assert captura["f"][:10] == NOVIEMBRE.isoformat()
        assert registro[1:3] == (
            [4285663, -854723] if trip.train_number == "04515" else [4285580, -854557]
        )

    assert hallados == esperados
    assert {n for n, d in hallados if d == NOVIEMBRE} == {"04515", "04384"}
    assert {n for n, d in hallados if d == DICIEMBRE} == {"04515", "04384"}


@pytest.mark.parametrize("edicion", [16, 17, 18, 19, 22])
def test_cada_edicion_conserva_solo_los_pasos_de_sus_dias(edicion: int) -> None:
    spec = load_network_spec(CONXO_SPEC)
    feed = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_2026-12-{edicion}.zip")
    numeros = {"04515", "04384"}
    ids = ["17000", "30200", "22100", "23008", "23004", "08223"]
    oferta: Counter[tuple[str, dt.date]] = Counter()
    for t in feed.trips.values():
        if t.train_number in numeros:
            assert [s.stop_id for s in t.stop_times] == (
                ids if t.train_number == "04515" else ids[::-1]
            )
            oferta.update((t.train_number, d) for d in feed.service_dates[t.service_id])
    assert oferta and set(oferta.values()) == {1}
    conocidos: Counter[tuple[str, dt.date]] = Counter()
    for t in select_trips_for_spec(feed, spec):
        ruta = route_for_trip(spec, t)
        assert ruta is not None
        fuentes = ruta.observed_sources(t, feed.service_dates[t.service_id], "renfe")
        for fecha, fuente in fuentes.items():
            if fecha <= dt.date(2026, 12, 19):
                assert fuente == "renfe-conxo-valfiguer-20261220"
            elif fecha <= dt.date(2026, 12, 21):
                assert fuente == "renfe-conxo-valfiguer-20261222"
            else:
                assert fuente == f"renfe-conxo-{t.train_number}-20261222"
        conocidos.update((t.train_number, d) for d in fuentes)
    esperados = Counter((n, dt.date(2026, 12, d)) for n in numeros for d in range(edicion - 1, 20))
    if edicion < 22:
        esperados["04384", dt.date(2026, 12, 20)] = 1
        # calendar_dates excluye el 04515 el domingo 20.
        assert oferta["04515", dt.date(2026, 12, 20)] == 0
        assert conocidos["04515", dt.date(2026, 12, 20)] == 0
    for n in numeros:
        assert oferta[n, dt.date(2026, 12, 21)] == 1
        esperados[n, dt.date(2026, 12, 21)] = 1
        assert oferta[n, dt.date(2026, 12, 22)] == 1
        assert conocidos[n, dt.date(2026, 12, 22)] == 1
        esperados[n, dt.date(2026, 12, 22)] = 1
        assert oferta[n, dt.date(2026, 12, 23)] == 1
        assert conocidos[n, dt.date(2026, 12, 23)] == 0
    assert conocidos == esperados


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
