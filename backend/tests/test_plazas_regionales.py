"""Las plazas regionales permiten bajar o subir en un extremo del mismo tren."""

import datetime as dt
from dataclasses import replace

import pytest
from pydantic import ValidationError

from oniel.gtfs.changes import keep_rail
from oniel.gtfs.reader import GtfsStopTime, GtfsTrip
from oniel.network.spec import SharedSection, TripChange


def _offers(
    reverse: bool = False,
) -> tuple[dict[str, GtfsTrip], list[TripChange], dict[str, set[dt.date]]]:
    calls = [
        GtfsStopTime(1, "A", 60, 60, 0, 1),
        GtfsStopTime(2, "B", 90, 100, 0, 1),
        GtfsStopTime(3, "C", 180, 240, 0, 1),
        GtfsStopTime(4, "D", 330, 330, 1, 0),
    ]
    short = [
        calls[0],
        replace(calls[1], drop_off_type=0),
        replace(calls[2], departure_s=180, pickup_type=1, drop_off_type=0),
    ]
    section = SharedSection(train_number="1", regional_drop_offs=("B", "C"))
    if reverse:

        def back(row: list[GtfsStopTime]) -> list[GtfsStopTime]:
            return [
                GtfsStopTime(
                    i,
                    t.stop_id,
                    400 - t.departure_s,
                    400 - t.arrival_s,
                    t.drop_off_type,
                    t.pickup_type,
                )
                for i, t in enumerate(reversed(row), 1)
            ]

        calls, short = back(calls), back(short)
        section = SharedSection(train_number="1", regional_pickups=("C", "B"))
    train = GtfsTrip("tren", "IC", "largo", "1", "Intercity", calls)
    offer = GtfsTrip("plaza", "MD", "uno", "2", "Regional", short)
    trips = {
        "tren": train,
        "plaza": offer,
        "otra": replace(offer, trip_id="otra", service_id="dos"),
    }
    rule = TripChange(source_id="cuadro", trip_ids=["plaza", "otra"], shared_section=section)
    d = dt.date(2026, 12, 30)
    e = d + dt.timedelta(days=1)
    dates = {"largo": {d, e}, "uno": {d}, "dos": {e}}
    return trips, [rule], dates


@pytest.mark.parametrize("reverse", [False, True])
def test_dos_calendarios_de_venta_cubren_el_tren_y_solo_abren_las_paradas_declaradas(
    reverse: bool,
) -> None:
    trips, rules, days = _offers(reverse)
    before = trips["tren"].stop_times.copy()
    keep_rail(trips, rules, days)
    assert list(trips) == ["tren"]
    result = trips["tren"].stop_times
    assert result[0] == before[0]
    assert result[-1] == before[-1]
    assert result[1:3] == [replace(t, pickup_type=0, drop_off_type=0) for t in before[1:3]]


@pytest.mark.parametrize(
    "case",
    [
        "día",
        "dos veces",
        "hora",
        "ya permitido",
        "billete sin permiso",
        "sin origen",
        "otro tren",
        "sin regla",
    ],
)
def test_falla_antes_de_cambiar_permisos_si_no_coinciden_todos_los_dias_y_paradas(
    case: str,
) -> None:
    trips, rules, days = _offers()
    train = trips["tren"]
    if case == "día":
        days["largo"].add(dt.date(2027, 1, 1))
    elif case == "dos veces":
        days["dos"].update(days["uno"])
    elif case == "hora":
        trips["otra"].stop_times[1] = replace(trips["otra"].stop_times[1], departure_s=110)
    elif case == "ya permitido":
        train.stop_times[1] = replace(train.stop_times[1], drop_off_type=0)
    elif case == "billete sin permiso":
        trips["plaza"].stop_times[1] = replace(trips["plaza"].stop_times[1], drop_off_type=1)
    elif case == "sin origen":
        train.stop_times.insert(0, GtfsStopTime(0, "origen", 0, 0, 0, 1))
    elif case == "otro tren":
        trips["otro"] = replace(train, trip_id="otro")
    elif case == "sin regla":
        rules[0].shared_section = SharedSection(train_number="1")
    original = train.stop_times.copy()
    with pytest.raises(ValueError, match="oferta|coincide"):
        keep_rail(trips, rules, days)
    assert train.stop_times == original
    assert {"plaza", "otra"} <= trips.keys()


def test_no_se_admiten_extremos_mezclados_ni_permisos_repetidos() -> None:
    with pytest.raises(ValidationError, match="Acceso regional"):
        SharedSection(train_number="1", regional_pickups=("A",), regional_drop_offs=("B",))
    with pytest.raises(ValidationError, match="Acceso regional"):
        SharedSection(train_number="1", regional_pickups=("A", "A"))
