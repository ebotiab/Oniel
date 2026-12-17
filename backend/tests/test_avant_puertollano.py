"""Avant ordinarios por la 010 tras el plan de transporte del 15 y el 16."""

import datetime as dt
from collections import Counter
from dataclasses import replace

import pytest
from conftest import DATA_DIR, SOURCES
from pydantic import ValidationError

from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.spec import NetworkSpec, ResumedService, load_feeds

START = dt.date(2026, 12, 17)
STOPS = ("60000", "37200", "37300")


def _ordinary(t: GtfsTrip) -> bool:
    stops = tuple(s.stop_id for s in t.stop_times)
    return t.product == "Avant" and stops in (STOPS, STOPS[::-1])


def _edition(day: int) -> GtfsFeed:
    config = next(
        item
        for item in load_feeds(SOURCES)
        if item.file.endswith(f"google_transit_av_ld_md_2026-12-{day}.zip")
    )
    return read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )


def test_el_horario_ordinario_no_sustituye_los_refuerzos_por_manzanares(spec: NetworkSpec) -> None:
    previous = _edition(16)
    assert previous.feed_start < START
    assert any(_ordinary(t) for t in previous.trips.values())
    assert not any(_ordinary(t) for t in select_trips_for_spec(previous, spec))


def test_los_dos_sentidos_y_las_excepciones_hasta_el_24_de_enero(spec: NetworkSpec) -> None:
    feed = _edition(17)
    assert feed.feed_start == START
    selected = [t for t in select_trips_for_spec(feed, spec) if _ordinary(t)]
    assert len(selected) == 73
    assert len({t.train_number for t in selected}) == 23
    by_date = [(day, t.train_number) for t in selected for day in feed.service_dates[t.service_id]]
    assert len(by_date) == len(set(by_date)) == 715
    daily = Counter(d for d, _ in by_date)
    assert (min(daily), max(daily)) == (START, dt.date(2027, 1, 24))
    assert Counter(daily.values()) == {22: 22, 19: 2, 14: 6, 13: 1, 12: 8}
    assert daily[START] == 22
    assert daily[dt.date(2026, 12, 19)] == 12
    assert daily[dt.date(2026, 12, 20)] == 14
    first = next(
        t
        for t in selected
        if t.train_number == "08061" and START in feed.service_dates[t.service_id]
    )
    assert [s.stop_id for s in first.stop_times] == list(reversed(STOPS))
    assert [s.departure_s // 60 for s in first.stop_times[:2]] == [365, 381]
    assert first.stop_times[-1].arrival_s // 60 == 445

    # El mismo origen y destino no bastan para atribuir el recorrido.
    for trip in (
        replace(first, product="Regional"),
        replace(first, stop_times=first.stop_times[::2]),
        replace(first, stop_times=[*first.stop_times, first.stop_times[1]]),
    ):
        assert not select_trips_for_spec(replace(feed, trips={trip.trip_id: trip}), spec)


def test_un_servicio_reanudado_necesita_dos_paradas_distintas() -> None:
    for stops in [["60000"], ["60000", "60000"]]:
        with pytest.raises(ValidationError):
            ResumedService(product="Avant", stop_ids=stops, since=START)
