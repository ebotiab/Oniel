"""Una plaza regional puede usar otro tren solo algunos días y en parte del recorrido."""

import datetime as dt
from dataclasses import replace

import pytest

from oniel.gtfs.changes import link_seats
from oniel.gtfs.importer import _check_shared_runs, _TripPlan
from oniel.gtfs.reader import GtfsFeed, GtfsStopTime, GtfsTrip
from oniel.network.spec import RegionalSeat, TripChange
from oniel.sim.passes import SegmentPass

DIA = dt.date(2026, 12, 19)
OTRO = DIA + dt.timedelta(days=1)
PLAZA = RegionalSeat(
    regional_number="37", train_number="04", product="Intercity", stops=("a", "b", "c")
)
CAMBIO = TripChange(source_id="prueba", trip_ids=["oferta"], regional_seat=PLAZA)


def _viajes() -> GtfsFeed:
    paradas = [
        GtfsStopTime(i, s, 1000 * i, 1000 * i + 60, 0, 0)
        for i, s in enumerate(("inicio", "a", "b", "c", "fin"), 1)
    ]
    tren = GtfsTrip("viaje", "r", "diario", "04", "Intercity", paradas)
    venta = GtfsTrip(
        "oferta",
        "s",
        "especial",
        "37",
        "Regional",
        [
            replace(paradas[1], arrival_s=paradas[1].departure_s),
            paradas[2],
            replace(paradas[3], departure_s=paradas[3].arrival_s),
        ],
    )
    paradas[2] = replace(paradas[2], pickup_type=1)
    return GtfsFeed(
        "Renfe",
        {},
        {"viaje": tren, "oferta": venta},
        {"diario": {DIA, OTRO}, "especial": {DIA}},
        DIA,
        OTRO,
    )


def test_los_permisos_y_las_fechas_siguen_siendo_de_cada_billete() -> None:
    feed = _viajes()
    link_seats(feed, [])
    assert not feed.shared_runs
    link_seats(feed, [CAMBIO])
    assert feed.shared_runs == {("oferta", DIA): "viaje"}
    assert feed.trips["oferta"].stop_times[1].pickup_type == 0
    assert feed.trips["viaje"].stop_times[2].pickup_type == 1
    assert feed.daily_numbers() == {DIA: 2, OTRO: 1}


@pytest.mark.parametrize(
    "error",
    ["producto", "hora", "dia", "duda", "parada", "otra", "falta", "doble", "numero", "destino"],
)
def test_una_coincidencia_parcial_o_ambigua_no_autoriza_unir_trenes(error: str) -> None:
    feed = _viajes()
    tren = feed.trips["viaje"]
    if error == "producto":
        tren.product = "AVLO"
    if error == "hora":
        tren.stop_times[1] = replace(tren.stop_times[1], departure_s=2090)
    if error == "destino":
        tren.stop_times[3] = replace(tren.stop_times[3], arrival_s=4050)
    if error == "dia":
        feed.service_dates["diario"] = {OTRO}
    if error == "duda":
        feed.trips["otro"] = replace(tren, trip_id="otro")
    if error == "parada":
        del tren.stop_times[2]
    if error == "otra":
        feed.trips["oferta"].stop_times.reverse()
    if error == "falta":
        del feed.trips["oferta"]
    if error == "numero":
        feed.trips["oferta"].train_number = "38"
    with pytest.raises(ValueError, match="billete|Billete"):
        link_seats(feed, [CAMBIO, CAMBIO] if error == "doble" else [CAMBIO])
    assert not feed.shared_runs


def test_se_contrasta_el_recorrido_fisico_del_billete_y_su_sentido() -> None:
    feed = _viajes()
    link_seats(feed, [CAMBIO])
    paso = SegmentPass("tramo", "estimado", 1200, 1550, 42, 45, False, "Paso intermedio")
    venta = _TripPlan(feed.trips["oferta"], [], [paso])
    tren = _TripPlan(feed.trips["viaje"], [], [replace(paso, segment_id="otro"), paso])
    planes = {"oferta": venta, "viaje": tren}
    _check_shared_runs(planes, feed)
    with pytest.raises(ValueError, match="Falta el tren"):
        _check_shared_runs({"oferta": venta}, feed)
    for p in (replace(paso, segment_id="paralelo"), replace(paso, km_increasing=True)):
        venta.passes = [p]
        with pytest.raises(ValueError, match="tramos distintos"):
            _check_shared_runs(planes, feed)
