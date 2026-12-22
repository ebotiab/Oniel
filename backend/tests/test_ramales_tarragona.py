"""Los dos ramales de vía única solo comparten un extremo con el resto de la red."""

from __future__ import annotations

import datetime as dt
from collections import Counter

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import (
    calls_for_trip,
    calls_on_line,
    route_for_trip,
    select_trips_for_spec,
)
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import LineSegment, SegmentPass, resolve_passes
from oniel.validate import loaded_line


def _linea(line: str) -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / f"curated/{line}.json"), DATA_DIR)


def _edicion(fecha: dt.date) -> GtfsFeed:
    cfg = next(
        c for c in load_feeds(SOURCES) if c.operator_id == "renfe" and c.retrieved_on == fecha
    )
    return read_feed(
        DATA_DIR / cfg.file,
        stop_id_prefix=cfg.stop_id_prefix,
        stop_id_aliases=cfg.stop_id_aliases,
        train_number_field=cfg.train_number_field,
        trip_changes=cfg.trip_changes,
    )


@pytest.mark.parametrize(
    ("ramal", "tronco", "nodos", "longitudes", "velocidad"),
    [
        (
            "tortosa-l-aldea",
            "valencia-castello-tarragona",
            ["tortosa", "campredo", "l-aldea-amposta-tortosa"],
            [6.480, 5.374],
            155,
        ),
        (
            "salou-tarragona",
            "tarragona-barcelona",
            ["salou-port-aventura", "tarragona"],
            [10.031],
            140,
        ),
    ],
)
def test_empalme_en_la_estacion_compartida(
    ramal: str, tronco: str, nodos: list[str], longitudes: list[float], velocidad: int
) -> None:
    net = _linea(ramal)
    parent = _linea(tronco)
    assert [n.spec.id for n in net.nodes] == nodos
    assert [n.spec.id for n in net.nodes if n.spec.shared] == nodos[-1:]
    common = parent.node(nodos[-1])
    assert not common.spec.shared
    assert net.nodes[-1].spec.position == common.spec.position
    assert net.spec.line.gauge_mm == 1668
    assert net.spec.line.electrification == "3 kV CC"
    assert not net.line.gaps_km and not net.line.joins_km
    assert [s.length_km for s in net.segments] == pytest.approx(longitudes, abs=0.001)
    for segment in net.segments:
        assert segment.source_id == "adif-tramos-v68"
        assert segment.tracks == 1 and segment.max_speed_kmh == velocidad
        assert segment.attributes["proteccion_tren"].value == "asfa"
        assert segment.attributes["bloqueo"].value == "bau"
        assert segment.attributes["mando"].value == "ctc"


@pytest.mark.parametrize(
    "fecha", [dt.date(2026, 11, d) for d in (8, 12, 17)] + [dt.date(2026, 12, 16)]
)
def test_salou_solo_incluye_los_regionales_de_la_r17(fecha: dt.date) -> None:
    feed = _edicion(fecha)
    ramal = _linea("salou-tarragona")
    costa = _linea("tarragona-barcelona")
    viajes = select_trips_for_spec(feed, ramal.spec)
    ids = {t.trip_id for t in viajes}
    excluidos = [
        t for t in feed.trips.values() if "65411" in feed.stop_ids_of(t) and t.trip_id not in ids
    ]
    assert len(excluidos) == (32 if fecha.month == 12 else 16)
    assert {t.train_number for t in excluidos} == {str(n) for n in range(15210, 15226)}
    assert all(feed.stop_ids_of(t) == {"65411", "71500"} for t in excluidos)
    assert {t.train_number for t in viajes} == {str(n) for n in range(15060, 15066)}
    assert ids <= {t.trip_id for t in select_trips_for_spec(feed, costa.spec)}
    dias = Counter(d for t in viajes for d in feed.service_dates[t.service_id])
    assert set(dias.values()) == {6}
    if fecha.month == 12:
        assert len(viajes) == 18 and len(dias) == 41
        for t in viajes:
            (paso,) = _pasos(t, feed, ramal, costa)
            assert paso.kind == "publicado" and not paso.later_passes
            assert paso.km_increasing == (t.stop_times[0].stop_id == "65411")
            if dt.date(2026, 12, 18) in feed.service_dates[t.service_id]:
                assert {t.stop_times[0].stop_id, t.stop_times[-1].stop_id} == {"65411", "71600"}


