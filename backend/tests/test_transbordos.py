"""Contraste de los servicios combinados del cambio de temporada de diciembre."""

from __future__ import annotations

import datetime as dt

import pytest
from conftest import DATA_DIR, SOURCES, TARRAGONA_BARCELONA_SPEC
from pydantic import ValidationError

from oniel.gtfs.changes import keep_rail
from oniel.gtfs.reader import GtfsStopTime, GtfsTrip, read_feed
from oniel.gtfs.trips import route_for_trip
from oniel.network.spec import TripChange, load_feeds, load_network_spec


def test_se_recorta_solo_el_extremo_de_carretera_en_los_dos_sentidos() -> None:
    def service(key: str, codes: str) -> GtfsTrip:
        calls = [
            GtfsStopTime(i, stop, i * 120, i * 120 + 60, 0, 0) for i, stop in enumerate(codes, 1)
        ]
        return GtfsTrip(key, "ruta", "día", "123", "Regional", calls)

    trains = {"ida": service("ida", "abcd"), "vuelta": service("vuelta", "dcba")}
    leg = TripChange(source_id="plan", road=["a", "b"], trip_ids=["ida", "vuelta"])
    keep_rail(trains, [leg])
    assert [s.stop_id for s in trains["ida"].stop_times] == ["c", "d"]
    assert [s.stop_id for s in trains["vuelta"].stop_times] == ["d", "c"]
    assert [(s.seq, s.arrival_s) for s in trains["ida"].stop_times] == [(1, 360), (2, 480)]
    assert [(s.seq, s.arrival_s) for s in trains["vuelta"].stop_times] == [(1, 120), (2, 240)]
    keep_rail(trains, [TripChange(source_id="plan", road="todo", trip_ids=["vuelta"])])
    assert list(trains) == ["ida"]


@pytest.mark.parametrize("stops", [["b"], ["a", "b"], ["z"]])
def test_un_recorte_interior_inexistente_o_sin_viaje_resultante_falla(stops: list[str]) -> None:
    calls = [GtfsStopTime(i, k, i, i, 0, 0) for i, k in enumerate("abc", 1)]
    trip = GtfsTrip("viaje", "ruta", "día", "123", "Regional", calls)
    leg = TripChange(source_id="plan", road=stops, trip_ids=["viaje"])
    with pytest.raises(ValueError, match="viaje"):
        keep_rail({"viaje": trip}, [leg])


def test_el_recorte_requiere_viaje_unico_y_fuente() -> None:
    with pytest.raises(ValidationError):
        TripChange(source_id="", road="todo", trip_ids=["x"])
    with pytest.raises(ValidationError):
        TripChange(source_id="plan", road=[], trip_ids=["x"])
    remove = TripChange(source_id="plan", road="todo", trip_ids=["x"])
    with pytest.raises(ValueError, match="inexistente"):
        keep_rail({}, [remove])
    with pytest.raises(ValueError, match="repetido"):
        keep_rail({"x": GtfsTrip("x", "ruta", "día", "123", "Regional")}, [remove, remove])


@pytest.mark.parametrize("difference", ["ninguna", "día", "hora", "permiso", "parada"])
def test_no_descarta_una_oferta_con_un_servicio_ferroviario_distinto(difference: str) -> None:
    start = dt.date(2026, 12, 16)
    calendar = {"tren": {start}, "enlace": {start}}
    if difference == "día":
        calendar["enlace"].add(start + dt.timedelta(days=1))
    first = GtfsStopTime(1, "a", 100, 100, 0, 0)
    end = GtfsStopTime(2, "b", 200, 200, 1, 0)
    offer = GtfsStopTime(
        1, "e" if difference == "parada" else "a", 100, 101 if difference == "hora" else 100, 1, 0
    )
    last = GtfsStopTime(2, "b", 200, 200, 0 if difference == "permiso" else 1, 0)
    road = GtfsStopTime(3, "c", 300, 300, 1, 0)
    trains = {
        "principal": GtfsTrip("principal", "ruta", "tren", "1", "MD", [first, end]),
        "mixto": GtfsTrip("mixto", "otra", "enlace", "2", "MD", [offer, last, road]),
    }
    cut = TripChange(source_id="plan", road=["c"], trip_ids=["mixto"], same_rail_as="1")
    if difference == "ninguna":
        keep_rail(trains, [cut], calendar)
        assert list(trains) == ["principal"]
    else:
        with pytest.raises(ValueError, match="no coincide"):
            keep_rail(trains, [cut], calendar)


