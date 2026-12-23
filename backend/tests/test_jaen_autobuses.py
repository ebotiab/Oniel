"""Contraste del servicio real en las dos cabeceras de las obras de Despeñaperros."""

import datetime as dt
from collections import Counter
from dataclasses import replace

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.changes import keep_rail
from oniel.gtfs.reader import GtfsStopTime, GtfsTrip, read_feed
from oniel.network.spec import RailTerminal, SharedSection, TripChange, load_feeds


def test_sin_autobuses_en_las_nueve_ediciones_conservadas() -> None:
    counts = []
    for conf in load_feeds(SOURCES):
        if "google_transit_av_ld_md" not in conf.file:
            continue
        feed = read_feed(
            DATA_DIR / conf.file, trip_changes=conf.trip_changes, active_from=conf.active_from
        )
        days: Counter[tuple[str, dt.date]] = Counter()
        changes = [
            c
            for c in conf.trip_changes
            if c.source_id.startswith(
                ("renfe-md-almuradiel-", "renfe-proximidad-cordoba-", "renfe-alvia-almuradiel-")
            )
        ]
        counts.append(sum(len(c.trip_ids) for c in changes))
        for trip in feed.trips.values():
            n = trip.train_number
            stops = trip.stop_times
            assert not {s.stop_id for s in stops} & {
                "03100",
                "03001",
                "50207",
                "50300",
                "50400",
                "50403",
                "50407",
            }
            assert n not in {"35276", "35279", "13331", "13337"}
            if n in {
                "00694",
                "00697",
                "18030",
                "18031",
                "18032",
                "18033",
                "18034",
                "18035",
                "18036",
                "18037",
            }:
                if n == "18036" and stops[-1].stop_id == "60400":
                    continue  # El viaje corto de Madrid no se lleva hasta el transbordo.
                assert "50202" in {stops[0].stop_id, stops[-1].stop_id}
            elif n in {"13202", "13203", "13208", "13221", "13232", "13233"}:
                assert "50413" in {stops[0].stop_id, stops[-1].stop_id}
            elif n not in {
                "13001",
                "13003",
                "13009",
                "13011",
                "13017",
                "13035",
                "13073",
                "13079",
                "13083",
            }:
                continue
            days.update((n, day) for day in feed.service_dates[trip.service_id])
            if conf.file.endswith(
                ("12-17.zip", "12-18.zip", "12-19.zip", "12-22.zip", "12-23.zip")
            ):
                assert stops[0].pickup_type == 0 and stops[-1].drop_off_type == 0
                if n == "18031":
                    assert stops[0].arrival_s == stops[0].departure_s == 456 * 60
                elif n == "18034":
                    assert stops[-1].arrival_s == stops[-1].departure_s == 1204 * 60
                elif n == "00694":
                    assert stops[0].departure_s == 753 * 60
                elif n == "00697":
                    assert stops[-1].arrival_s == 978 * 60
                elif n == "13203":
                    assert stops[-1].arrival_s == stops[-1].departure_s == 498 * 60
                elif n == "13083":
                    assert stops[0].arrival_s == stops[0].departure_s == 996 * 60
        assert set(days.values()) == {1}
        if conf.file.endswith(("12-17.zip", "12-18.zip", "12-19.zip", "12-22.zip", "12-23.zip")):
            tally = Counter(n for n, d in days)
            menos = (conf.retrieved_on - dt.date(2026, 12, 17)).days
            # El 13202 y el 18031 descansaban el fin de semana del 19 y el 20, y el 18034, un día.
            pasados = [dt.date(2026, 12, 17) + dt.timedelta(days=i) for i in range(menos)]
            laborables = sum(d.weekday() < 5 for d in pasados)
            sin_descanso = menos - (menos > 3)
            assert {
                n: tally[n] for n in ("00694", "00697", "13202", "13203", "18031", "18034", "13083")
            } == {
                "00694": 39 - menos,
                "00697": 39 - menos,
                "13202": 24 - laborables,
                "13203": 39 - menos,
                "18031": 24 - laborables,
                "18034": 33 - sin_descanso,
                "13083": 39 - menos,
            }
            assert ("13073", dt.date(2026, 12, 24)) in days
            assert ("13073", dt.date(2026, 12, 31)) in days
    assert counts == [293, 285, 285, 250, 258, 256, 237, 217, 217]


