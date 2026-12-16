"""El Raiano recorre la 508 española y no la entrada de la 026 a Badajoz."""

from __future__ import annotations

import datetime as dt

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

LINE = DATA_DIR / "curated" / "badajoz-elvas.json"


def test_la_508_termina_en_la_frontera_y_comparte_la_estacion_de_badajoz() -> None:
    spec = load_network_spec(LINE)
    network = build_network(spec, DATA_DIR)
    start, limit = network.nodes
    assert start.spec.id == "badajoz" and start.spec.shared
    assert limit.spec.kind == "referencia" and limit.spec.reference_pk_km == 517.6
    assert spec.stop_mappings["37606"].node == "badajoz"
    assert spec.stop_mappings["94_57497"].track_km == 10.715
    assert spec.stop_mappings["94_57497"].exits == ["frontera-badajoz-elvas"]
    assert not network.line.joins_km and not network.line.gaps_km
    assert network.length_km == pytest.approx(5.326, abs=0.001)
    assert spec.line.reference_length_km == 5.322
    (segment,) = network.segments
    assert segment.source_id == "adif-tramos-v68"
    assert segment.tracks == 1 and segment.max_speed_kmh == 120
    assert segment.attributes["bloqueo"].value == "bt"
    assert segment.attributes["mando"].value == "sin_ctc"
    assert segment.attributes["proteccion_tren"].value == "asfa"
    (link,) = spec.connections
    assert link.node_id == limit.spec.id and link.towards == "Elvas y Entroncamento"


def test_cuatro_regionales_diarios_con_cabecera_en_entroncamento_y_hora_de_madrid() -> None:
    (config,) = [feed for feed in load_feeds(SOURCES) if feed.operator_id == "cp"]
    assert config.product == "Regional" and not config.names_stops
    feed = read_feed(DATA_DIR / config.file)
    trips = select_trips_for_spec(feed, load_network_spec(LINE))
    assert len(trips) == len(feed.trips) == 4
    assert (feed.feed_start, feed.feed_end) == (dt.date(2026, 12, 13), dt.date(2027, 12, 11))
    days = feed.daily_numbers()
    assert len(days) == 364 and set(days.values()) == {4}
    stamps = {"481": (12, 55), "485": (17, 31), "482": (14, 9), "486": (19, 41)}
    assert {t.train_number for t in trips} == stamps.keys()
    for trip in trips:
        times = trip.stop_times
        returning = trip.train_number in {"482", "486"}
        ids = ["94_34009", "94_57497", "37606"]
        assert [t.stop_id for t in times] == (ids[::-1] if returning else ids)
        call = times[0] if returning else times[-1]
        h, m = stamps[trip.train_number]
        assert call.arrival_s == call.departure_s == h * 3600 + m * 60
        assert len(feed.service_dates[trip.service_id]) == len(days)
        assert all(a.departure_s < b.arrival_s for a, b in zip(times, times[1:], strict=False))
        if trip.train_number == "482":
            assert times[1].arrival_s == 14 * 3600 + 24 * 60 + 30
