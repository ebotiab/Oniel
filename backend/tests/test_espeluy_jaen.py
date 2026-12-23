"""Cuarta línea: el ramal convencional Espelúy – Jaén (línea 402 de Adif), de vía única."""

from __future__ import annotations

import datetime as dt

import pytest
from conftest import CONV_SPEC, DATA_DIR, JAEN_SPEC, SOURCES

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import calls_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import NetworkSpec, load_annotations, load_network_spec, load_sources
from oniel.sim.passes import LineNode, LineSegment, resolve_passes

ESTE = "bif-espeluy-linares"
OESTE = "bif-espeluy-estacion"
SUR = "bif-espeluy-jaen"
ENLACE = DATA_DIR / "curated" / "enlace-espeluy.json"
RELATION = "osm-relation-11351146"
ANNOTATIONS = DATA_DIR / "curated" / "anotaciones.json"


@pytest.fixture(scope="module")
def jaen_spec() -> NetworkSpec:
    return load_network_spec(JAEN_SPEC)


@pytest.fixture(scope="module")
def conv_spec() -> NetworkSpec:
    return load_network_spec(CONV_SPEC)


@pytest.fixture(scope="module")
def jaen(jaen_spec: NetworkSpec) -> BuiltNetwork:
    return build_network(jaen_spec, DATA_DIR)


def test_el_ramal_empieza_en_la_aguja_de_la_400_y_no_duplica_el_acceso(
    jaen: BuiltNetwork, conv_spec: NetworkSpec
) -> None:
    conv = build_network(conv_spec, DATA_DIR)
    coords = jaen.line.polyline.coords
    assert coords[0] == (-3.8225432, 38.0064314)
    assert haversine_km(coords[-1], (-3.790798, 37.779827)) < 0.1
    assert [p.source_id for p in jaen.line.part_spans] == [RELATION]
    assert jaen.line.polyline.length_km == pytest.approx(32.258, abs=0.005)
    assert not jaen.line.gaps_km and not jaen.line.joins_km
    assert coords[0][1] - coords[-1][1] == pytest.approx(0.23, abs=0.01)
    assert [n.spec.id for n in jaen.nodes] == [OESTE, SUR, "mengibar-artichuela", "jaen"]
    assert {n.spec.id for n in jaen.nodes if n.spec.shared} == {OESTE}
    assert all(n.offset_m < 100 for n in jaen.nodes)
    assert conv.node("espeluy").spec.adif_code == "50400"
    assert all(c.node_id != "espeluy" for c in conv_spec.connections)
    assert jaen.spec.connections == []
    acceso = next(t for t in conv.segments if t.to_node.spec.id == "espeluy")
    assert acceso.from_node.spec.id == OESTE
    assert acceso.coords[0] == coords[0]
    assert acceso.length_km == pytest.approx(0.944, abs=0.005)
    assert haversine_km(acceso.coords[-1], (-3.83216, 38.010259)) < 0.1


def test_las_tres_agujas_del_triangulo_coinciden(
    jaen: BuiltNetwork, conv_spec: NetworkSpec
) -> None:
    conv = build_network(conv_spec, DATA_DIR)
    enlace = build_network(load_network_spec(ENLACE), DATA_DIR)
    (directo,) = enlace.segments
    assert not enlace.line.gaps_km and not enlace.line.joins_km
    assert directo.tracks == 1 and directo.max_speed_kmh is None
    assert directo.attributes["gauge"].value == "iberico"
    assert directo.attributes["electrification"].value == "3 kV CC"
    assert directo.attributes["bloqueo"].value == "bau"
    assert directo.attributes["mando"].value == "ctc"
    assert directo.attributes["proteccion_tren"].value == "asfa"
    assert directo.length_km == pytest.approx(0.960, abs=0.003)
    base = next(t for t in conv.segments if t.to_node.spec.id == OESTE)
    assert base.from_node.spec.id == ESTE
    assert base.coords[0] == directo.coords[0] == (-3.8086345, 38.0021474)
    assert base.coords[-1] == jaen.segments[0].coords[0]
    assert (
        directo.coords[-1]
        == jaen.segments[0].coords[-1]
        == jaen.segments[1].coords[0]
        == (-3.8121624, 37.9959102)
    )
    assert base.length_km + jaen.segments[0].length_km - directo.length_km == pytest.approx(
        1.920, abs=0.003
    )