def test_el_fichero_de_diciembre_conserva_los_trenes_y_separa_los_autobuses() -> None:
    spec = next(
        s
        for s in load_feeds(SOURCES)
        if s.operator_id == "renfe" and s.retrieved_on == dt.date(2026, 12, 16)
    )
    feed = read_feed(DATA_DIR / spec.file, trip_changes=spec.trip_changes)
    # Cuatro prolongaciones integradas, ocho variantes de la R16, el 15900 regional
    # 59 variantes menos al separar las ofertas de Jaén y el Guadalquivir
    # y las diez lanzaderas de la R13 que figuran en el cuadro regional.
    # Otras doce variantes son billetes de Proximidad de los trenes de Cádiz.
    # En Algeciras, 24 variantes de los autobuses y seis de los billetes de AVE con enlace.
    # Hay 71 variantes de Valencia a Alcoi con enlace de la C2 y autobús.
    # En Huércal-Viator, doce variantes son plazas de los trenes de Madrid.
    # Otras trece son plazas compartidas de Cartagena y autobuses por Archena.
    # Cuatro trenes de la R11 separan los días 15 y 16 de los demás.
    assert (feed.trips_in_file, len(feed.trips)) == (
        5955,
        5133 - 4 + 8 + 1 - 59 + 10 - 12 - 30 - 71 - 12 - 13 + 4,
    )
    assert (feed.feed_start, feed.feed_end) == (dt.date(2026, 12, 13), dt.date(2027, 9, 29))

    def stops(day: dt.date) -> dict[str, list[str]]:
        return {
            t.train_number: [s.stop_id for s in t.stop_times]
            for t in feed.trips.values()
            if day in feed.service_dates[t.service_id]
        }

    today = stops(dt.date(2026, 12, 16))
    assert {"02087", "02366"} <= set(today)
    assert {"37087", "37366"}.isdisjoint(today)
    assert {"11092", "11093", "11182", "11183"}.isdisjoint(today)
    assert {"37460", "37463", "38604", "38623", "38302"}.isdisjoint(today)
    assert today["17041"][0] == "37200" and today["18170"][-1] == "37200"
    assert today["35816"] == ["18000", "37200"] and today["35817"] == ["37200", "18000"]
    assert "35812" not in today and "35801" not in today and "35833" not in today
    # El 35800 es el autobús de las 07:15 desde Ciudad Real. La misma
    # serie incluye el servicio ferroviario de Tortosa a Barcelona.
    numbers = {t.train_number for t in feed.trips.values()}
    assert "35869" in numbers
    assert not numbers.intersection(
        {
            "35800",
            "17408",
            "35403",
            "35753",
            "35803",
            "35852",
            "35854",
            "18502",
            "18504",
            "18506",
            "18515",
            "17307",
        }
    )
    # Los trenes de la línea del Ebro y los que van por Sagunt sin
    # continuar a Teruel siguen incluidos en el mismo fichero.
    assert "81100" in today["37437"] and "65200" in today["14022"]
    assert today["18093"][-1] == "65400"
    assert today["35093"][:3] == ["65400", "65402", "65314"]
    assert today["01460"][:4] == ["61307", "61304", "61303", "61200"]
    assert today["01463"][-4:] == ["61200", "61303", "61304", "61307"]
    assert "06006" not in today["01460"] + today["01463"]
    assert today["00420"][0] == "22402" and today["00421"][-1] == "22402"
    # El transbordo se hace en Guillarei. O Porriño y Redondela quedan en el tramo por carretera.
    for number in ("12607", "12608", "12614", "12623"):
        if number in today:
            assert today[number][0 if number in ("12608", "12614") else -1] == "22200"
            assert not {"22308", "22300", "22201"}.intersection(today[number])
    assert {"12607", "12608"} <= today.keys()
    for i in range(41):
        day = stops(dt.date(2026, 12, 15) + dt.timedelta(days=i))
        assert day["17902"][-1] == "40100" and day["17907"][0] == "40100"
        assert not {"35807", "35902"}.intersection(day)
    assert "37700" not in today["18170"]
    assert "37300" in today["18330"] and "37300" in today["18331"]
    assert today["00530"][-1] == "11600" and today["00533"][0] == "11600"

    # Dos días de refuerzos por Alcázar y Manzanares, en ambos sentidos.
    # Ni una parada comercial en el enlace ni el autobús a Puertollano.
    outward = {"35816", "35822", "35824", "35832"}
    inward = {"35817", "35825", "35835", "35845"}
    for line in ("convencional-madrid-alcazar-cordoba", "manzanares-ciudad-real"):
        network = load_network_spec(DATA_DIR / f"curated/{line}.json")
        days: set[tuple[dt.date, str]] = set()
        for train in feed.trips.values():
            rule = route_for_trip(network, train)
            if rule is None or rule.override.id != "refuerzos-ciudad-real-diciembre-2026":
                continue
            assert train.product == "Avant"
            expected = ["18000", "37200"] if train.train_number in outward else ["37200", "18000"]
            assert [s.stop_id for s in train.stop_times] == expected
            assert [rule.first_stop_id, rule.last_stop_id] == expected
            for service_day in feed.service_dates[train.service_id]:
                assert (service_day, train.train_number) not in days
                days.add((service_day, train.train_number))
        assert days == {(dt.date(2026, 12, d), n) for d in (15, 16) for n in outward | inward}

    # El transbordo a la R2 no es un tren regional. Ocho trenes directos
    # siguen por el interior sin pasar por Vilanova.
    coast = load_network_spec(TARRAGONA_BARCELONA_SPEC)
    via = {"15032", "15035", "17050", "17056", "17501", "17505", "18093", "18096"}
    for i in range(7):
        service_day = dt.date(2026, 12, 15) + dt.timedelta(days=i)
        trains = stops(service_day)
        assert not any("71700" in codes for codes in trains.values())
        assert {k for k, v in trains.items() if "71600" in v and "71801" in v} == via
        for num in via:
            trip = next(
                t
                for t in feed.trips.values()
                if t.train_number == num and service_day in feed.service_dates[t.service_id]
            )
            route = route_for_trip(coast, trip)
            assert route and route.override.id == "por-vilafranca-diciembre-2026"
        tramo = ["65312", "65314", *(["65402"] if i else []), "65400", "65401"]
        assert trains["18054"][: len(tramo)] == tramo
        assert trains["18055"][-len(tramo) :] == tramo[::-1]
        assert trains["18093"][-1] == "65400"
        assert trains["14022"][:3] == ["65400", "65402", "65314"]
        assert not {"18084", "18189"} & trains.keys()
        assert trains["15047"][0] == "71600" and trains["15047"][-1] == "73100"
        assert trains["15040"][0] == "73100" and trains["15040"][-1] == "71600"
        assert not any("78400" in codes and "73100" in codes for codes in trains.values())
    normal = stops(dt.date(2026, 12, 22))
    assert normal["15047"][0] == "79400" and normal["15047"][-1] == "73100"
    assert "71700" in normal["15035"]
    assert not {"18084", "18189"} & normal.keys()
    assert normal["18054"][:6] == ["65312", "65314", "65402", "65400", "65401", "65402"]
    assert normal["18055"][-6:] == normal["18054"][5::-1]
    i_tortosa = normal["18093"].index("65400")
    assert normal["18093"][i_tortosa - 1 : i_tortosa + 3] == ["65402", "65400", "65402", "65314"]
    other = next(
        t
        for t in feed.trips.values()
        if t.train_number == "18054" and dt.date(2026, 12, 22) in feed.service_dates[t.service_id]
    )
    assert route_for_trip(coast, other) is None