def _train() -> GtfsTrip:
    return GtfsTrip(
        "train",
        "r",
        "daily",
        "1",
        "Regional",
        [GtfsStopTime(i + 1, code, i * 100, i * 100 + 10, 0, 0) for i, code in enumerate("ABCDE")],
    )


def test_el_transbordo_respeta_las_horas_los_permisos_y_la_estacion_vecina() -> None:
    train = _train()
    change = TripChange(source_id="f", trip_ids=["train"], road=["E"], transfer_stop="D")
    keep_rail({"train": train}, [change])
    assert train.stop_times[-1] == GtfsStopTime(4, "D", 300, 300, 1, 0)
    with pytest.raises(ValueError, match="extremo"):
        keep_rail({"train": _train()}, [change.model_copy(update={"transfer_stop": "B"})])
    day = dt.date(2026, 12, 17)
    for stop, anchor, hour in [("A", 310, 343), ("D", 310, 310), ("D", 311, 343)]:
        transfer = RailTerminal(stop_id="Z", adjacent_stop_id=stop, times={"1": (anchor, hour)})
        missing = TripChange(
            source_id="f", trip_ids=["train"], road=["E"], period=(day, day), terminal=transfer
        )
        with pytest.raises(ValueError, match="tren"):
            keep_rail({"train": _train()}, [missing], {"daily": {day}})


def test_descuenta_solo_la_misma_oferta_todos_los_dias() -> None:
    d = dt.date(2026, 12, 17)

    def check(number: int, station: str, two_days: bool = False, permission: int = 0) -> set[str]:
        train = _train()
        segment = [
            train.stop_times[1],
            GtfsStopTime(2, station, number, number, 0, 0),
            *train.stop_times[3:],
        ]
        offer = replace(
            train, trip_id="part", train_number="2", service_id="more", stop_times=segment
        )
        train.stop_times[2] = replace(train.stop_times[2], pickup_type=permission)
        trips = {"train": train, "part": offer}
        change = TripChange(
            source_id="f",
            trip_ids=["part"],
            road=["E"],
            shared_section=SharedSection(train_number="1"),
        )
        keep_rail(
            trips, [change], {"daily": {d}, "more": {d, d + dt.timedelta(days=int(two_days))}}
        )
        return set(trips)

    assert check(210, "C") == {"train"}
    for n, stop, more, perm in [
        (211, "C", False, 0),
        (210, "X", False, 0),
        (210, "C", True, 0),
        (210, "C", False, 1),
    ]:
        with pytest.raises(ValueError, match="no coincide"):
            check(n, stop, more, perm)


def test_billete_de_proximidad_sin_autobus_solo_se_funde_con_el_tren_acreditado() -> None:
    d = dt.date(2026, 12, 18)
    long = _train()
    parte = replace(
        long, trip_id="part", train_number="2", service_id="more", stop_times=long.stop_times[1:4]
    )
    cambio = TripChange(
        source_id="f", trip_ids=["part"], shared_section=SharedSection(train_number="1")
    )
    calendario = {"daily": {d}, "more": {d}}
    trenes = {"train": long, "part": parte}
    keep_rail(trenes, [cambio], calendario)
    assert list(trenes) == ["train"]
    assert trenes["train"].stop_times == _train().stop_times
    # La oferta corta sigue presente si no se ha declarado la equivalencia.
    solo = {"part": parte}
    keep_rail(solo, [], calendario)
    assert solo == {"part": parte}
    # Una fecha exclusiva o una hora distinta obliga a revisar la oferta.
    with pytest.raises(ValueError, match="no coincide"):
        keep_rail(
            {"train": _train(), "part": parte},
            [cambio],
            {"daily": {d}, "more": {d, d + dt.timedelta(days=1)}},
        )
    otro = replace(
        parte,
        stop_times=[
            parte.stop_times[0],
            replace(parte.stop_times[1], departure_s=211),
            parte.stop_times[2],
        ],
    )
    with pytest.raises(ValueError, match="no coincide"):
        keep_rail({"train": _train(), "part": otro}, [cambio], calendario)
    with pytest.raises(ValueError, match="tramo ferroviario"):
        TripChange(
            source_id="f",
            trip_ids=["part"],
            road="todo",
            shared_section=SharedSection(train_number="1"),
        )