def test_l_aldea_comparte_el_punto_del_mapa_entre_la_600_y_la_620() -> None:
    costa = _linea("valencia-castello-tarragona")
    ramal = _linea("tortosa-l-aldea")
    aldea = "l-aldea-amposta-tortosa"
    (entrada,) = [s for s in costa.segments if s.to_node.spec.id == aldea]
    (salida,) = [s for s in costa.segments if s.from_node.spec.id == aldea]
    assert entrada.from_node.spec.id == "ulldecona-alcanar-la-senia"
    assert salida.to_node.spec.id == "camarles-deltebre"
    extremo = ramal.segments[-1]
    assert extremo.from_node.spec.id == "campredo"
    for xy in [entrada.coords[-1], salida.coords[0], extremo.coords[-1]]:
        assert xy == pytest.approx((0.61427751017, 40.75371611887), abs=1e-8)
    assert entrada.coords[-1] == salida.coords[0]
    assert entrada.coords[-1] == pytest.approx(extremo.coords[-1], abs=1e-9)


def test_cambio_de_sentido_en_tortosa_y_continuidad_en_l_aldea() -> None:
    ramal = _linea("tortosa-l-aldea")
    costa = _linea("valencia-castello-tarragona")
    feed = _edicion(dt.date(2026, 12, 16))
    viajes = select_trips_for_spec(feed, ramal.spec)
    assert len(viajes) == 93
    assert sum(len(feed.service_dates[t.service_id]) for t in viajes) == 1140
    for dia in (dt.date(2026, 12, 18), dt.date(2026, 12, 23), dt.date(2027, 1, 15)):
        vuelven = {"18054", "18055", "18096"}
        if dia > dt.date(2026, 12, 21):
            vuelven.add("18093")
        observados = set()
        for trip in viajes:
            if dia not in feed.service_dates[trip.service_id]:
                continue
            pasos = _pasos(trip, feed, ramal, costa)
            assert len(pasos) == 2
            if trip.train_number in {"35869", "35968"}:
                assert trip.product == "Avant Exprés" and "65401" not in feed.stop_ids_of(trip)
            if trip.train_number not in vuelven:
                assert all(not p.later_passes for p in pasos)
                continue
            observados.add(trip.train_number)
            for paso in pasos:
                (vuelta,) = paso.later_passes
                assert paso.km_increasing is False and vuelta.km_increasing is True
                assert paso.exit_s is not None and vuelta.enter_s is not None
                assert paso.exit_s <= vuelta.enter_s
            acceso = next(p for p in pasos if ":campredo:l-aldea-" in p.segment_id)
            sur = next(
                p
                for p in _pasos(trip, feed, costa, ramal)
                if ":ulldecona-alcanar-la-senia:l-aldea-" in p.segment_id
            )
            desde_sur = trip.train_number in {"18054", "18096"}
            llegada = sur.exit_s if desde_sur else acceso.later_passes[0].exit_s
            salida = acceso.enter_s if desde_sur else sur.enter_s
            assert llegada is not None and salida is not None
            visitas = [s for s in trip.stop_times if s.stop_id == "65402"]
            if dia < dt.date(2027, 1, 15):
                assert len(visitas) == 2
                parada = visitas[0 if desde_sur else 1]
                assert (llegada, salida) == (parada.arrival_s, parada.departure_s)
            else:
                assert len(visitas) == 1
                assert salida == pytest.approx(llegada, abs=0.01, rel=0)
        assert observados == vuelven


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