def test_separar_dias_no_cambia_el_calendario_de_otro_viaje() -> None:
    start = dt.date(2026, 12, 15)
    end = dt.date(2026, 12, 22)
    days = {"compartido": {start, end}}
    calls = [GtfsStopTime(i, c, i, i, 0, 0) for i, c in enumerate("abcd", 1)]
    trains = {n: GtfsTrip(n, "ruta", "compartido", n, "Regional", calls) for n in ("1", "2")}
    change = TripChange(source_id="plan", trip_ids=["1"], period=(start, start), road=["d"])
    keep_rail(trains, [change], days)
    assert days["compartido"] == {start, end}
    assert days[trains["1"].service_id] == {end}
    assert trains["1"].stop_times == trains["2"].stop_times == calls
    partial = trains["1@2026-12-15"]
    assert days[partial.service_id] == {start} and partial.stop_times == calls[:-1]
    with pytest.raises(ValueError, match="ningún día"):
        keep_rail(trains, [change], days)


def test_un_desvio_no_puede_borrar_un_extremo_o_una_parada_ausente() -> None:
    calls = [GtfsStopTime(i, c, i, i, 0, 0) for i, c in enumerate("abcd", 1)]
    trains = {"1": GtfsTrip("1", "ruta", "día", "1", "Regional", calls)}
    for c in ("a", "d", "x"):
        with pytest.raises(ValueError, match="desvío"):
            keep_rail(trains, [TripChange(source_id="plan", trip_ids=["1"], skipped_stop=c)])
    with pytest.raises(ValidationError):
        TripChange(source_id="plan", trip_ids=["1"], skipped_stop="b", road=["c"])


