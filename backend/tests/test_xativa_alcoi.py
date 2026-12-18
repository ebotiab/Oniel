"""La 342 conserva la vía durante las obras y separa el enlace de Cercanías y autobús."""

from __future__ import annotations

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import select_trips_for_spec
from oniel.gtfs.variants import MERGED_ID_SEPARATOR
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

ALCOI = "xativa-alcoi"
C2 = [
    "65000",
    "64203",
    "64202",
    "64201",
    "64200",
    "64107",
    "64105",
    "64104",
    "64103",
    "64102",
    "64007",
    "64100",
]
TODAS = [f"69{i:03}" for i in range(1, 12)]
RAPIDO = ["69002", "69006", "69008", "69011"]


def test_de_xativa_a_alcoi_por_ontinyent_se_conservan_las_once_paradas() -> None:
    linea = load_network_spec(DATA_DIR / f"curated/{ALCOI}.json")
    red = build_network(linea, DATA_DIR)
    assert len(red.segments) == 11
    assert not red.line.gaps_km and not red.line.joins_km
    assert [n.spec.id for n in red.nodes] == [
        "xativa",
        "el-genoves",
        "beniganim",
        "la-pobla-del-duc",
        "montaverner",
        "bufali",
        "albaida",
        "agullent",
        "ontinyent",
        "agres",
        "cocentaina",
        "alcoi",
    ]
    assert red.nodes[0].spec.shared
    assert red.segments[0].coords[0] == (-0.5245402, 38.992148)
    assert round(red.segments[-1].km_to, 3) == 63.797
    assert all(s.max_speed_kmh is None for s in red.segments)
    assert set(linea.stop_mappings) == {"64100", *TODAS}


def test_el_plan_de_alcoi_se_acota_a_los_cuatro_patrones_de_venta() -> None:
    ediciones = {
        "2026-11-08": 118,
        "2026-11-12": 118,
        "2026-11-17": 93,
        "2026-12-16": 70,
        "2026-12-17": 79,
        "2026-12-18": 79,
    }
    linea = load_network_spec(DATA_DIR / f"curated/{ALCOI}.json")
    regionales = RegionalFiles()
    for spec in load_feeds(SOURCES):
        fecha = spec.retrieved_on.isoformat()
        if spec.operator_id != "renfe" or fecha not in ediciones:
            continue
        (plan,) = [p for p in spec.trip_changes if p.source_id == "renfe-plan-alcoi-2025-03"]
        assert plan.road == "todo"
        assert len(set(plan.trip_ids)) == ediciones.pop(fecha)
        origen = read_feed(DATA_DIR / spec.file)
        billetes = {t.trip_id for t in select_trips_for_spec(origen, linea)}
        # Los días con dos ventas de un mismo tren tienen un identificador combinado.
        assert {
            identificador
            for billete in billetes
            for identificador in billete.split(MERGED_ID_SEPARATOR)
        } == set(plan.trip_ids)
        vistos = set()
        for codigo in billetes:
            t = origen.trips[codigo]
            assert t.train_number in {
                f"{prefijo}{n}" for prefijo in ("144", "354") for n in range(10, 22)
            }
            paradas = [p.stop_id for p in t.stop_times]
            local = t.train_number.startswith("354")
            sentido = 1 if paradas[0] == "65000" else -1
            assert paradas[::sentido] == C2 + (TODAS if local else RAPIDO)
            enlace = t.stop_times[paradas.index("64100")]
            assert enlace.arrival_s < enlace.departure_s
            vistos.add((sentido, local))
        assert len(vistos) == 4
        vigentes = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=regionales,
        )
        # Si un tren acaba parando en alguna de las nueve, revisar su exclusión.
        exclusivas = set(C2[1:-1]) - {"64200"}
        assert all(
            p.stop_id not in exclusivas for t in vigentes.trips.values() for p in t.stop_times
        )
        assert any(p.stop_id == "64200" for t in vigentes.trips.values() for p in t.stop_times)
        assert billetes.isdisjoint(vigentes.trips)
        assert not select_trips_for_spec(vigentes, linea)
    assert not ediciones
