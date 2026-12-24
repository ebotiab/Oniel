"""Relevo del horario del 22 al 23 de diciembre en todos los días publicados."""

from __future__ import annotations

from collections import Counter
from datetime import date

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import GtfsStopTime, read_feed
from oniel.network.spec import load_feeds


def _oferta(edicion: int) -> dict[tuple[str, date], list[GtfsStopTime]]:
    fecha = date(2026, 12, edicion)
    (spec,) = (
        f for f in load_feeds(SOURCES) if f.operator_id == "renfe" and f.retrieved_on == fecha
    )
    assert spec.active_from == fecha
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    assert feed.feed_start == fecha
    oferta: dict[tuple[str, date], list[GtfsStopTime]] = {}
    for viaje in feed.trips.values():
        for dia in feed.service_dates[viaje.service_id]:
            assert dia >= fecha
            if dia >= date(2026, 12, 23):
                assert viaje.train_number
                clave = viaje.train_number, dia
                assert clave not in oferta
                oferta[clave] = viaje.stop_times
    return oferta


def test_seis_cambios_nacionales_y_diferencias_regionales_tras_separar_los_autobuses() -> None:
    anterior, actual = _oferta(22), _oferta(23)
    navidad = date(2026, 12, 25)
    anio_nuevo = date(2027, 1, 1)
    assert (len(anterior), len(actual)) == (36407, 36498)
    nochebuena = date(2026, 12, 24)
    dias_r13 = {nochebuena, *(date(2027, 1, d) for d in (1, 2, 3, 4, 5, 6, 17, 21))}
    nuevas_r13 = {(str(n), dia) for n in range(33500, 33510) for dia in dias_r13}
    assert (
        actual.keys() - anterior.keys()
        == {
            ("17132", navidad),
            ("17136", navidad),
            # El 15710 pasa del 1 de enero a la víspera de Reyes.
            ("15710", date(2027, 1, 5)),
        }
        | nuevas_r13
    )
    assert anterior.keys() - actual.keys() == {("02151", anio_nuevo), ("15710", anio_nuevo)}
    sevilla = anterior["02151", anio_nuevo]
    assert [s.stop_id for s in sevilla] == ["51003", "60000"]
    assert (sevilla[0].departure_s, sevilla[-1].arrival_s) == (55980, 65340)
    for n, fin, num_paradas, salida, llegada in (
        ("17132", "18000", 24, 67500, 75000),
        ("17136", "12006", 9, 77040, 79680),
    ):
        paradas = actual[n, navidad]
        assert (paradas[0].stop_id, paradas[-1].stop_id) == ("12100", fin)
        assert (len(paradas), paradas[0].departure_s, paradas[-1].arrival_s) == (
            num_paradas,
            salida,
            llegada,
        )
    otras = {k for k in anterior.keys() & actual.keys() if anterior[k] != actual[k]}
    xilxes = {("14461", date(2026, 12, i)) for i in [25, 26, 27]}
    enero = [date(2027, 1, d) for d in range(7, 25)]
    r11 = (
        {(n, nochebuena) for n in ("15770", "15866", "15868")}
        | {("15784", d) for d in (navidad, anio_nuevo, date(2027, 1, 6))}
        | {("15866", d) for d in enero}
        | {(n, d) for n in ("15770", "15868") for d in enero if d.weekday() < 5}
        # La salida de Portbou y la llegada a Cerbère, con las horas del regional.
        | {k for k in anterior if k[0] == "15904"}
        | {k for k in anterior if k[0] == "15918" and k[1] <= date(2027, 1, 12)}
        | {("15918", date(2027, 1, d)) for d in (15, 22, 23, 24)}
    )
    r16 = {
        (n, date(2027, 1, d)) for n in ("18054", "18055", "18093", "18096") for d in range(17, 22)
    }
    assert otras == xilxes | r11 | r16
    for clave in xilxes:
        a, b = anterior[clave], actual[clave]
        assert len(a) == len(b) == 20
        (cambio,) = [(s, t) for s, t in zip(a, b, strict=True) if s != t]
        prev, nuevo = cambio
        assert prev.stop_id == nuevo.stop_id == "65204"
        assert (prev.arrival_s, prev.departure_s) == (48600, 48660)
        assert (nuevo.arrival_s, nuevo.departure_s) == (48360, 48360)
        assert (
            (prev.pickup_type, prev.drop_off_type)
            == (nuevo.pickup_type, nuevo.drop_off_type)
            == (1, 0)
        )
    # La edición nacional carece de las lanzaderas de la R13. Siguen en el regional.
    assert Counter(n for n, dia in actual if n in {str(i) for i in range(33500, 33510)}) == {
        str(i): 19 for i in range(33500, 33510)
    }
    plan = (
        {"17402", "17408", "35402", "35403", "35408", "35531"}
        | {str(i) for i in range(17300, 17308)}
        | {str(i) for i in range(35430, 35438)}
    )
    assert not {n for n, dia in actual if date(2027, 1, 7) <= dia <= date(2027, 1, 24)} & plan