def test_no_prolonga_un_tren_si_la_hora_o_los_dias_no_coinciden() -> None:
    day = dt.date(2026, 12, 16)
    days = {"uno": {day}, "dos": {day, dt.date(2026, 12, 17)}}
    calls = [GtfsStopTime(i, c, i, i, 0, 0) for i, c in enumerate("abcd", 1)]
    trains = {
        "1": GtfsTrip("1", "ruta", "uno", "1", "Regional", calls[1:]),
        "2": GtfsTrip("2", "ruta", "dos", "2", "Regional", calls),
    }
    change = TripChange(source_id="plan", trip_ids=["2"], extension_of="1", join_at="b")
    with pytest.raises(ValueError, match="mismos días"):
        keep_rail(trains, [change], days)
    days["dos"] = {day}
    trains["1"].stop_times[0] = GtfsStopTime(1, "b", 2, 3, 0, 0)
    with pytest.raises(ValueError, match="lugar y hora"):
        keep_rail(trains, [change], days)


def test_el_segundo_tren_debe_cubrir_las_llegadas_sin_nuevas_subidas() -> None:
    day = dt.date(2026, 12, 16)
    days = {"uno": {day}, "dos": {day}}

    def viajes() -> dict[str, GtfsTrip]:
        return {
            "1": GtfsTrip(
                "1",
                "ruta",
                "uno",
                "1",
                "Regional",
                [
                    GtfsStopTime(1, "a", 0, 0, 0, 1),
                    GtfsStopTime(2, "b", 120, 180, 1, 0),
                    GtfsStopTime(3, "d", 360, 360, 1, 0),
                ],
            ),
            "2": GtfsTrip(
                "2",
                "ruta",
                "dos",
                "2",
                "Regional",
                [
                    GtfsStopTime(1, "b", 180, 180, 0, 1),
                    GtfsStopTime(2, "c", 240, 300, 0, 0),
                    GtfsStopTime(3, "d", 360, 360, 1, 0),
                ],
            ),
        }

    change = TripChange(source_id="cuadro", trip_ids=["1"], transfer_to="2", join_at="b")
    trains = viajes()
    keep_rail(trains, [change], days)
    assert trains["1"].stop_times[-1] == GtfsStopTime(2, "b", 120, 120, 1, 0)
    assert len(trains["2"].stop_times) == 3
    for code, call, error in [
        ("1", GtfsStopTime(2, "b", 120, 180, 0, 0), "admite subidas"),
        ("1", GtfsStopTime(2, "b", 120, 180, 1, 1), "bajada"),
        ("2", GtfsStopTime(1, "b", 179, 179, 0, 1), "Salida distinta"),
        ("2", GtfsStopTime(3, "d", 361, 361, 1, 0), "Llegada distinta"),
        ("2", GtfsStopTime(3, "d", 360, 360, 1, 1), "Llegada distinta"),
    ]:
        trains = viajes()
        trains[code].stop_times[call.seq - 1] = call
        with pytest.raises(ValueError, match=error):
            keep_rail(trains, [change], days)
    with pytest.raises(ValueError, match="mismos días"):
        keep_rail(viajes(), [change], {"uno": {day}, "dos": set()})


