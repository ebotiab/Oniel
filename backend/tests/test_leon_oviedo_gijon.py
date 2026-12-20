"""León – Oviedo – Gijón por la variante de Pajares.
La 130 de Adif llega a la bifurcación y reaparece en Pola de Lena. Entre
ambas, la 984 sigue los túneles de base y la rampa tiene su propio esquema."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

import pytest
from conftest import (
    DATA_DIR,
    LAV_ALICANTE_SPEC,
    LAV_LEON_SPEC,
    LAV_MURCIA_SPEC,
    LAV_VALENCIA_SPEC,
    LAV_VALLADOLID_SPEC,
    LEON_GIJON_SPEC,
    SOURCES,
)

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import (
    calls_for_trip,
    calls_on_line,
    route_for_trip,
    select_trips_for_spec,
)
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import NetworkSpec, load_network_spec, load_sources
from oniel.sim.passes import LineSegment, SegmentPass, resolve_passes
from oniel.validate import expected_pk_km, loaded_line

LINE = "leon-oviedo-gijon"
LINE_130 = "osm-relation-18343947"
VARIANT = "osm-relation-5549743"
ADIF = "adif-tramos-v68"
FICHA = "adif-av-variante-pajares"
WIKIPEDIA = "wikipedia-variante-de-pajares"
MAP = "adif-declaracion-red-2026-mapas"
LEON, LENA, MIERES, OVIEDO, GIJON, AVILES = "15100", "15122", "15203", "15211", "15410", "16403"
#: Paradas de la vía antigua del puerto de Pajares, de La Robla a Campomanes.
PASS_STOPS = ["15106", "15108", "15109", "15112", "15113", "15116", "15118", "15120"]
ALL_SEGMENTS = [
    "leon:bif-pajares",
    "bif-pajares:la-robla-av",
    "la-robla-av:campomanes-av",
    "campomanes-av:pola-de-lena",
    "pola-de-lena:desvio-villallana",
    "desvio-villallana:ujo-sur",
    "ujo-sur:ujo",
    "ujo:mieres-puente",
    "mieres-puente:padrun-sur",
    "padrun-sur:padrun-norte",
    "padrun-norte:llamaquique",
    "llamaquique:oviedo",
    "oviedo:villabona-de-asturias",
    "villabona-de-asturias:calzada-de-asturias",
    "calzada-de-asturias:gijon-sanz-crespo",
]
VARIANT_SEGMENTS = ALL_SEGMENTS[1:4]


@pytest.fixture(scope="module")
def spec() -> NetworkSpec:
    return load_network_spec(LEON_GIJON_SPEC)


@pytest.fixture(scope="module")
def line(spec: NetworkSpec) -> BuiltNetwork:
    return build_network(spec, DATA_DIR)


def _stops(trip: GtfsTrip) -> list[str]:
    return [st.stop_id for st in trip.stop_times]


def _passes(trip: GtfsTrip, feed: GtfsFeed, net: BuiltNetwork) -> list[SegmentPass]:
    own = loaded_line(net)
    route = route_for_trip(net.spec, trip)
    calls = calls_on_line(
        calls_for_trip(trip, feed, net.spec, nodes=own.nodes, others=[], route=route), route
    )
    assert all(c.node_id or c.exit_node_ids for c in calls), trip.train_number
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in net.segments]
    passes, resolution = resolve_passes(calls, own.nodes, segments)
    assert resolution == "completa", trip.train_number
    return passes


def _short(passes: list[SegmentPass]) -> list[str]:
    return sorted(
        (p.segment_id.split(":", 1)[1] for p in passes), key=lambda s: ALL_SEGMENTS.index(s)
    )


def test_the_geometry_is_the_old_line_with_the_variant_in_the_middle(line: BuiltNetwork) -> None:
    """Tres partes sin saltos: la línea 130 hasta la bifurcación Pajares, la variante hasta Pola
    de Lena y otra vez la 130 hasta Gijón."""
    coords = line.line.polyline.coords
    assert haversine_km(coords[0], (-5.5819405, 42.5951002)) < 0.1
    assert haversine_km(coords[-1], (-5.6762251, 43.5375667)) < 0.05
    spans = line.line.part_spans
    assert [p.source_id for p in spans] == [LINE_130, *([ADIF] * 4), LINE_130, ADIF, LINE_130]
    assert not line.line.gaps_km
    # Los cuatro tramos del eje de Adif se tocan. Solo en los dos extremos
    # se pasa de un eje de plataforma a una de las vías de OpenStreetMap.
    assert line.line.joins_km == pytest.approx(
        [0.001666, 0.008769, 0.001379, 0.014727], abs=0.00001
    )
    assert spans[1].km_from == pytest.approx(line.node("bif-pajares").km, abs=0.002)
    assert spans[4].km_to == pytest.approx(line.node("pola-de-lena").km, abs=0.009)
    for i in [1, 2, 3]:
        assert spans[i].km_to == pytest.approx(spans[i + 1].km_from, abs=0.000001)
    # La suma de las longitudes de Adif es de 49,574 km. Se recorta el
    # inicio en la aguja de la 130 para no dibujar dos veces el acceso.
    assert spans[4].km_to - spans[1].km_from == pytest.approx(49.574, abs=0.1)
    assert line.line.polyline.length_km == pytest.approx(132.627, abs=0.002)
    assert min(haversine_km(point, (-5.7386581, 42.9350667)) for point in coords) < 0.001


def test_nodes_stations_and_junctions(line: BuiltNetwork) -> None:
    assert [n.spec.id for n in line.nodes] == [
        "leon",
        "bif-pajares",
        "la-robla-av",
        "campomanes-av",
        "pola-de-lena",
        "desvio-villallana",
        "ujo-sur",
        "ujo",
        "mieres-puente",
        "padrun-sur",
        "padrun-norte",
        "llamaquique",
        "oviedo",
        "villabona-de-asturias",
        "calzada-de-asturias",
        "gijon-sanz-crespo",
    ]
    assert {n.spec.id: n.spec.adif_code for n in line.nodes if n.spec.kind == "estacion"} == {
        "leon": LEON,
        "pola-de-lena": LENA,
        "ujo": "15200",
        "mieres-puente": MIERES,
        "llamaquique": "15218",
        "oviedo": OVIEDO,
        "villabona-de-asturias": "15301",
        "calzada-de-asturias": "15401",
        "gijon-sanz-crespo": GIJON,
    }
    assert {n.spec.id: n.spec.kind for n in line.nodes if n.spec.kind != "estacion"} == {
        "bif-pajares": "bifurcacion",
        "desvio-villallana": "referencia",
        "ujo-sur": "referencia",
        "padrun-sur": "referencia",
        "padrun-norte": "referencia",
        "la-robla-av": "paet",
        "campomanes-av": "paet",
    }
    assert {n.spec.id for n in line.nodes if n.spec.rank == "secundario"} == {
        "la-robla-av",
        "desvio-villallana",
        "ujo-sur",
        "ujo",
        "padrun-sur",
        "padrun-norte",
        "llamaquique",
        "calzada-de-asturias",
    }
    # La rampa y el ramal de Avilés tienen esquemas propios.
    assert not line.spec.connections
    assert all(n.offset_m < 100 for n in line.nodes)


def test_it_starts_at_the_station_the_high_speed_line_ends_at(line: BuiltNetwork) -> None:
    """León lo define la línea de Valladolid, que va antes en la importación: esta lo incorpora
    sin moverlo, y aquella ya no sale a trazos hacia Asturias."""
    assert {n.spec.id for n in line.nodes if n.spec.shared} == {"leon"}
    south = load_network_spec(LAV_LEON_SPEC)
    theirs = next(n for n in south.nodes if n.id == "leon")
    ours = line.node("leon").spec
    assert not theirs.shared and ours.position == theirs.position
    assert ours.adif_code == theirs.adif_code == LEON
    assert all("asturias" not in c.id for c in south.connections)
    # hacia el sur, las paradas llevan el camino por las líneas ya cargadas
    spec = line.spec
    por_vilecha = [
        ("palencia-leon", "leon"),
        ("enlace-cambiador-vilecha", "aguja-iberica-vilecha"),
        ("lav-valladolid-leon", "aguja-cambiador-vilecha"),
    ]
    for stop_id in ("14100", "10600"):
        assert spec.stop_mappings[stop_id].exits == ["leon"]
        assert [(v.line, v.node) for v in spec.stop_mappings[stop_id].via] == por_vilecha
    assert [(v.line, v.node) for v in spec.stop_mappings["17000"].via] == [
        *por_vilecha,
        ("lav-madrid-valladolid", "valladolid-campo-grande"),
    ]
    assert [(v.line, v.node) for v in spec.stop_mappings["60911"].via] == [
        *por_vilecha,
        ("lav-madrid-valladolid", "valladolid-campo-grande"),
        ("lav-madrid-valencia", "madrid-chamartin"),
        ("lav-albacete-alicante", "bif-albacete"),
    ]
    # y al revés: las estaciones de Asturias, desde las líneas por las que llegan sus trenes
    for stop_id in (LENA, MIERES, OVIEDO, GIJON):
        hacia_asturias = [
            ("enlace-cambiador-vilecha", "aguja-cambiador-vilecha"),
            ("palencia-leon", "aguja-iberica-vilecha"),
            (LINE, "leon"),
        ]
        assert [(v.line, v.node) for v in south.stop_mappings[stop_id].via] == hacia_asturias
        for path in (LAV_VALLADOLID_SPEC, LAV_VALENCIA_SPEC, LAV_ALICANTE_SPEC, LAV_MURCIA_SPEC):
            via = load_network_spec(path).stop_mappings[stop_id].via
            assert [(v.line, v.node) for v in via][-4:] == [
                ("lav-valladolid-leon", "valladolid-campo-grande"),
                *hacia_asturias,
            ]
    # Los trenes de Avilés cambian de ancho en Vilecha y dejan la 130 en Villabona.
    assert south.stop_mappings[AVILES].exits == ["aguja-cambiador-vilecha"] and [
        (q.line, q.node) for q in south.stop_mappings[AVILES].via
    ] == [
        ("enlace-cambiador-vilecha", "aguja-cambiador-vilecha"),
        ("palencia-leon", "aguja-iberica-vilecha"),
        ("leon-oviedo-gijon", "leon"),
        ("villabona-aviles", "villabona-de-asturias"),
    ]


def test_kilometre_points_restart_at_the_variant_and_at_pola_de_lena(line: BuiltNetwork) -> None:
    """La variante cuenta desde su inicio, unos 420 m después de la bifurcación; desde Pola de Lena
    vale la numeración de la línea 130, que cuenta desde León por el puerto y por trazados
    antiguos: el trazado actual se queda hasta 1,4 km por detrás."""
    assert line.spec.line.pk_origin_km == 0.0
    assert [(r.node, r.pk_km) for r in line.spec.line.pk_restarts] == [
        ("bif-pajares", -0.42),
        ("pola-de-lena", 108.119),
    ]
    assert {n.spec.id: n.spec.reference_pk_km for n in line.nodes if n.spec.reference_pk_km} == {
        "la-robla-av": 2.849,
        "campomanes-av": 43.388,
        "ujo": 115.189,
        "mieres-puente": 120.275,
        "llamaquique": 138.172,
        "oviedo": 139.138,
        "villabona-de-asturias": 151.917,
        "calzada-de-asturias": 168.759,
        "gijon-sanz-crespo": 170.773,
    }
    for node_id in ("la-robla-av", "campomanes-av"):
        node = line.node(node_id)
        assert expected_pk_km(line, node.km) == pytest.approx(node.spec.reference_pk_km, abs=0.05)
    for node in line.nodes[5:]:
        if node.spec.id in ("padrun-sur", "padrun-norte", "desvio-villallana", "ujo-sur"):
            assert node.spec.reference_pk_km is None
            assert node.km == pytest.approx(
                {
                    "padrun-sur": 87.200,
                    "padrun-norte": 90.307,
                    "desvio-villallana": 74.999,
                    "ujo-sur": 77.799,
                }[node.spec.id],
                abs=0.001,
            )
            continue
        delta = expected_pk_km(line, node.km) - (node.spec.reference_pk_km or 0.0)
        assert -1.45 < delta < -0.4, node.spec.id


def test_double_track_and_speeds(line: BuiltNetwork) -> None:
    assert [s.id.removeprefix(f"{LINE}:") for s in line.segments] == ALL_SEGMENTS
    for section in line.segments:
        tunel = section.id == "leon-oviedo-gijon:padrun-sur:padrun-norte"
        lena = section.id == "leon-oviedo-gijon:desvio-villallana:ujo-sur"
        assert section.tracks == (1 if tunel or lena else 2)
        assert section.attributes["tracks"].source_id == (
            ADIF if tunel else LINE_130 if lena else "adif-declaracion-red-2026-mapas"
        )
    # el primer tramo lleva la velocidad declarada: el desvío de la bifurcación trae 250 km/h
    assert [s.max_speed_kmh for s in line.segments] == [
        160,
        160,
        200,
        160,
        130,
        130,
        80,
        130,
        90,
        130,
        130,
        70,
        140,
        140,
        100,
    ]
    declared = [s for s in line.spec.attribute_sections if s.attribute == "max_speed_kmh"]
    assert [(s.from_node, s.to_node, s.value) for s in declared] == [
        ("leon", "bif-pajares", 160),
        ("bif-pajares", "la-robla-av", 160),
        ("la-robla-av", "campomanes-av", 200),
        ("campomanes-av", "pola-de-lena", 160),
        ("padrun-sur", "padrun-norte", 130),
        ("desvio-villallana", "ujo-sur", 130),
    ]
    assert [s.source_id for s in declared[1:]] == [VARIANT] * 3 + [LINE_130, LINE_130]
    assert sum(s.length_km for s in line.segments) == pytest.approx(
        line.line.polyline.length_km, abs=0.1
    )


def test_gauge_and_electrification_change_on_the_variant(line: BuiltNetwork) -> None:
    """La línea es de ancho ibérico a 3 kV. En la variante hay tercer carril de la bifurcación a
    Campomanes AV, y 25 kV de la bifurcación a Pola de Lena, como dibuja el mapa 4."""
    assert line.spec.line.gauge_mm == 1668 and line.spec.line.electrification == "3 kV CC"
    by_id = {s.id.removeprefix(f"{LINE}:"): s for s in line.segments}
    gauge = {k: s.attributes["gauge"].value for k, s in by_id.items() if "gauge" in s.attributes}
    assert gauge == dict.fromkeys(VARIANT_SEGMENTS[:2], "mixto")
    power = {
        k: s.attributes["electrification"].value
        for k, s in by_id.items()
        if "electrification" in s.attributes
    }
    assert power == dict.fromkeys(VARIANT_SEGMENTS, "25 kV 50 Hz")
    for key in VARIANT_SEGMENTS[:2]:
        assert by_id[key].attributes["gauge"].source_id == MAP


def test_signalling_as_the_map_draws_it(line: BuiltNetwork) -> None:
    """Mapa 4: BAB con CTC en toda la línea; ASFA en los dos trechos de la línea 130 y el símbolo
    de «ERTMS N2» con el de ASFA a lo largo de la variante."""
    for segment in line.segments:
        key = segment.id.removeprefix(f"{LINE}:")
        expected = "ertms_n2_asfa" if key in VARIANT_SEGMENTS else "asfa"
        assert segment.attributes["proteccion_tren"].value == expected, key
        assert segment.attributes["bloqueo"].value == "bab"
        assert segment.attributes["mando"].value == "ctc"
        for attribute in ("proteccion_tren", "bloqueo", "mando"):
            assert segment.attributes[attribute].source_id == MAP


def test_sources_and_operators_are_registered(spec: NetworkSpec) -> None:
    sources = {s.id: s for s in load_sources(SOURCES)}
    assert [
        part.adif_sections for part in spec.line.geometry_source.parts if part.source_id == ADIF
    ] == [["119840010", "119840020", "119840030", "119840040"], ["061300190"]]
    for part in spec.line.geometry_source.parts:
        source = sources[part.source_id]
        if part.source_id == ADIF:
            assert source.license is not None
            assert source.license.startswith("© Administrador de infraestructuras ferroviarias")
            assert source.retrieved_on == "2026-12-16"
            assert part.adif_sections
        else:
            assert source.license == "ODbL 1.0" and source.retrieved_on == "2026-11-15"
        assert source.file == part.file and (DATA_DIR / part.file).exists()
    stations = sources["osm-instalaciones-leon-gijon"]
    assert stations.file and (DATA_DIR / stations.file).exists()
    assert spec.line.verification_source_id == FICHA
    assert (
        sources[FICHA].url
        == "https://www.adifaltavelocidad.es/w/lav-leon-asturias-variante-pajares"
    )
    assert sources[VARIANT].license == "ODbL 1.0" and sources[VARIANT].retrieved_on == "2026-11-15"
    osm = sources[VARIANT].file
    assert osm and (DATA_DIR / osm).exists()
    assert {WIKIPEDIA, "wikipedia-linea-130"} <= set(sources)
    for section in spec.attribute_sections:
        assert section.source_id in sources
    operators = {o.id: o for o in spec.operators if o.role == "operador"}
    assert set(operators) == {"renfe"}
    assert all(o.source_id in sources for o in spec.operators)
    assert spec.line.zone == "cantabrico"
    assert (DATA_DIR / "raw" / "interrupciones" / "consultas_2026-11-15_leon_gijon.json").exists()


def test_the_filter_takes_every_train_with_two_stops_on_the_line(
    feed: GtfsFeed, ouigo_feed: GtfsFeed, spec: NetworkSpec, line: BuiltNetwork
) -> None:
    """Entran 141 viajes de Renfe y ninguno de Ouigo. Quedan fuera los de vía estrecha, que de
    esta línea solo tocan Oviedo."""
    assert spec.corridor_filter.min_node_stops == 2
    assert not spec.corridor_filter.exclude_stop_ids
    (regional,) = spec.route_overrides
    assert regional.consecutive_stop_ids == ["15015", LEON, "15106"]
    assert set(regional.stop_mappings) == {"14100"}
    assert [(v.line, v.node) for v in regional.stop_mappings["14100"].via] == [
        ("palencia-leon", "leon")
    ]
    trips = select_trips_for_spec(feed, spec)
    assert len(trips) == 141
    assert Counter(t.product for t in trips) == {
        "Alvia": 50,
        "AVE": 39,
        "Regional": 25,
        "AVLO": 16,
        "Media Distancia": 11,
    }
    selected = {t.trip_id for t in trips}
    stations = {n.spec.adif_code for n in line.nodes if n.spec.adif_code}
    left_out = [t for t in feed.trips.values() if OVIEDO in _stops(t) and t.trip_id not in selected]
    assert len(left_out) == 14
    for trip in left_out:
        assert trip.product == "Regional" and set(_stops(trip)) & stations == {OVIEDO}
    assert select_trips_for_spec(ouigo_feed, spec) == []


def test_regional_trains_leave_the_line_to_climb_the_pass(
    feed: GtfsFeed, spec: NetworkSpec, line: BuiltNetwork
) -> None:
    """Los regionales van por la vía antigua del puerto: dejan la línea en la bifurcación Pajares
    y vuelven en Pola de Lena, así que no cuentan en los tres tramos de la variante."""
    for stop_id in PASS_STOPS:
        mapping = spec.stop_mappings[stop_id]
        assert mapping.exits == ["bif-pajares", "pola-de-lena"] and mapping.aside
        assert set(mapping.via_by_exit) == set(mapping.exits)
        for key, hops in mapping.via_by_exit.items():
            assert [(v.line, v.node) for v in hops] == [("rampa-pajares", key)]
    trips = select_trips_for_spec(feed, spec)
    regional = [t for t in trips if t.product == "Regional"]
    assert len(regional) == 25
    for trip in regional:
        assert set(PASS_STOPS) <= set(_stops(trip))
        assert _short(_passes(trip, feed, line)) == ALL_SEGMENTS[:1] + ALL_SEGMENTS[4:]
    for trip in trips:
        if trip.product != "Regional":
            assert not set(PASS_STOPS) & set(_stops(trip))


def test_llamaquique_y_calzada_separan_las_paradas_de_los_pasos(line: BuiltNetwork) -> None:
    """Contrastar los permisos de las dos paradas en todo el horario del 19 de diciembre."""
    inicio = date(2026, 12, 19)
    horario = read_feed(
        DATA_DIR / "raw/renfe/google_transit_av_ld_md_2026-12-19.zip", active_from=inicio
    )
    estaciones = {"15218", "15401"}
    seleccion = {t.trip_id for t in select_trips_for_spec(horario, line.spec)}
    paradas: Counter[tuple[date, str]] = Counter()
    for tren in horario.trips.values():
        llamadas = [p for p in tren.stop_times if p.stop_id in estaciones]
        if not llamadas:
            continue
        assert tren.trip_id in seleccion and tren.product == "Regional"
        hacia_gijon = tren.train_number == "12101"
        primera, segunda = llamadas if hacia_gijon else llamadas[::-1]
        assert (primera.stop_id, segunda.stop_id) == ("15218", "15401")
        solo_subida = tren.train_number == "12102"
        for p in llamadas:
            assert (p.pickup_type, p.drop_off_type) == (0, int(solo_subida))
        ids = _stops(tren)
        orden = ids if hacia_gijon else ids[::-1]
        assert orden[-4:] == ["15218", OVIEDO, "15401", GIJON]
        assert set(PASS_STOPS) <= set(ids)
        paradas.update((d, tren.train_number) for d in horario.service_dates[tren.service_id])
    esperado: Counter[tuple[date, str]] = Counter()
    for i in range(37):
        d = inicio + timedelta(days=i)
        esperado.update([(d, "12101"), (d, "12102" if d.weekday() == 6 else "12100")])
    assert paradas == esperado


def test_each_train_counts_on_the_segments_it_runs(feed: GtfsFeed, line: BuiltNetwork) -> None:
    """Los de Gijón recorren la línea entera; los de Avilés la dejan en Villabona de Asturias."""
    trips = select_trips_for_spec(feed, line.spec)
    assert line.spec.stop_mappings[AVILES].exits == ["villabona-de-asturias"]
    per_segment: Counter[str] = Counter()
    for trip in trips:
        passes = _short(_passes(trip, feed, line))
        per_segment.update(passes)
        if AVILES in _stops(trip):
            assert passes == ALL_SEGMENTS[:13]
        elif trip.product != "Regional":
            assert passes == ALL_SEGMENTS
    assert sum(1 for t in trips if AVILES in _stops(t)) == 20
    assert [per_segment[s] for s in ALL_SEGMENTS] == [
        141,
        116,
        116,
        116,
        141,
        141,
        141,
        141,
        141,
        141,
        141,
        141,
        141,
        121,
        121,
    ]
