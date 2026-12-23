"""La oferta de Vilanova se confirma únicamente en los días cubiertos por los dos cuadros."""

import datetime as dt
import zipfile
from collections import defaultdict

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
from oniel.network.spec import ConfirmedDeparture, TripChange, load_feeds

FIRST = dt.date(2026, 12, 22)
LAST = dt.date(2027, 1, 15)


@pytest.mark.parametrize(
    ("edicion", "ultimo"), [(17, LAST), (18, dt.date(2027, 1, 16)), (23, dt.date(2027, 1, 21))]
)
def test_el_18098_es_el_mismo_tren_que_el_18096_desde_la_segunda_visita_a_l_aldea(
    edicion: int, ultimo: dt.date
) -> None:
    with zipfile.ZipFile(DATA_DIR / f"raw/renfe/rodalies_2026-12-{edicion}.zip") as z:
        dias = expand_calendar(_rows(z, "calendar.txt"), [])
        ofertas = {
            r["trip_id"]: r
            for r in _rows(z, "trips.txt")
            if r["trip_id"].endswith(("18096R16", "18098R16"))
        }
        llamadas: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
        for r in _rows(z, "stop_times.txt"):
            if r["trip_id"] in ofertas:
                llamadas[r["trip_id"]].append(
                    (
                        r["stop_id"],
                        parse_gtfs_time(r["arrival_time"]),
                        parse_gtfs_time(r["departure_time"]),
                    )
                )
    fragmentos = {}
    for id, oferta in ofertas.items():
        if not id.endswith("18098R16"):
            continue
        anterior = id.removesuffix("18098R16") + "18096R16"
        assert ofertas[anterior]["block_id"] == oferta["block_id"] != ""
        assert ofertas[anterior]["service_id"] == oferta["service_id"]
        assert llamadas[id][0] == llamadas[anterior][-1] == ("65402", 76380, 76440)
        assert len(llamadas[id]) == 14
        for day in dias[oferta["service_id"]]:
            assert day not in fragmentos
            fragmentos[day] = llamadas[id]
    inicio = max(FIRST, dt.date(2026, 12, edicion))
    assert set(fragmentos) == {
        inicio + dt.timedelta(days=i) for i in range((ultimo - inicio).days + 1)
    }
    spec = next(
        s
        for s in load_feeds(SOURCES)
        if s.retrieved_on == dt.date(2026, 12, edicion) and s.operator_id == "renfe"
    )
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    vistos = set()
    for t in feed.trips.values():
        assert t.train_number != "18098"
        if t.train_number != "18096":
            continue
        stops = [s.stop_id for s in t.stop_times]
        for d in feed.service_dates[t.service_id]:
            assert d not in vistos
            vistos.add(d)
            if d < FIRST:
                assert "71700" not in stops
                continue
            parada = t.stop_times[stops.index("71700")]
            assert parada.arrival_s == 82860
            if d > ultimo:
                assert parada.departure_s == 82860
                assert stops.count("65402") == 1
                continue
            assert parada.departure_s == 82920
            assert stops.count("65402") == 2 and stops[-14] == "65402"
            assert [
                (c.stop_id, c.arrival_s, c.departure_s) for c in t.stop_times[-14:]
            ] == fragmentos[d]
            assert all(s.pickup_type == 1 for s in t.stop_times[-3:])
    assert vistos == {
        dt.date(2026, 12, edicion) + dt.timedelta(days=i) for i in range(56 - edicion)
    }


def test_solo_se_mueve_la_salida_de_la_parada_y_el_dia_acreditados() -> None:
    def tren() -> GtfsTrip:
        calls = [
            GtfsStopTime(i, n, t, t, 0, 0)
            for i, (n, t) in enumerate([("a", 30), ("b", 60), ("c", 150)], 1)
        ]
        return GtfsTrip("x", "r", "s", "11", "Regional", calls)

    def cambio(stop: str = "b", old: int = 60, value: int = 90) -> TripChange:
        return TripChange(
            source_id="horario",
            trip_ids=["x"],
            period=(FIRST, FIRST),
            confirmed_departure=ConfirmedDeparture(
                stop_id=stop, arrival_s=60, original_s=old, departure_s=value
            ),
        )

    trips = {"x": tren()}
    dates = {"s": {FIRST, LAST}}
    keep_rail(trips, [cambio()], dates)
    assert len(trips) == 2
    for trip in trips.values():
        dias = dates[trip.service_id]
        assert len(dias) == 1
        c = trip.stop_times[1]
        assert (c.arrival_s, c.departure_s, c.pickup_type, c.drop_off_type) == (
            60,
            90 if FIRST in dias else 60,
            0,
            0,
        )
    assert dates["s"] == {FIRST, LAST}
    for invalid in [cambio(stop="a"), cambio(stop="d"), cambio(old=61), cambio(value=151)]:
        with pytest.raises(ValueError):
            keep_rail({"x": tren()}, [invalid], {"s": {FIRST}})
    with pytest.raises(ValueError, match="ningún día"):
        keep_rail({"x": tren()}, [cambio()], {"s": {LAST}})
    with pytest.raises(ValidationError):
        cambio(value=59)
    with pytest.raises(ValidationError):
        TripChange(
            source_id="horario", trip_ids=["x"], confirmed_departure=cambio().confirmed_departure
        )