def test_las_cuatro_paradas_diarias_de_l_aldea_coinciden_con_el_gtfs_de_la_r16() -> None:
    import csv

    spec = next(
        s
        for s in load_feeds(SOURCES)
        if s.operator_id == "renfe" and s.retrieved_on == dt.date(2026, 12, 16)
    )
    feed = read_feed(DATA_DIR / spec.file, trip_changes=spec.trip_changes)
    with (DATA_DIR / "raw/renfe/r16_l_aldea_2026-12-16.csv").open(
        newline="", encoding="utf-8"
    ) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 120
    timetable = {(dt.date.fromisoformat(r["service_date"]), r["trip_id"][-8:-3]): r for r in rows}
    visits = set()
    for day in (dt.date(2026, 12, 15) + dt.timedelta(days=i) for i in range(41)):
        trens = {
            t.train_number: t.stop_times
            for t in feed.trips.values()
            if day in feed.service_dates[t.service_id]
            and t.train_number
            in {"18054", "18055", "18084", "18189", "18093", "18096", "14022", "35093"}
        }
        obras = day <= dt.date(2026, 12, 21)
        assert set(trens) == {"18054", "18055", "18093", "18096", "14022"} | (
            {"35093"} if obras else set()
        )
        if obras:
            assert trens["18093"][-1].stop_id == "65400"
            assert trens["18093"][-1].arrival_s == 12 * 3600 + 49 * 60
            assert trens["14022"][0].departure_s == 13 * 3600 + 35 * 60
            assert trens["35093"][0].departure_s == 12 * 3600 + 20 * 60
        for num in ("18054", "18055"):
            tortosa = next(s for s in trens[num] if s.stop_id == "65400")
            assert (tortosa.pickup_type, tortosa.drop_off_type) == (0, 0)
        for key, num in [
            ("18052", "18054"),
            ("18056", "18055"),
            ("18094", "35093" if obras else "18093"),
            ("18096", "18096"),
        ]:
            calls = trens[num]
            end = [s.stop_id for s in calls].index("65400")
            stop = calls[end + (-1 if key in {"18052", "18096"} else 1)]
            if (day, key) not in timetable:
                assert stop.stop_id == "65314"
                continue
            row = timetable[day, key]
            assert stop.stop_id == row["stop_id"] == "65402"
            assert (stop.pickup_type, stop.drop_off_type) == (0, 0)
            for seconds, field in [
                (stop.arrival_s, "arrival_time"),
                (stop.departure_s, "departure_time"),
            ]:
                h, m, s = map(int, row[field].split(":"))
                assert seconds == 3600 * h + 60 * m + s
            visits.add((day, key))
    assert visits == set(timetable)