def test_the_whole_line_is_single_track(jaen: BuiltNetwork) -> None:
    assert [s.id for s in jaen.segments] == [
        "espeluy-jaen:bif-espeluy-estacion:bif-espeluy-jaen",
        "espeluy-jaen:bif-espeluy-jaen:mengibar-artichuela",
        "espeluy-jaen:mengibar-artichuela:jaen",
    ]
    assert all(s.tracks == 1 and s.max_speed_kmh == 160 for s in jaen.segments)
    assert sum(s.length_km for s in jaen.segments) == pytest.approx(jaen.line.polyline.length_km)
    # de Mengíbar-Artichuela a Jaén, 28,0 km medidos frente a 28,8 km entre sus PK (148,0 y 119,2)
    assert jaen.segments[2].length_km == pytest.approx(28.8, abs=0.9)


def test_sources_of_the_line_are_registered(jaen_spec: NetworkSpec) -> None:
    sources = {s.id: s for s in load_sources(SOURCES)}
    geometry = sources[jaen_spec.line.geometry_source.source_id]
    assert geometry.license == "ODbL 1.0" and geometry.retrieved_on == "2026-11-12"
    assert geometry.file is not None and (DATA_DIR / geometry.file).exists()
    assert geometry.file == jaen_spec.line.geometry_source.parts[0].file
    assert jaen_spec.line.verification_source_id == "adif-tramos-v68"
    assert "402" in str(sources["wikipedia-linea-402"].coverage)
    for section in jaen_spec.attribute_sections:
        assert section.source_id in sources


def test_el_archivo_sin_corregir_daria_pasos_por_jaen_durante_las_obras(
    feed: GtfsFeed, trenes_noviembre: GtfsFeed, jaen_spec: NetworkSpec, jaen: BuiltNetwork
) -> None:
    """El horario sin separar los transbordos induciría 123 viajes por el ramal."""
    assert not select_trips_for_spec(trenes_noviembre, jaen_spec)
    nodes = {n.spec.id: LineNode(n.spec.id, n.km, n.lon, n.lat) for n in jaen.nodes}
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in jaen.segments]
    trips = select_trips_for_spec(feed, jaen_spec)
    assert len(trips) == 123
    assert {t.product for t in trips} == {"Media Distancia"}
    first, second, third = (s.id for s in jaen.segments)
    by_segment = {first: 0, second: 0, third: 0}
    published = 0
    for trip in trips:
        calls = calls_for_trip(trip, feed, jaen_spec)
        assert all(c.node_id or c.exit_node_ids for c in calls), trip.train_number
        passes, resolution = resolve_passes(calls, nodes, segments)
        assert resolution == "completa"
        for p in passes:
            by_segment[p.segment_id] += 1
            published += p.kind == "publicado"
    # El fichero sin corregir ofrecería 28 viajes directos desde Linares y 95 por el oeste.
    assert by_segment == {first: 95, second: 123, third: 123}
    # solo los trenes que paran en Mengíbar-Artichuela y en Jaén tienen horas publicadas
    assert published == 20


