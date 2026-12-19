"""Perales evita la inversión de Madrid en los AVE directos entre el sur y el noreste."""

from collections import Counter
from datetime import date

import pytest
from conftest import DATA_DIR

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import calls_for_trip, link_far_node, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

ENLACE = "enlace-perales-del-rio"
VALLECAS = "bif-vallecas-av"
GAVILANES = "bif-los-gavilanes"
ATOCHA = "madrid-puerta-de-atocha"
BARCELONA = "lav-madrid-barcelona"
SEVILLA = "lav-madrid-sevilla"
TRAMO = f"{ENLACE}:{VALLECAS}:{GAVILANES}"


def construir(id: str) -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / "curated" / f"{id}.json"), DATA_DIR)


def test_las_agujas_se_comparten_con_las_dos_lineas_principales(built: BuiltNetwork) -> None:
    curva = construir(ENLACE)
    assert curva.spec.line.link_of == BARCELONA
    assert curva.spec.line.link_reversal_at == ATOCHA
    assert curva.spec.line.reference_length_km == 5.552
    (segmento,) = curva.segments
    assert segmento.id == TRAMO
    assert (segmento.tracks, segmento.max_speed_kmh) == (2, 160)
    assert segmento.length_km == pytest.approx(5.420, abs=0.001)
    for id, linea, extremo, km in [
        (VALLECAS, construir(BARCELONA), 0, 12.271),
        (GAVILANES, built, -1, 13.354),
    ]:
        punto = linea.node(id)
        assert not punto.spec.shared and curva.node(id).spec.shared
        assert punto.km == pytest.approx(km, abs=0.001)
        assert haversine_km(segmento.coords[extremo], (punto.lon, punto.lat)) < 0.001
        assert not any(c.node_id == id for c in linea.spec.connections)


def test_los_dos_patrones_del_ave_sin_parada_en_atocha_y_el_ouigo_que_si_para(
    built: BuiltNetwork, feed: GtfsFeed, ouigo_feed: GtfsFeed
) -> None:
    curva = construir(ENLACE)
    propia = loaded_line(curva)
    vecinas = [
        loaded_line(c)
        for c in [
            construir(BARCELONA),
            built,
            construir("lav-cordoba-malaga"),
            construir("lav-antequera-granada"),
        ]
    ]
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in curva.segments]
    assert not select_trips_for_spec(ouigo_feed, curva.spec)
    directos = select_trips_for_spec(feed, curva.spec)
    assert len(directos) == 16
    numeros: Counter[str] = Counter()
    sentidos: Counter[tuple[str, bool]] = Counter()
    for tren in directos:
        codigos = [c.stop_id for c in tren.stop_times]
        assert "60000" not in codigos
        i = codigos.index("04040")
        sur = "37200" if "37200" in codigos else "50500"
        j = codigos.index(sur)
        assert abs(i - j) == 1
        llamadas = calls_for_trip(tren, feed, curva.spec, nodes=propia.nodes, others=vecinas)
        pasos, estado = resolve_passes(
            llamadas, propia.nodes, tramos, link_far_node=link_far_node(propia, vecinas)
        )
        assert estado == "completa"
        (paso,) = pasos
        assert paso.km_increasing == (i < j)
        assert paso.kind == "estimado" and "línea recta" not in paso.basis
        assert "Zaragoza Delicias" in paso.basis
        assert ("Ciudad Real" if sur == "37200" else "Córdoba") in paso.basis
        assert paso.enter_s is not None and paso.exit_s is not None
        assert (
            tren.stop_times[min(i, j)].departure_s
            < paso.enter_s
            < paso.exit_s
            < tren.stop_times[max(i, j)].arrival_s
        )
        numeros[tren.train_number] += 1
        sentidos[sur, i < j] += 1
    assert numeros == dict.fromkeys(
        ["03932", "03933", "03940", "03941", "03942", "03943", "03990", "03991"], 2
    )
    assert sentidos == {(sur, s): 4 for sur in ("50500", "37200") for s in (True, False)}
    for d in (date(2026, 12, 11), date(2026, 12, 13)):
        vivos = [t.train_number for t in directos if d in feed.service_dates[t.service_id]]
        assert sorted(vivos) == sorted(numeros)