def test_parada_adicional_ajustada_al_horario_en_ambos_extremos() -> None:
    from oniel.network.spec import AdditionalCall

    day = dt.date(2026, 12, 18)
    days = {"a": {day}}
    stops = [GtfsStopTime(1, "x", 0, 60, 0, 1), GtfsStopTime(2, "z", 180, 180, 1, 0)]
    extra = AdditionalCall(
        between=("x", "z"),
        stop_id="y",
        arrival_s=60,
        departure_s=180,
        pickup_type=0,
        drop_off_type=0,
    )
    change = TripChange(
        source_id="regional", trip_ids=["a"], period=(day, day), additional_call=extra
    )
    for call in (
        extra.model_copy(update={"arrival_s": 59}),
        extra.model_copy(update={"departure_s": 181}),
        extra.model_copy(update={"between": ("z", "x")}),
    ):
        with pytest.raises(ValueError, match="intervalo único"):
            keep_rail(
                {"a": GtfsTrip("a", "ruta", "a", "A", "Regional", stops)},
                [change.model_copy(update={"additional_call": call})],
                days,
            )
    trip = GtfsTrip("a", "ruta", "a", "A", "Regional", stops)
    keep_rail({"a": trip}, [change], days)
    assert [(s.seq, s.stop_id) for s in trip.stop_times] == [(1, "x"), (2, "y"), (3, "z")]


@pytest.mark.parametrize(
    ("first", "raw", "kept", "number_count"),
    # Dieciséis variantes de seis números comparten servicio con los regionales de Cádiz.
    # El plan de Algeciras da 28 variantes de doce números en cada nueva edición.
    # De Valencia a Alcoi se excluyen 79 variantes, 16 números el primer día de cada edición.
    # En Huércal-Viator se integran diez variantes de dos números.
    # Se apartan otras dieciséis de cinco billetes compartidos y cuatro autobuses.
    [
        (
            17,
            6015,
            5123 - 65 + 10 - 16 - 28 - 79 - 10 - 16 + 4,
            1303 - 18 + 10 - 6 - 12 - 16 - 2 - 9,
        ),
        (18, 5971, 5020 - 16 - 28 - 79 - 10 - 16 + 2, 1317 - 6 - 12 - 16 - 2 - 9),
    ],
)
def test_el_relevo_conserva_el_dia_anterior_y_no_duplica_el_regional_de_portbou(
    first: int, raw: int, kept: int, number_count: int
) -> None:
    start = dt.date(2026, 12, first)
    spec = next(
        s for s in load_feeds(SOURCES) if s.operator_id == "renfe" and s.retrieved_on == start
    )
    assert spec.active_from == start
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    assert (feed.trips_in_file, len(feed.trips)) == (raw, kept)
    assert feed.feed_start == start and feed.feed_end == dt.date(2027, 9, 29)
    assert min(feed.daily_numbers()) == start
    assert feed.daily_numbers()[start] == number_count
    en_fecha = {
        t.train_number for t in feed.trips.values() if start in feed.service_dates[t.service_id]
    }
    assert {"13003", "13015", "13020", "13030", "13031", "13032"} <= en_fecha
    assert {"38103", "38015", "38120", "38030", "38031", "38032"}.isdisjoint(en_fecha)
    # El 38003, a pesar de la numeración, sigue siendo un servicio independiente.
    assert "38003" in en_fecha
    assert {"02087", "02366"} <= set(en_fecha)
    assert {"37087", "37366"}.isdisjoint(en_fecha)
    assert {"11092", "11093", "11182", "11183"}.isdisjoint(en_fecha)
    assert {"37460", "37463", "38604", "38623", "38302"}.isdisjoint(en_fecha)
    assert [c.regional_offer.route for c in spec.trip_changes if c.regional_offer] == ["R13"]
    numbers = {t.train_number for t in feed.trips.values()}
    assert (
        not {
            "35807",
            "35902",
            "35828",
            "17408",
            "35403",
            "35753",
            "35803",
            "18502",
            "18504",
            "18506",
            "18515",
            "17307",
        }
        & numbers
    )
    for day in {start, dt.date(2026, 12, 18), dt.date(2027, 1, 15)}:
        runs = [t for t in feed.trips.values() if day in feed.service_dates[t.service_id]]
        stops = {t.train_number: [s.stop_id for s in t.stop_times] for t in runs}
        assert len(stops) == len(runs)
        assert stops["17902"][-1] == stops["17907"][0] == "40100"
        assert stops["18330"][-1] == stops["18331"][0] == "37606"
        assert stops["17041"][0] == stops["18170"][-1] == "37200"
        if day.month == 12:
            assert stops["15900"][0] == "71801"
            assert stops["15900"][-1] == "79316"
            assert len(stops["15900"]) == 28


