"""Horarios ferroviarios del enlace de Sant Vicenç durante el plan de Castelldefels."""

import datetime as dt
import zipfile
from collections import Counter

import pytest
from conftest import DATA_DIR, SOURCES
from pydantic import ValidationError

from oniel.gtfs.changes import keep_rail
from oniel.gtfs.reader import (
    GtfsStopTime,
    GtfsTrip,
    _rows,
    expand_calendar,
    parse_gtfs_time,
    read_feed,
)
from oniel.network.spec import RailTerminal, TripChange, load_feeds

START = dt.date(2026, 12, 15)
END = dt.date(2026, 12, 21)
NUMBERS = {str(i) for i in (*range(18120, 18136), *range(15060, 15066), 18054, 18055)}


def test_el_minuto_y_el_sentido_en_las_dos_ediciones_y_tras_las_obras() -> None:
    with zipfile.ZipFile(DATA_DIR / "raw/renfe/rodalies_2026-12-16.zip") as z:
        days = expand_calendar(_rows(z, "calendar.txt"), [])
        trips = {
            r["trip_id"]: (r["trip_id"][-8:-3], r["service_id"])
            for r in _rows(z, "trips.txt")
            if r["trip_id"].endswith(("R16", "R17")) and r["trip_id"][-8:-3] in NUMBERS
        }
        times = {}
        for r in _rows(z, "stop_times.txt"):
            if r["trip_id"] not in trips or r["stop_id"] != "71600":
                continue
            number, service = trips[r["trip_id"]]
            for day in days[service]:
                if START <= day <= END:
                    assert r["arrival_time"] == r["departure_time"]
                    assert (day, number) not in times
                    times[day, number] = parse_gtfs_time(r["arrival_time"])
    assert len(times) == 24 * 6
    seen: Counter[tuple[dt.date, str]] = Counter()
    for spec in load_feeds(SOURCES):
        if (
            spec.retrieved_on not in (START + dt.timedelta(days=1), START + dt.timedelta(days=2))
            or spec.operator_id != "renfe"
        ):
            continue
        feed = read_feed(
            DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
        )
        for t in feed.trips.values():
            n = t.train_number
            if n not in NUMBERS:
                continue
            for day in feed.service_dates[t.service_id]:
                if day > dt.date(2026, 12, 22) or (spec.retrieved_on.day == 16 and day.day > 16):
                    continue
                if day < START:
                    continue
                assert len([c for c in t.stop_times if c.stop_id == "71600"]) == 1
                seen[day, n] += 1
                if day > END:
                    assert "79400" in {c.stop_id for c in t.stop_times}
                    continue
                assert not {c.stop_id for c in t.stop_times} & {"71801", "71802", "79400"}
                outbound = int(n) % 2 == 1
                c = t.stop_times[0 if outbound else -1]
                assert c.stop_id == "71600"
                assert (c.pickup_type != 1, c.drop_off_type != 1) == (outbound, not outbound)
                assert c.arrival_s == c.departure_s
                if day != START:
                    assert c.departure_s == times[day, n]
                elif n in {"18121", "15061", "18054", "18055", "15060"}:
                    # El 15 se contrasta con el cuadro del plan. El 15060 consta
                    # a las 11:49 en los dos ficheros de Renfe.
                    assert (
                        c.departure_s
                        == 60
                        * {"18121": 409, "15061": 559, "18054": 529, "18055": 1219, "15060": 709}[n]
                    )
    assert seen == {(START + dt.timedelta(days=i), n): 1 for i in range(8) for n in NUMBERS}


def test_no_se_aplica_un_ajuste_a_otra_hora_estacion_o_tren() -> None:
    def trips() -> dict[str, GtfsTrip]:
        calls = [
            GtfsStopTime(i, n, t, t, 0, 0)
            for i, (n, t) in enumerate([("a", 30), ("b", 60), ("c", 150)], 1)
        ]
        return {"x": GtfsTrip("x", "r", "s", "11", "Regional", calls)}

    def rule(stop: str, times: dict[str, tuple[int, int]], before: bool = True) -> TripChange:
        return TripChange(
            source_id="plan",
            trip_ids=["x"],
            period=(START, END),
            road=["a" if before else "c"],
            terminal=RailTerminal(stop_id=stop, times=times),
        )

    with pytest.raises(ValidationError):
        TripChange(
            source_id="plan",
            trip_ids=["x"],
            road="todo",
            terminal=RailTerminal(stop_id="b", times={"11": (60, 50)}),
        )
    for r in [
        rule("b", {"11": (50, 61)}),
        rule("b", {"11": (60, 150)}),
        rule("z", {"11": (60, 50)}),
        rule("b", {"12": (60, 50)}),
        rule("b", {"11": (60, 50), "12": (60, 80)}),
        rule("b", {"11": (60, 29)}, False),
    ]:
        with pytest.raises(ValueError):
            keep_rail(trips(), [r], {"s": {START}})
    trains = trips()
    keep_rail(trains, [rule("b", {"11": (60, 90)})], {"s": {START, END + dt.timedelta(days=1)}})
    assert len(trains) == 2
    assert trains["x"].stop_times[1].departure_s == 60
    assert trains["x@2026-12-15"].stop_times[0].departure_s == 90