def test_the_main_line_reaches_jaen_through_espeluy(conv_spec: NetworkSpec) -> None:
    for stop_id in ("03001", "03100"):
        mapping = conv_spec.stop_mappings[stop_id]
        assert mapping.exits == [ESTE, OESTE]
        assert mapping.aside
        assert [(leg.line, leg.node) for leg in mapping.via_by_exit[OESTE]] == [
            ("espeluy-jaen", OESTE)
        ]
        assert [(leg.line, leg.node) for leg in mapping.via_by_exit[ESTE]] == [
            ("enlace-espeluy", ESTE),
            ("espeluy-jaen", SUR),
        ]
    rules = {r.id: r for r in conv_spec.route_overrides}
    assert "cordoba-jaen-sin-paradas" not in rules
    # los trozos Linares-Baeza – Mengíbar-Artichuela van ya dentro de su tren: no hay regla
    assert "linares-baeza-mengibar" not in rules


def test_the_line_has_no_passenger_trains_while_the_main_line_works_last() -> None:
    """Desde el 6 de septiembre de 2026 los trenes de Jaén hacen su recorrido por carretera."""
    cut = next(
        a for a in load_annotations(ANNOTATIONS) if a.id == "espeluy-jaen-sin-trenes-2026-09-06"
    )
    assert (cut.kind, cut.status, cut.line_id) == ("interrupcion", "vigente", "espeluy-jaen")
    assert (cut.from_node, cut.to_node) == (OESTE, "jaen")
    assert cut.source_ids[:2] == [
        "renfe-md-almuradiel-2026-12-17",
        "renfe-proximidad-cordoba-2026-12-17",
    ]
    assert cut.checked_on == dt.date(2026, 12, 23)
    assert cut.active_on(dt.date(2026, 11, 10)) and not cut.active_on(dt.date(2026, 9, 5))


def test_el_enlace_del_lado_de_linares_esta_interrumpido_en_los_dos_sentidos(
    feed: GtfsFeed, trenes_noviembre: GtfsFeed, conv_spec: NetworkSpec
) -> None:
    link = load_network_spec(ENLACE)
    assert not select_trips_for_spec(trenes_noviembre, link)
    previsto = select_trips_for_spec(feed, link)
    assert len(previsto) == 28
    assert {t.stop_times[0].stop_id for t in previsto} == {"17000", "03100"}
    for spec in (link, conv_spec):
        built = build_network(spec, DATA_DIR)
        nodes = {n.spec.id: LineNode(n.spec.id, n.km, n.lon, n.lat) for n in built.nodes}
        segments = [LineSegment(s.id, s.km_from, s.km_to) for s in built.segments]
        for viaje in previsto:
            calls = calls_for_trip(viaje, feed, spec)
            passes, resolution = resolve_passes(calls, nodes, segments)
            assert resolution == "completa"
            ids = {p.segment_id for p in passes}
            if spec is link:
                assert ids == {f"enlace-espeluy:{ESTE}:{SUR}"}
            else:
                assert f"{conv_spec.line.id}:linares-baeza:{ESTE}" in ids
                assert f"{conv_spec.line.id}:{ESTE}:{OESTE}" not in ids
    # Si hay parada en Espelúy o se llega de Andújar, el 404 no interviene.
    conv = build_network(conv_spec, DATA_DIR)
    nodes = {n.spec.id: LineNode(n.spec.id, n.km, n.lon, n.lat) for n in conv.nodes}
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in conv.segments]
    oeste = 0
    for viaje in select_trips_for_spec(feed, conv_spec):
        if not {"03001", "03100"}.intersection(s.stop_id for s in viaje.stop_times):
            continue
        if viaje in previsto:
            continue
        oeste += 1
        passes, resolution = resolve_passes(calls_for_trip(viaje, feed, conv_spec), nodes, segments)
        assert resolution == "completa"
        ids = {p.segment_id for p in passes}
        assert f"{conv_spec.line.id}:{OESTE}:espeluy" in ids
        assert f"{conv_spec.line.id}:{ESTE}:{OESTE}" not in ids
    assert oeste == 53
    cut = next(a for a in load_annotations(ANNOTATIONS) if a.line_id == "enlace-espeluy")
    assert (cut.from_node, cut.to_node) == (ESTE, SUR)
    assert cut.active_on(dt.date(2026, 12, 20)) and cut.expected_end_date is None
