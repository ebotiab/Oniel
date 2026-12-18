"""La 420 durante las obras y las ofertas con autobús de las ediciones de noviembre."""

from __future__ import annotations

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

LINEA = "bobadilla-ronda-algeciras"
PARADAS = [
    "55001",
    "55003",
    "55005",
    "55007",
    "55008",
    "55010",
    "55011",
    "55012",
    "55013",
    "55014",
    "55015",
    "55017",
    "55018",
    "55019",
    "55020",
]


def test_de_bobadilla_a_algeciras_sin_saltos_ni_duplicar_bobadilla() -> None:
    linea = load_network_spec(DATA_DIR / f"curated/{LINEA}.json")
    red = build_network(linea, DATA_DIR)
    assert len(red.segments) == 15
    assert not red.line.gaps_km and not red.line.joins_km
    assert [n.spec.id for n in red.nodes] == [
        "bobadilla",
        "campillos",
        "almargen-canete-la-real",
        "setenil",
        "ronda",
        "arriate",
        "benaojan-montejaque",
        "jimera-de-libar",
        "cortes-de-la-frontera",
        "gaucin",
        "san-pablo",
        "jimena-de-la-frontera",
        "almoraima",
        "san-roque-la-linea",
        "los-barrios",
        "algeciras",
    ]
    assert [n.spec.adif_code for n in red.nodes[1:]] == PARADAS
    assert red.nodes[0].spec.shared
    assert red.segments[0].coords[0] == (-4.72774821090879, 37.0375586885324)
    assert red.segments[-1].coords[-1] == (-5.449198, 36.1265267)
    assert round(red.segments[-1].km_to, 3) == 176.143
    assert all(s.max_speed_kmh is None and s.tracks == 1 for s in red.segments)
    assert set(linea.stop_mappings) == {"54400", *PARADAS}


def test_las_ofertas_sin_parada_en_ciudad_real_no_duplican_los_intercity() -> None:
    linea = load_network_spec(DATA_DIR / f"curated/{LINEA}.json")
    bus = {"13062", "13063", "13064", "13065", "13076", "13077", "35062", "35064", "35065", "35077"}
    enlace = {"09331", "09366"}
    ediciones = {8: 12, 12: 12, 17: 8}
    for spec in load_feeds(SOURCES):
        if spec.operator_id != "renfe" or spec.retrieved_on.month != 11:
            continue
        dia = spec.retrieved_on.day
        planes = [c for c in spec.trip_changes if c.source_id == "renfe-madrid-algeciras-2026-04"]
        assert sum(len(c.trip_ids) for c in planes) == ediciones.pop(dia)
        trenes = {c.shared_section.train_number for c in planes if c.shared_section is not None}
        noviembre = {"10182", "11393"} if dia < 16 else set()
        assert trenes == {"02082", "02193"} | noviembre
        bruto = read_feed(DATA_DIR / spec.file)
        viajes = select_trips_for_spec(bruto, linea)
        assert {t.train_number for t in viajes} == bus | enlace
        assert len(viajes) == (20 if dia < 16 else 18)
        limpio = read_feed(DATA_DIR / spec.file, trip_changes=spec.trip_changes)
        assert not select_trips_for_spec(limpio, linea)
        numeros = {t.train_number for t in limpio.trips.values()}
        assert numeros.isdisjoint(bus | enlace)
        assert trenes <= numeros
        for t in limpio.trips.values():
            if t.train_number in noviembre:
                assert "37200" in {s.stop_id for s in t.stop_times}
            if t.train_number == "02193":
                assert "02002" in {s.stop_id for s in t.stop_times}
    assert not ediciones
