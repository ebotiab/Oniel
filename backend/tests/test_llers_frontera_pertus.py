"""El paso transfronterizo tiene dos tramos sin estaciones y un solo cambio de gestor."""

from __future__ import annotations

import datetime as dt

import pytest
from conftest import DATA_DIR, LAV_FIGUERES_SPEC, SOURCES

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import (
    calls_for_trip,
    calls_on_line,
    route_for_trip,
    select_trips_for_spec,
    via_legs,
)
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import StopMapping, load_feeds, load_network_spec, load_sources
from oniel.sim.passes import LineSegment, SegmentPass, resolve_passes
from oniel.validate import loaded_line

LIMITE = "limite-seccion-internacional"
BOCA = "boca-sur-pertus"
FRONTERA = "frontera-pertus"


@pytest.fixture(scope="module")
def acceso() -> BuiltNetwork:
    return build_network(load_network_spec(LAV_FIGUERES_SPEC), DATA_DIR)


@pytest.fixture(scope="module")
def seccion() -> BuiltNetwork:
    return build_network(
        load_network_spec(DATA_DIR / "curated/llers-frontera-pertus.json"), DATA_DIR
    )


def test_los_tramos_empiezan_en_el_limite_del_gestor_y_acaban_en_el_del_ign(
    acceso: BuiltNetwork, seccion: BuiltNetwork
) -> None:
    assert [n.spec.id for n in seccion.nodes] == [LIMITE, BOCA, FRONTERA]
    assert seccion.node(LIMITE).spec.shared and not acceso.node(LIMITE).spec.shared
    assert seccion.node(LIMITE).spec.position == acceso.node(LIMITE).spec.position
    assert all(n.spec.kind == "referencia" for n in seccion.nodes)
    assert seccion.spec.line.short_name == "I001"
    assert seccion.spec.line.reference_length_km == 19.8
    assert seccion.spec.line.gauge_mm == 1435
    assert seccion.spec.line.electrification == "25 kV 50 Hz"
    assert seccion.spec.line.infrastructure_manager == "lfp"
    assert {o.id for o in seccion.spec.operators} == {"renfe", "sncf", "lfp"}
    assert not seccion.line.gaps_km and not seccion.line.joins_km
    exterior, tunel = seccion.segments
    assert haversine_km(acceso.segments[-1].coords[-1], exterior.coords[0]) < 0.001
    assert exterior.coords[-1] == pytest.approx(tunel.coords[0])
    assert tunel.coords[-1] == pytest.approx((2.861258174, 42.454958504), abs=1e-8, rel=0)
    assert exterior.length_km == pytest.approx(18.035, abs=0.02)
    assert tunel.length_km == pytest.approx(1.005, abs=0.01)
    assert exterior.source_id == "osm-relation-11082425"
    assert tunel.source_id == "icgc-pertus"
    sources = {s.id: s for s in load_sources(SOURCES)}
    for segment in seccion.segments:
        source = sources[segment.source_id]
        assert source.file and (DATA_DIR / source.file).is_file()
        assert segment.tracks == 2 and segment.max_speed_kmh == 300
        assert segment.attributes["proteccion_tren"].value == "ertms_n1"
        assert segment.attributes["mando"].value == "pcc_pcl"
        assert segment.attributes["bloqueo"].value == "sin_dato_publicado"
        assert all(v.source_id == "lfp-red-2027" for v in segment.attributes.values())
    (conn,) = seccion.spec.connections
    assert conn.node_id == FRONTERA and conn.to_node_id is None


def _pasos(
    trip: GtfsTrip, feed: GtfsFeed, net: BuiltNetwork, otra: BuiltNetwork
) -> list[SegmentPass]:
    own = loaded_line(net)
    route = route_for_trip(net.spec, trip)
    calls = calls_on_line(
        calls_for_trip(
            trip, feed, net.spec, nodes=own.nodes, others=[loaded_line(otra)], route=route
        ),
        route,
    )
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in net.segments]
    passes, resolution = resolve_passes(calls, own.nodes, segments)
    assert resolution == "completa", trip.train_number
    return passes


@pytest.mark.parametrize(
    ("operador", "variantes", "dias", "numeros"),
    [
        ("renfe", 16, 164, {"09725", "09730", "09737", "09742"}),
        ("sncf", 74, 672, {"9704", "9708", "9711", "9715"}),
    ],
)
def test_solo_internacionales_y_sin_salto_de_tiempo_en_llers(
    acceso: BuiltNetwork,
    seccion: BuiltNetwork,
    operador: str,
    variantes: int,
    dias: int,
    numeros: set[str],
) -> None:
    cfg = next(
        x
        for x in load_feeds(SOURCES)
        if x.operator_id == operador and x.retrieved_on == dt.date(2026, 12, 16)
    )
    feed = read_feed(
        DATA_DIR / cfg.file,
        stop_id_prefix=cfg.stop_id_prefix,
        stop_id_aliases=cfg.stop_id_aliases,
        train_number_field=cfg.train_number_field,
    )
    trips = select_trips_for_spec(feed, seccion.spec)
    assert len(trips) == variantes
    assert sum(len(feed.service_dates[t.service_id]) for t in trips) == dias
    assert {
        t.train_number for t in trips if dt.date(2026, 12, 18) in feed.service_dates[t.service_id]
    } == numeros
    assert {t.trip_id for t in trips} == {
        t.trip_id
        for t in select_trips_for_spec(feed, acceso.spec)
        if any(s.stop_id.startswith("87") for s in t.stop_times)
    }
    sentidos = set()
    for trip in trips:
        paso = route_for_trip(seccion.spec, trip)
        assert paso and {paso.first_stop_id, paso.last_stop_id} == {"04307", "87374"}
        sentidos.add(paso.reversed)
        tramos = _pasos(trip, feed, seccion, acceso)
        assert len(tramos) == 2
        assert all(p.kind == "estimado" and p.km_increasing == (not paso.reversed) for p in tramos)
        extremo = next(
            p for p in _pasos(trip, feed, acceso, seccion) if p.segment_id.endswith(":" + LIMITE)
        )
        assert "en línea recta" in extremo.basis and "Frontera del Pertús" in extremo.basis
        exterior = next(p for p in tramos if p.segment_id.endswith(":" + BOCA))
        tunel = next(p for p in tramos if p.segment_id.endswith(":" + FRONTERA))
        recorrido = (tunel, exterior, extremo) if paso.reversed else (extremo, exterior, tunel)
        for anterior, siguiente in zip(recorrido, recorrido[1:], strict=False):
            assert anterior.exit_s is not None
            assert siguiente.enter_s == pytest.approx(anterior.exit_s, abs=0.01, rel=0)
    assert sentidos == {True, False}


def test_la_salida_debe_estar_conectada_con_la_parada_exterior(seccion: BuiltNetwork) -> None:
    hop = dict(line=seccion.spec.line.id, node=LIMITE, external_exit=FRONTERA)
    for via in (
        [hop, {"line": "otra", "node": FRONTERA}],
        [hop | {"external_exit": LIMITE}],
        [hop | {"distance_only": True}],
    ):
        with pytest.raises(ValueError, match="salida exterior"):
            StopMapping.model_validate(dict(exits=[LIMITE], via=via))
    wrongly = StopMapping.model_validate(dict(exits=[LIMITE], via=hop | {"external_exit": BOCA}))
    assert isinstance(via_legs("87374", wrongly, [loaded_line(seccion)]), str)
