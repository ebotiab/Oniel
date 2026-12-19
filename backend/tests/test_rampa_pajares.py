"""Los regionales rodean la variante por las estaciones de la rampa de Pajares."""

from __future__ import annotations

import datetime as dt
from collections import Counter

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

LINEA = DATA_DIR / "curated" / "rampa-pajares.json"
VARIANTE = DATA_DIR / "curated" / "leon-oviedo-gijon.json"
PARADAS = ["15106", "15108", "15109", "15112", "15113", "15116", "15118", "15120"]


def test_los_dos_caminos_de_pajares_comparten_solo_los_extremos() -> None:
    linea = load_network_spec(LINEA)
    red = build_network(linea, DATA_DIR)
    rapida = build_network(load_network_spec(VARIANTE), DATA_DIR)
    assert [n.spec.adif_code for n in red.nodes[1:-1]] == PARADAS
    assert {n.spec.id for n in red.nodes} & {n.spec.id for n in rapida.nodes} == {
        "bif-pajares",
        "pola-de-lena",
    }
    for n in (red.nodes[0], red.nodes[-1]):
        assert n.spec.shared
        assert n.spec.position == rapida.node(n.spec.id).spec.position
    assert red.segments[0].coords[0] == (-5.6430799, 42.7723208)
    assert red.segments[-1].coords[-1] == (-5.8311261, 43.1586493)
    assert len(red.segments) == 9 and not red.line.gaps_km
    assert len(red.line.joins_km) == 1 and red.line.joins_km[0] < 0.003
    assert all(n.offset_m < 30 for n in red.nodes)
    assert [s.tracks for s in red.segments] == [2] + [1] * 8
    assert [s.max_speed_kmh for s in red.segments] == [160] + [105] * 8
    assert [s.attributes["bloqueo"].value for s in red.segments] == ["bab"] + ["bau"] * 8
    assert [s.attributes["electrification"].value for s in red.segments] == ["3 kV CC"] * 9
    assert round(red.segments[-1].km_to, 3) == 86.464
    assert 42.3 < red.node("puente-de-los-fierros").km - red.node("busdongo").km < 42.7


def test_el_regional_del_domingo_desde_gijon_sustituye_al_del_resto_de_la_semana() -> None:
    linea = load_network_spec(LINEA)
    (fuente,) = [
        s for s in load_feeds(SOURCES) if s.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    ]
    horario = read_feed(DATA_DIR / fuente.file, active_from=dt.date(2026, 12, 19))
    dias: Counter[tuple[dt.date, str]] = Counter()
    cabeceras: Counter[tuple[str, str]] = Counter()
    for tren in select_trips_for_spec(horario, linea):
        fechas = horario.service_dates[tren.service_id]
        llamadas = [s.stop_id for s in tren.stop_times]
        assert tren.product == "Regional"
        norte = tren.train_number == "12101"
        orden = llamadas if norte else llamadas[::-1]
        assert orden[orden.index("15100") + 1 : orden.index("15122")] == PARADAS
        dias.update((d, tren.train_number) for d in fechas)
        cabeceras[(llamadas[0], llamadas[-1])] += len(fechas)
    assert cabeceras == {
        ("10600", "15410"): 35,
        ("15100", "15410"): 2,
        ("15410", "10600"): 29,
        ("15410", "15100"): 8,
    }
    assert len(dias) == 74 and set(dias.values()) == {1}
    for i in range(37):
        d = dt.date(2026, 12, 19) + dt.timedelta(days=i)
        assert (d, "12101") in dias
        assert (d, "12102" if d.weekday() == 6 else "12100") in dias
