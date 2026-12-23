"""La línea 200 conserva la vía del Jalón y separa los dos planes por carretera."""

from __future__ import annotations

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec


def test_la_linea_del_jalon_se_une_a_la_del_ebro_en_casetas() -> None:
    linea = load_network_spec(DATA_DIR / "curated/guadalajara-casetas.json")
    red = build_network(linea, DATA_DIR)
    tunel = red.segments[8]
    assert tunel.source_id == "osm-relation-9188086"
    assert tunel.other_geometry_source_ids == ["adif-tramos-v68"]
    # Una cuerda recta entre puntos de OSM se separaba 81 m del eje.
    # En el interior de la curva se conserva el punto de la 200 de Adif.
    assert (-2.5141478, 41.1270263) in tunel.coords
    assert 268.333 < red.segments[-1].km_to < 268.335
    # Las dos agujas de cada escape y la incorporación de la 282.
    assert (-1.3022462, 41.6043218) in red.segments[29].coords
    assert (-1.3022179, 41.6047777) in red.segments[29].coords
    assert red.segments[32].coords[-1] == red.segments[33].coords[0] == (-1.2208949, 41.7020179)
    assert (-1.220097, 41.7026498) in red.segments[33].coords
    assert (-1.2192849, 41.7032562) in red.segments[33].coords
    assert len(red.segments) == 35
    assert len(linea.stop_mappings) == 37
    assert {"70200", "70302", "70600", "70706", "70800"} <= linea.stop_mappings.keys()
    # Guadalajara-Yebes está en la línea de alta velocidad. La parada de Torralba,
    # en la línea 202. La 200 comparte con ella la aguja de entrada.
    assert "04007" not in linea.stop_mappings
    assert "70400" not in linea.stop_mappings
    assert [red.segments[j].to_node.spec.id for j in (7, 8, 19, 26, 32, 33, 34)] == [
        "siguenza",
        "aguja-torralba",
        "calatayud",
        "ricla-la-almunia",
        "aguja-plasencia-de-jalon",
        "grisen",
        "casetas",
    ]


def test_los_planes_del_jalon_y_soria_se_acotan_a_cada_edicion() -> None:
    linea = load_network_spec(DATA_DIR / "curated/guadalajara-casetas.json")
    ediciones = {
        "2026-11-08": (112, 58),
        "2026-11-12": (92, 40),
        "2026-11-17": (92, 40),
        "2026-12-16": (147, 63),
        "2026-12-17": (147, 63),
    }
    regionales = RegionalFiles()
    for spec in load_feeds(SOURCES):
        fecha = spec.retrieved_on.isoformat()
        if spec.operator_id != "renfe" or fecha not in ediciones:
            continue
        cambios = {c.source_id: c for c in spec.trip_changes}
        jalon = cambios["renfe-pat-jalon-2025-04"]
        soria = cambios["renfe-pat-soria-2025-04"]
        assert jalon.road == soria.road == "todo"
        assert set(jalon.trip_ids).isdisjoint(soria.trip_ids)
        assert (len(set(jalon.trip_ids)), len(set(soria.trip_ids))) == ediciones.pop(fecha)
        viajes = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=regionales,
        )
        # Quedan solo los Intercity de Madrid que van de la aguja de Plasencia de Jalón a Grisén.
        for viaje in select_trips_for_spec(viajes, linea):
            ruta = route_for_trip(linea, viaje)
            assert ruta is not None and ruta.override.id.endswith("-por-grisen"), viaje.trip_id
    assert not ediciones