def test_autobuses_en_dias_discontinuos_sin_extenderlos_a_los_intermedios() -> None:
    sabado = dt.date(2026, 11, 21)
    domingo = sabado + dt.timedelta(days=1)
    siguiente = sabado + dt.timedelta(days=7)
    ultimo = dt.date(2026, 12, 12)
    dates = {"servicio": {sabado, domingo, siguiente, ultimo}}
    calls = [GtfsStopTime(i, stop, i * 120, i * 120 + 60, 0, 0) for i, stop in enumerate("abcd", 1)]
    trips = {
        t: GtfsTrip(t, "ruta", "servicio", n, "Regional", calls)
        for t, n in [("uno", "10"), ("dos", "11")]
    }
    bus = TripChange(
        source_id="aviso",
        trip_ids=["uno"],
        road=["d"],
        transfer_stop="c",
        road_dates=(sabado, domingo, ultimo),
    )
    keep_rail(trips, [bus], dates)
    corto = trips["uno@2026-11-21"]
    assert dates[corto.service_id] == {sabado, domingo, ultimo}
    assert [s.stop_id for s in corto.stop_times] == list("abc")
    assert corto.stop_times[-1].departure_s == corto.stop_times[-1].arrival_s == 360
    assert dates[trips["uno"].service_id] == {siguiente}
    assert dates[trips["dos"].service_id] == {sabado, domingo, siguiente, ultimo}
    assert trips["uno"].stop_times == trips["dos"].stop_times == calls
    assert calls[2].departure_s == 420


def test_se_rechazan_fechas_ambiguas_o_ajenas_al_viaje_del_autobus() -> None:
    a, b = dt.date(2026, 11, 21), dt.date(2026, 12, 12)
    for dias in [(), (b, a), (a, a)]:
        with pytest.raises(ValidationError):
            TripChange(source_id="aviso", trip_ids=["tren"], road="todo", road_dates=dias)
    with pytest.raises(ValidationError, match="excluyen el periodo"):
        TripChange(
            source_id="aviso", trip_ids=["tren"], road="todo", period=(a, b), road_dates=(a,)
        )
    with pytest.raises(ValidationError, match="requieren carretera"):
        TripChange(source_id="aviso", trip_ids=["tren"], skipped_stop="c", road_dates=(a,))
    bus = TripChange(source_id="aviso", trip_ids=["tren"], road="todo", road_dates=(a, b))
    trips = {"tren": GtfsTrip("tren", "ruta", "servicio", "10", "Regional", [])}
    dates = {"servicio": {a}}
    with pytest.raises(ValueError, match="ajeno al calendario"):
        keep_rail(trips, [bus], dates)
    assert list(trips) == ["tren"]
    assert dates == {"servicio": {a}}
    with pytest.raises(ValueError, match="sin calendario"):
        keep_rail(trips, [bus])
