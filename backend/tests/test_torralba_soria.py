"""La línea 202 conserva su trazado durante el plan alternativo de transporte."""

from __future__ import annotations

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec


def test_la_linea_de_soria_conserva_las_cinco_paradas_sin_contar_los_autobuses() -> None:
    linea = load_network_spec(DATA_DIR / "curated/torralba-soria.json")
    red = build_network(linea, DATA_DIR)
    assert [s.to_node.spec.id for s in red.segments] == [
        "torralba",
        "coscurita",
        "almazan-villa",
        "tardelcuende",
        "quintana-redonda",
        "soria",
    ]
    assert red.segments[0].from_node.spec.id == "aguja-torralba"
    assert red.segments[1].to_node.spec.kind == "referencia"
    assert set(linea.stop_mappings) == {"70400", "84101", "84103", "84104", "82100"}
    regionales = RegionalFiles()
    comprobados = 0
    for spec in load_feeds(SOURCES):
        if spec.operator_id != "renfe":
            continue
        feed = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=regionales,
        )
        assert not list(select_trips_for_spec(feed, linea)), spec.retrieved_on
        comprobados += 1
    assert comprobados >= 5
