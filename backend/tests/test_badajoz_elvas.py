"""El Raiano recorre la 508 española y no la entrada de la 026 a Badajoz."""

from __future__ import annotations

import datetime as dt
import hashlib

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.domain.availability import availability
from oniel.domain.schemas import DatasetOut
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
    assert spec.stop_mappings["94_57604"].node == "frontera-badajoz-elvas"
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


@pytest.mark.parametrize("edition", [16, 19, 22])
def test_raiano_con_cabecera_en_entroncamento_y_hora_de_madrid(edition: int) -> None:
    (config,) = [
        feed
        for feed in load_feeds(SOURCES)
        if feed.operator_id == "cp" and feed.retrieved_on == dt.date(2026, 12, edition)
    ]
    recent = edition >= 19
    assert config.active_from == (dt.date(2026, 12, edition) if recent else None)
    assert config.product == "Regional" and not config.names_stops
    feed = read_feed(DATA_DIR / config.file)
    trips = select_trips_for_spec(feed, load_network_spec(LINE))
    assert len(trips) == len(feed.trips) == (6 if recent else 4)
    assert (feed.feed_start, feed.feed_end) == (dt.date(2026, 12, 13), dt.date(2027, 12, 11))
    days = feed.daily_numbers()
    christmas = dt.date(2026, 12, 25)
    assert len(days) == 364 and set(days.values()) == ({2, 4} if recent else {4})
    assert sum(days.values()) == (1454 if recent else 1456)
    assert {k for k, v in days.items() if v != 4} == ({christmas} if recent else set())
    assert {t.train_number for t in trips if christmas in feed.service_dates[t.service_id]} == (
        {"485", "486"} if recent else {"481", "482", "485", "486"}
    )
    stamps = {"481": (12, 55), "485": (17, 31), "482": (14, 9), "486": (19, 41)}
    assert {t.train_number for t in trips} == stamps.keys()
    for trip in trips:
        times = trip.stop_times
        returning = trip.train_number in {"482", "486"}
        ids = ["94_34009", "94_57497", "37606"]
        has_point = edition == 19 and trip.train_number in {"481", "482"}
        if has_point:
            ids.insert(2, "94_57604")
            point = times[1 if returning else 2]
            assert (
                point.arrival_s
                == point.departure_s
                == (14 * 3600 + 14 * 60 if returning else 12 * 3600 + 50 * 60)
            )
            assert point.pickup_type == point.drop_off_type == 1
        assert [t.stop_id for t in times] == (ids[::-1] if returning else ids)
        call = times[0] if returning else times[-1]
        h, m = stamps[trip.train_number]
        assert call.arrival_s == call.departure_s == h * 3600 + m * 60
        period = feed.service_dates[trip.service_id]
        if recent and trip.train_number in {"481", "482"}:
            assert period in (
                {d for d in days if d < christmas},
                {d for d in days if d > christmas},
            )
        else:
            assert len(period) == len(days)
        assert all(a.departure_s < b.arrival_s for a, b in zip(times, times[1:], strict=False))
        if trip.train_number == "482":
            assert times[-2].arrival_s == 14 * 3600 + 24 * 60 + 30


def test_las_supresiones_confirmadas_de_navidad_no_son_un_horario_parcial() -> None:
    datasets = []
    for cfg in load_feeds(SOURCES):
        if cfg.operator_id != "cp":
            continue
        path = DATA_DIR / cfg.file
        feed = read_feed(path, active_from=cfg.active_from)
        datasets.append(
            DatasetOut(
                id=path.stem,
                source_id=cfg.source_id,
                operator_id=cfg.operator_id,
                file=path.name,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                retrieved_on=cfg.retrieved_on,
                valid_from=feed.feed_start,
                valid_to=feed.feed_end,
            )
        )
    old, previous, active = sorted(datasets, key=lambda d: d.retrieved_on)
    holiday = dt.date(2026, 12, 25)
    for day in (24, 25, 26):
        status = availability(datasets, dt.date(2026, 12, day), location="badajoz-elvas")
        assert not status.missing
        assert not status.partial
        assert status.warnings(["renfe"])["partial_operator_ids"] == []
    assert (
        availability(datasets, holiday, location="badajoz").warnings(["cp", "renfe"])[
            "partial_operator_ids"
        ]
        == []
    )
    assert not availability([old], holiday).partial
    assert not availability([old, previous], holiday).partial
    assert not availability([active], holiday).partial
    next_feed = active.model_copy(
        update={"sha256": "otra-huella", "retrieved_on": dt.date(2026, 12, 23)}
    )
    assert not availability([next_feed, *datasets], holiday).partial
