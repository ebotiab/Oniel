"""Autobuses y ofertas con enlace de Algeciras en el cambio de temporada."""

import datetime as dt

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.changes import keep_rail
from oniel.gtfs.reader import GtfsFeed, GtfsStopTime, GtfsTrip, read_feed
from oniel.network.spec import SharedSection, TripChange, load_feeds

BUSES = set(
    ["13062", "13063", "13064", "13065", "13076", "13077", "35062", "35064", "35065", "35077"]
)


@pytest.mark.parametrize("dia", [16, 17, 18])
def test_las_dos_ofertas_de_cada_sentido_comparten_tren_con_el_ave_a_malaga(dia: int) -> None:
    inicio = dt.date(2026, 12, dia)
    ficha = next(
        f
        for f in load_feeds(SOURCES)
        if f.source_id == "renfe-gtfs-av-ld-md" and f.retrieved_on == inicio
    )
    fichero = DATA_DIR / ficha.file
    original = read_feed(fichero, active_from=ficha.active_from)
    limpio = read_feed(fichero, active_from=ficha.active_from, trip_changes=ficha.trip_changes)
    numeros = {t.train_number for t in limpio.trips.values()}
    assert numeros.isdisjoint(BUSES | {"09331", "09366"})
    assert not any(
        s.stop_id in {"55007", "55018", "55020"}
        for t in limpio.trips.values()
        for s in t.stop_times
    )
    # El 16 de diciembre hay una variante más por sentido.
    billetes = [
        u
        for c in ficha.trip_changes
        if c.source_id == "renfe-madrid-algeciras-2026-04"
        for u in c.trip_ids
    ]
    assert len(billetes) == (12 if dia == 16 else 8)
    for prefijo in ["093311", "093312", "093661", "093662"]:
        assert sum(u.startswith(prefijo) for u in billetes) == (3 if dia == 16 else 2)
    comerciales = BUSES | {"02082", "02193", "02197", "09331", "09366"}

    def consultar(feed: GtfsFeed, dia: dt.date) -> dict[str, GtfsTrip]:
        viajes = [
            t
            for t in feed.trips.values()
            if t.train_number in comerciales and dia in feed.service_dates[t.service_id]
        ]
        r = {t.train_number: t for t in viajes}
        assert len(r) == len(viajes)
        return r

    fin = dt.date(2027, 1, 24)
    for i in range((fin - inicio).days + 1):
        fecha = inicio + dt.timedelta(days=i)
        antes = consultar(original, fecha)
        despues = consultar(limpio, fecha)
        buses = BUSES.copy()
        if fecha in {dt.date(2026, 12, 25), dt.date(2027, 1, 1)}:
            buses.remove("13063")
        if fecha in {dt.date(2026, 12, 24), dt.date(2026, 12, 31)}:
            buses.remove("13076")
        assert antes.keys() & BUSES == buses
        assert antes.keys() - despues.keys() == buses | {"09331", "09366"}
        assert {"02082", "02193"} <= despues.keys()
        assert ("02197" in despues) == ("13076" in buses)
        for n in despues:
            assert despues[n].stop_times == antes[n].stop_times
        assert [s.stop_id for s in despues["02082"].stop_times] == [
            "60000",
            "50500",
            "02003",
            "54413",
        ]
        assert [s.stop_id for s in despues["02193"].stop_times] == [
            "54413",
            "02003",
            "02002",
            "50500",
            "60000",
        ]
        for ticket, ave in [("09366", "02082"), ("09331", "02193")]:

            def horas(t: GtfsTrip) -> dict[str, tuple[int, int]]:
                return {s.stop_id: (s.arrival_s, s.departure_s) for s in t.stop_times}

            t = horas(antes[ticket])
            a = horas(despues[ave])
            assert t.keys() & a.keys() == {"60000", "50500", "02003"}
            for k in ("60000", "50500"):
                assert t[k] == a[k]
            assert t["02003"][1] == a["02003"][1]


@pytest.mark.parametrize(
    "cambio",
    [
        "ninguno",
        "otra parada",
        "antes",
        "después",
        "extremo",
        "dos paradas",
        "calendario",
        "duplicada",
    ],
)
def test_la_parada_solo_del_tren_se_exige_en_su_lugar_y_a_su_hora(cambio: str) -> None:
    def parada(i: int, clave: str) -> GtfsStopTime:
        return GtfsStopTime(i, clave, i * 100, i * 100 + 20, 0, 0)

    base = [parada(1, "a"), parada(2, "b"), parada(3, "c")]
    oferta = [base[0], base[-1], parada(4, "bus")]
    if cambio == "duplicada":
        base.append(parada(4, "b"))
    if cambio == "dos paradas":
        base.insert(2, parada(2, "d"))
    dia = dt.date(2026, 12, 24)
    fechas = {"tren": {dia}, "bús": {dia}}
    if cambio == "calendario":
        fechas["bús"].add(dia + dt.timedelta(days=1))
    viajes = {
        "rail": GtfsTrip("rail", "r", "tren", "1", "AVE", base),
        "venta": GtfsTrip("venta", "s", "bús", "2", "Intercity", oferta),
    }
    stop = "a" if cambio == "extremo" else "z" if cambio == "otra parada" else "b"
    plan = TripChange(
        source_id="enlace",
        trip_ids=["venta"],
        road=["bus"],
        shared_section=SharedSection(
            train_number="1",
            train_only_stop=(
                stop,
                199 if cambio == "antes" else 200,
                221 if cambio == "después" else 220,
            ),
        ),
    )
    if cambio == "ninguno":
        keep_rail(viajes, [plan], fechas)
        assert list(viajes) == ["rail"]
        assert [t.stop_id for t in viajes["rail"].stop_times] == ["a", "b", "c"]
    else:
        with pytest.raises(ValueError, match="no coincide"):
            keep_rail(viajes, [plan], fechas)
