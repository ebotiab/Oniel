"""El regional de Valladolid y los trenes de la 982 comparten solo la vía mixta de Valorio."""

from collections import Counter
from datetime import date, timedelta

import pytest
from conftest import DATA_DIR

from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

REGIONAL = "medina-zamora-sanabria"
GALICIA = "lav-olmedo-ourense"
VALLADOLID = "madrid-avila-valladolid"
MIXTO = f"{GALICIA}:aguja-zamora:bif-valorio"
PARADAS = [
    "10600",
    "10504",
    "10503",
    "10502",
    "10501",
    "10500",
    "31002",
    "31006",
    "30200",
    "31104",
    "31106",
    "31107",
    "31108",
    "31109",
    "31112",
    "31200",
]


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (REGIONAL, GALICIA, VALLADOLID)
    }


def test_dos_salidas_de_zamora_y_un_solo_tramo_de_tres_carriles(
    redes: dict[str, BuiltNetwork],
) -> None:
    regional = redes[REGIONAL]
    rapida = redes[GALICIA]
    assert not regional.line.gaps_km and not regional.line.joins_km
    assert not regional.spec.connections
    assert regional.nodes[0].km == pytest.approx(0, abs=1e-6)
    assert regional.nodes[-1].km == pytest.approx(195.815, abs=0.001)
    assert regional.spec.line.reference_length_km == 196.25
    assert regional.spec.line.gauge_mm == 1668 and len(regional.segments) == 16
    assert all(s.tracks == 1 for s in regional.segments)
    for i, anchor in [(0, redes[VALLADOLID].node("medina-del-campo")), (6, rapida.node("zamora"))]:
        assert regional.segments[i].coords[0] == (anchor.lon, anchor.lat)
    assert {s.id for s in regional.segments} & {s.id for s in rapida.segments} == {MIXTO}
    assert regional.segments[6].coords != rapida.segments[5].coords
    assert regional.segments[6].coords[-1] == rapida.segments[5].coords[-1]
    comun, otro = regional.segments[7], rapida.segments[6]
    assert comun.coords == otro.coords
    assert comun.length_km == pytest.approx(2.425, abs=0.001)
    assert otro.length_km == pytest.approx(comun.length_km)
    assert comun.attributes["gauge"] == otro.attributes["gauge"]
    assert comun.attributes["gauge"].value == "mixto"
    assert comun.attributes["electrification"] == otro.attributes["electrification"]
    assert comun.attributes["electrification"].value == "25 kV 50 Hz"
    assert [s.max_speed_kmh for s in regional.segments] == [50] + [140] * 5 + [None, 165] + [
        145
    ] * 8
    assert regional.segments[0].attributes["electrification"].value == "3 kV CC"
    for s in regional.segments:
        if s.id == MIXTO:
            continue
        if s is not regional.segments[0]:
            assert s.attributes["electrification"].value == "Sin electrificar"
        assert s.attributes["proteccion_tren"].value == "asfa"
        assert s.attributes["bloqueo"].value == "blau"
        assert s.attributes["mando"].value == "ctc"


def test_el_regional_pasa_una_vez_por_valorio_y_no_entra_en_sanabria_av(
    feed: GtfsFeed, redes: dict[str, BuiltNetwork]
) -> None:
    red = redes[REGIONAL]
    own = loaded_line(red)
    others = [loaded_line(redes[k]) for k in (VALLADOLID, GALICIA)]
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in red.segments]
    viajes = select_trips_for_spec(feed, red.spec)
    assert Counter(t.train_number for t in viajes) == {"18322": 4, "18321": 12}
    for t in viajes:
        ida = t.train_number == "18322"
        assert [s.stop_id for s in t.stop_times] == (PARADAS if ida else PARADAS[::-1])
        regla = route_for_trip(red.spec, t)
        llamadas = calls_for_trip(t, feed, red.spec, nodes=own.nodes, others=others, route=regla)
        pasos, estado = resolve_passes(calls_on_line(llamadas, regla), own.nodes, tramos)
        assert estado == "completa"
        assert Counter(p.segment_id for p in pasos) == Counter(s.id for s in red.segments)
        assert all(p.km_increasing is ida for p in pasos)


def test_los_dos_sentidos_tienen_excepciones_distintas_en_navidad(
    redes: dict[str, BuiltNetwork],
) -> None:
    f = read_feed(DATA_DIR / "raw/renfe/google_transit_av_ld_md_2026-12-18.zip")
    viajes = select_trips_for_spec(f, redes[REGIONAL].spec)
    dias = {date(2026, 12, 17) + timedelta(days=i) for i in range(39)}
    assert max(dias) == date(2027, 1, 24)
    for numero, excepciones in [
        ("18322", {date(2026, 12, 24), date(2026, 12, 31)}),
        ("18321", {date(2026, 12, 25), date(2027, 1, 1)}),
    ]:
        reales = Counter(
            d for t in viajes if t.train_number == numero for d in f.service_dates[t.service_id]
        )
        assert reales == Counter(dias - excepciones)
