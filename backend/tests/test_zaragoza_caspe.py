"""El túnel ibérico de Zaragoza y la 210 comparten trenes, pero tienen calendarios distintos."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from copy import deepcopy

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.changes import _confirm_departure
from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.spec import load_feeds, load_network_spec

TUNEL = "zaragoza-delicias-miraflores"
CASPE = "miraflores-caspe-reus"
R15 = {
    "15009",
    "15030",
    "15031",
    "15032",
    "15035",
    "15036",
    "15038",
    "15039",
    "15308",
    "15309",
    "15311",
    "17050",
    "17056",
    "17501",
    "17505",
}


def test_caspe_y_el_tunel_de_zaragoza_en_las_cinco_ediciones() -> None:
    lines = [load_network_spec(DATA_DIR / f"curated/{key}.json") for key in (TUNEL, CASPE)]
    # Trenes-día antes del recorte de cada edición por la siguiente y paradas
    # comerciales en Fuentes de Ebro y Val de Pilas (solo los regionales de Móra).
    totals = {
        (11, 8): (1377, 504, 72),
        (11, 12): (1231, 449, 65),
        (11, 17): (1044, 379, 55),
        (12, 16): (1443, 499, 43),
        (12, 17): (1351, 470, 38),
    }
    files = RegionalFiles()
    seen = set()
    for spec in load_feeds(SOURCES):
        day = spec.retrieved_on
        if spec.operator_id != "renfe" or day > dt.date(2026, 12, 17):
            continue
        feed = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=files,
        )
        key = day.month, day.day
        seen.add(key)
        trains = [list(select_trips_for_spec(feed, line)) for line in lines]
        tunnel, caspe = ({t.train_number for t in ts} for ts in trains)
        assert len(tunnel) == 52
        assert caspe == R15
        assert caspe & tunnel == {"15308", "15309", "15311", "17050", "17056", "17501", "17505"}
        assert (
            tuple(sum(len(feed.service_dates[t.service_id]) for t in ts) for ts in trains)
            == totals[key][:2]
        )
        for station in ("71103", "71205"):
            stops: Counter[str] = Counter()
            for train in trains[1]:
                if station in {s.stop_id for s in train.stop_times}:
                    stops[train.train_number] += len(feed.service_dates[train.service_id])
            assert set(stops) == {"15308", "15309", "15311"}
            assert sum(stops.values()) == totals[key][2]
        if day.month != 12:
            continue
        dep = next(
            u.confirmed_departure
            for u in spec.trip_changes
            if u.confirmed_departure and u.confirmed_departure.stop_id == "71802"
        )
        checked = set()
        for train in trains[1]:
            if train.train_number != "17501":
                continue
            (stop,) = [s for s in train.stop_times if s.stop_id == "71802"]
            for date in feed.service_dates[train.service_id]:
                assert date not in checked
                checked.add(date)
                assert (stop.arrival_s, stop.departure_s) == (
                    (32040, 32100) if date < dt.date(2026, 12, 22) else (32100, 32160)
                )
            # No sobreescribir un cambio de hora de la fuente si se vuelve a leer.
            with pytest.raises(ValueError, match="Horario incompatible"):
                _confirm_departure(deepcopy(train), dep)
        start = dt.date(2026, 12, 15) if day.day == 16 else day
        assert checked == {
            start + dt.timedelta(days=i) for i in range((dt.date(2027, 1, 7) - start).days)
        }
    assert seen == totals.keys()
