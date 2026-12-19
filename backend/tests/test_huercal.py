"""Trenes hasta Huércal-Viator y autobuses de enlace con Almería."""

import datetime as dt
from collections import Counter
from dataclasses import replace

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.network.spec import load_feeds

COMERCIALES = {"02087", "02366"}
PLAZAS = {"37087": "02087", "37366": "02366"}
REGIONALES = {"13940", "13942", "13944", "13946", "13951", "13953", "13955", "13957"}


@pytest.mark.parametrize("edicion", ["11-08", "11-12", "11-17", "12-16", "12-17", "12-18", "12-19"])
def test_huercal_es_el_extremo_ferroviario_en_ambos_sentidos(edicion: str) -> None:
    dia = dt.date.fromisoformat("2026-" + edicion)
    ficha = next(
        f
        for f in load_feeds(SOURCES)
        if f.source_id == "renfe-gtfs-av-ld-md" and f.retrieved_on == dia
    )
    archivo = DATA_DIR / ficha.file
    antes = read_feed(archivo, active_from=ficha.active_from)
    despues = read_feed(archivo, active_from=ficha.active_from, trip_changes=ficha.trip_changes)
    assert not any("56312" in [p.stop_id for p in t.stop_times] for t in despues.trips.values())
    assert {t.train_number for t in despues.trips.values()}.isdisjoint(PLAZAS)
    vistos: Counter[tuple[str, dt.date]] = Counter()
    for codigo, viaje in antes.trips.items():
        numero = viaje.train_number
        if numero not in REGIONALES | COMERCIALES | PLAZAS.keys():
            continue
        original = viaje.stop_times
        assert (original[0].stop_id == "56312") != (original[-1].stop_id == "56312")
        if numero in PLAZAS:
            assert codigo not in despues.trips
            continue
        tren = despues.trips[codigo]
        assert antes.service_dates[viaje.service_id] == despues.service_dates[tren.service_id]
        for fecha in despues.service_dates[tren.service_id]:
            vistos[numero, fecha] += 1
        if original[0].stop_id == "56312":
            h = original[1]
            esperado = [replace(h, arrival_s=h.departure_s, drop_off_type=1), *original[2:]]
        else:
            h = original[-2]
            esperado = [*original[:-2], replace(h, departure_s=h.arrival_s, pickup_type=1)]
        assert h.stop_id == "56310"
        assert tren.stop_times == [replace(p, seq=i) for i, p in enumerate(esperado, start=1)]

    assert {n for n, _ in vistos} == REGIONALES | COMERCIALES
    if edicion.startswith("12"):
        fin = dt.date(2027, 1, 24)
        for i in range((fin - dia).days + 1):
            fecha = dia + dt.timedelta(days=i)
            for n in REGIONALES | COMERCIALES:
                falta = (
                    n == "13946" and fecha in {dt.date(2026, 12, 24), dt.date(2026, 12, 31)}
                ) or (n == "13951" and fecha in {dt.date(2026, 12, 25), dt.date(2027, 1, 1)})
                assert vistos[n, fecha] == int(not falta), (n, fecha)
