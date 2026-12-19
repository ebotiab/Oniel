"""La línea 320 por Camarillas y los billetes del plan de transporte por carretera."""

from __future__ import annotations

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

LINEA = DATA_DIR / "curated" / "chinchilla-murcia.json"


def test_la_variante_de_camarillas_acorta_el_recorrido_hasta_cieza() -> None:
    linea = load_network_spec(LINEA)
    red = build_network(linea, DATA_DIR)
    assert [n.spec.id for n in red.nodes] == [
        "bif-chinchilla",
        "fin-catenaria-chinchilla",
        "pozo-canada",
        "hellin",
        "agramon",
        "cieza",
        "archena-fortuna",
        "murcia-mercancias",
        "murcia-del-carmen",
    ]
    assert red.nodes[0].spec.shared and red.nodes[-1].spec.shared
    assert red.segments[0].coords[0] == (-1.7005189, 38.9000079)
    assert red.segments[-1].coords[-1] == (-1.130589, 37.974506)
    assert len(red.segments) == 8 and not red.line.gaps_km
    assert len(red.line.joins_km) == 1 and red.line.joins_km[0] < 0.002
    assert all(n.offset_m < 100 for n in red.nodes)
    assert [s.tracks for s in red.segments] == [1] * 7 + [2]
    assert [s.max_speed_kmh for s in red.segments] == [160] * 7 + [155]
    assert [s.attributes["bloqueo"].value for s in red.segments] == [
        "bau",
        "bau",
        "blau",
        "blau",
        "bau",
        "blau",
        "blau",
        "bab",
    ]
    assert [s.attributes["electrification"].value for s in red.segments] == ["3 kV CC"] + [
        "Sin electrificar"
    ] * 7
    assert round(red.segments[-1].km_to, 3) == 147.459
    assert 26.1 < red.node("cieza").km - red.node("agramon").km < 26.3
    assert set(linea.stop_mappings) == {"60600", "61005", "61012", "61015", "61200"}


def test_el_autobus_por_archena_no_suma_trenes_en_la_320() -> None:
    linea = load_network_spec(LINEA)
    regionales = RegionalFiles()
    revisadas = set()
    for spec in load_feeds(SOURCES):
        if spec.operator_id != "renfe" or not spec.file.startswith(
            "raw/renfe/google_transit_av_ld_md_"
        ):
            continue
        fecha = spec.retrieved_on.isoformat()
        if fecha > "2026-12-19":
            continue
        (plan,) = [p for p in spec.trip_changes if p.source_id == "gobierno-pat-albacete-cartagena"]
        assert plan.road == "todo"
        assert {k[:5] for k in plan.trip_ids} == {"11092", "11093", "11182", "11183"}
        origen = read_feed(DATA_DIR / spec.file, active_from=spec.active_from)
        antes = {t.trip_id for t in select_trips_for_spec(origen, linea)}
        assert antes == set(plan.trip_ids)
        assert len(antes) == (10 if fecha.startswith("2026-11") else 6)
        corregido = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=regionales,
        )
        assert not select_trips_for_spec(corregido, linea)
        assert not (antes & corregido.trips.keys())
        assert any(p.stop_id == "61200" for t in corregido.trips.values() for p in t.stop_times)
        revisadas.add(fecha)
    assert revisadas == {
        "2026-11-08",
        "2026-11-12",
        "2026-11-17",
        "2026-12-16",
        "2026-12-17",
        "2026-12-18",
        "2026-12-19",
    }