def test_las_salidas_de_barcelona_en_el_plan_por_vilafranca() -> None:
    spec = next(
        s
        for s in load_feeds(SOURCES)
        if s.operator_id == "renfe" and s.retrieved_on == dt.date(2026, 12, 17)
    )
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    activos = set()
    for t in feed.trips.values():
        assert t.train_number not in {"33573", "33558"}
        if t.train_number != "18093":
            continue
        for day in feed.service_dates[t.service_id]:
            if day >= FIRST:
                continue
            assert day not in activos
            activos.add(day)
            assert [
                (s.stop_id, s.arrival_s, s.departure_s, s.pickup_type, s.drop_off_type)
                for s in t.stop_times[:3]
            ] == [
                ("79400", 555 * 60, 555 * 60, 0, 1),
                ("71802", 564 * 60, 565 * 60, 0, 1),
                ("71801", 569 * 60, 571 * 60, 0, 1),
            ]
            assert t.stop_times[-1].stop_id == "65400"
    assert activos == {dt.date(2026, 12, i) for i in range(17, 22)}


def test_una_salida_de_origen_exige_que_coincidan_los_dos_minutos_y_la_posicion() -> None:
    llamadas = [
        GtfsStopTime(i, n, t, t, 0, 0)
        for i, (n, t) in enumerate([("a", 30), ("b", 60), ("c", 150)], 1)
    ]

    def ejecutar(c: ConfirmedDeparture) -> GtfsTrip:
        tren = GtfsTrip("x", "r", "s", "11", "Regional", llamadas)
        regla = TripChange(
            source_id="cuadro", trip_ids=["x"], period=(FIRST, FIRST), confirmed_departure=c
        )
        keep_rail({"x": tren}, [regla], {"s": {FIRST}})
        return tren

    with pytest.raises(ValidationError):
        ConfirmedDeparture(stop_id="a", arrival_s=30, original_s=30, departure_s=45, at_origin=True)
    inicio = ConfirmedDeparture(
        stop_id="a",
        arrival_s=30,
        original_s=30,
        departure_s=45,
        confirmed_arrival_s=45,
        at_origin=True,
    )
    assert ejecutar(inicio).stop_times[0].departure_s == 45
    assert llamadas[0].departure_s == 30
    with pytest.raises(ValueError, match="parada de la salida"):
        ejecutar(inicio.model_copy(update={"stop_id": "b"}))
    with pytest.raises(ValueError, match="parada anterior"):
        ejecutar(
            ConfirmedDeparture(
                stop_id="b", arrival_s=60, original_s=60, departure_s=61, confirmed_arrival_s=30
            )
        )
    with pytest.raises(ValueError, match="incompatible"):
        ejecutar(inicio.model_copy(update={"departure_s": 60, "confirmed_arrival_s": 60}))


def test_la_parada_de_ulldecona_a_tortosa_solo_se_anade_hasta_el_21_de_enero() -> None:
    spec = next(
        s
        for s in load_feeds(SOURCES)
        if s.operator_id == "renfe" and s.retrieved_on == dt.date(2026, 12, 23)
    )
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    # El paso por L'Aldea que mira a Ulldecona no sustituye al del lado de Barcelona.
    horarios = {
        "18054": (24120, 24180),
        "18055": (81120, 81420),
        "18093": (45060, 45120),
        "18096": (73500, 73560),
    }
    dias: defaultdict[str, set[dt.date]] = defaultdict(set)
    for t in feed.trips.values():
        n = t.train_number
        if n is None or n not in horarios:
            continue
        stops = t.stop_times
        visitas = [
            (b.arrival_s, b.departure_s)
            for a, b, c in zip(stops, stops[1:], stops[2:], strict=False)
            if b.stop_id == "65402" and {a.stop_id, c.stop_id} == {"65314", "65400"}
        ]
        for day in feed.service_dates[t.service_id]:
            if day < spec.retrieved_on:
                continue
            assert day not in dias[n]
            dias[n].add(day)
            assert visitas == ([horarios[n]] if day <= dt.date(2027, 1, 21) else []), (n, day)
            if day <= dt.date(2027, 1, 21):
                assert sum(s.stop_id == "65402" for s in stops) == 2
    esperados = {spec.retrieved_on + dt.timedelta(days=i) for i in range(30)}
    assert set(dias) == set(horarios)
    assert all(esperados <= fechas for fechas in dias.values())
    assert all(dt.date(2027, 1, 22) in fechas for fechas in dias.values())
