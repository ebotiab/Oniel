"""La línea de contorno conecta con el Henares por la 200 y conserva las paradas de MD."""

from __future__ import annotations

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec


def test_la_linea_de_contorno_comparte_los_extremos_y_solo_para_en_alcala() -> None:
    linea = load_network_spec(DATA_DIR / "curated/madrid-guadalajara.json")
    red = build_network(linea, DATA_DIR)
    assert set(linea.stop_mappings) == {"17000", "70103", "70200"}
    assert red.segments[0].from_node.spec.shared
    assert red.segments[-1].to_node.spec.shared
    assert [s.to_node.spec.id for s in red.segments] == [
        "hortaleza",
        "odonnell",
        "san-fernando-de-henares",
        "torrejon-de-ardoz",
        "alcala-de-henares",
        "guadalajara",
    ]
    assert [s.tracks for s in red.segments] == [2, 2, 2, 4, 4, 2]
    assert [s.to_node.spec.kind for s in red.segments].count("estacion") == 2
    assert [s.max_speed_kmh for s in red.segments] == [85, 120, 100, 140, 160, 160]


def test_los_enlaces_en_cercanias_no_son_regionales_por_hortaleza() -> None:
    linea = load_network_spec(DATA_DIR / "curated/madrid-guadalajara.json")
    ediciones = {"2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17"}
    regionales = RegionalFiles()
    for spec in load_feeds(SOURCES):
        fecha = spec.retrieved_on.isoformat()
        if spec.operator_id != "renfe" or fecha not in ediciones:
            continue
        viajes = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=regionales,
        )
        assert not list(select_trips_for_spec(viajes, linea)), fecha
        ediciones.remove(fecha)
    assert not ediciones
