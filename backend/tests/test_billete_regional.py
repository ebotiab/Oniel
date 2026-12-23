"""Una plaza regional puede usar otro tren solo algunos días y en parte del recorrido."""

import datetime as dt
from collections import Counter
from dataclasses import replace

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.changes import link_seats
from oniel.gtfs.importer import (
    _check_shared_runs,
    _ParallelPass,
    _separate_observed_days,
    _TripPlan,
)
from oniel.gtfs.reader import GtfsFeed, GtfsStopTime, GtfsTrip, read_feed
from oniel.gtfs.trips import route_for_trip
from oniel.network.spec import RegionalSeat, TripChange, load_feeds, load_network_spec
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


@pytest.mark.parametrize("cruza", [False, True])
@pytest.mark.parametrize("dias", [(DIA,), (DIA, OTRO)])
def test_la_plaza_sigue_al_tren_en_las_fechas_observadas(
    cruza: bool, dias: tuple[dt.date, ...]
) -> None:
    feed = _viajes()
    feed.service_dates["especial"].add(OTRO)
    link_seats(feed, [CAMBIO])
    feed.seat_order["oferta", DIA] = 2
    previo = SegmentPass("acceso", "estimado", 1200, 1550, 42, 45, False, "Paso intermedio")
    paso = replace(previo, segment_id="recta")
    planes = {
        "oferta": _TripPlan(feed.trips["oferta"], [], [paso]),
        "viaje": _TripPlan(feed.trips["viaje"], [], [previo, paso]),
    }
    cambio = _ParallelPass("recta" if cruza else "acceso", "arco:a:b", "posición")
    variantes = {"viaje": {d: [cambio] for d in dias}}
    nuevo = _separate_observed_days(planes, feed, variantes)
    _check_shared_runs(planes, nuevo)
    assert set(variantes) == {"viaje"}
    assert feed.shared_runs == {("oferta", d): "viaje" for d in (DIA, OTRO)}
    for d in (DIA, OTRO):
        tren = f"viaje@{d}" if d in dias else "viaje"
        aplica = cruza and d in dias
        plaza = f"oferta@{d}" if aplica else "oferta"
        assert nuevo.shared_runs[plaza, d] == tren
        assert nuevo.seat_order.get((plaza, d), 1) == (2 if d == DIA else 1)
        assert [p.segment_id for p in planes[plaza].passes] == ["arco:a:b" if aplica else "recta"]
        assert planes[plaza].itinerary_sources == ({d: "posición"} if aplica else {})
        assert d in (planes[tren].active_dates or set())
    assert len(nuevo.shared_runs) == 2


def test_se_rechaza_una_variante_distinta_para_la_plaza_y_el_tren() -> None:
    feed = _viajes()
    link_seats(feed, [CAMBIO])
    paso = SegmentPass("recta", "estimado", 1200, 1550, 42, 45, False, "Paso intermedio")
    planes = {k: _TripPlan(t, [], [paso]) for k, t in feed.trips.items()}
    cambio = _ParallelPass("recta", "arco:a:b", "posición")
    with pytest.raises(ValueError, match="incompatibles"):
        _separate_observed_days(
            planes,
            feed,
            {
                "viaje": {DIA: [cambio]},
                "oferta": {DIA: [replace(cambio, replacement="enlace:a:b")]},
            },
        )


def _continuacion(feed: GtfsFeed, origen: int = 3) -> TripChange:
    tren = feed.trips["viaje"]
    siguiente = replace(
        feed.trips["oferta"],
        trip_id="segunda",
        train_number="38",
        stop_times=tren.stop_times[origen:],
    )
    feed.trips[siguiente.trip_id] = siguiente
    return TripChange(
        source_id="prueba",
        trip_ids=["segunda"],
        regional_seat=RegionalSeat(
            regional_number="38",
            train_number="04",
            product="Intercity",
            stops=tuple(s.stop_id for s in siguiente.stop_times),
        ),
    )


def test_dos_billetes_consecutivos_solo_comparten_la_estacion() -> None:
    feed = _viajes()
    cambio = _continuacion(feed)
    for orden in ([CAMBIO, cambio], [cambio, CAMBIO]):
        link_seats(feed, orden)
        assert feed.shared_runs == {("oferta", DIA): "viaje", ("segunda", DIA): "viaje"}
        assert feed.seat_order == {("oferta", DIA): 1, ("segunda", DIA): 2}
    paso = SegmentPass("a-b", "estimado", 1200, 1550, 42, 45, False, "Paso intermedio")
    vuelta = replace(paso, km_increasing=True)
    otro = replace(paso, segment_id="c-fin")
    a = _TripPlan(feed.trips["oferta"], [], [paso])
    b = _TripPlan(feed.trips["segunda"], [], [otro])
    planes = {
        "oferta": a,
        "segunda": b,
        "viaje": _TripPlan(feed.trips["viaje"], [], [paso, otro, vuelta]),
    }
    _check_shared_runs(planes, feed)
    for compartido in (paso, vuelta):
        b.passes = [compartido]
        with pytest.raises(ValueError, match="coinciden en un tramo"):
            _check_shared_runs(planes, feed)
    link_seats(feed, [cambio])
    assert feed.seat_order == {("segunda", DIA): 1}
    link_seats(feed, [])
    assert not feed.shared_runs and not feed.seat_order


@pytest.mark.parametrize("origen", [0, 1, 2])
def test_si_los_billetes_se_solapan_no_se_admite_la_segunda_oferta(origen: int) -> None:
    feed = _viajes()
    cambio = _continuacion(feed, origen)
    for orden in ([cambio, CAMBIO], [CAMBIO, cambio]):
        with pytest.raises(ValueError, match="solapados"):
            link_seats(feed, orden)
    assert not feed.shared_runs and not feed.seat_order


def test_intercity_con_plazas_regionales_entre_caceres_y_badajoz() -> None:
    config = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    )
    feed = read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )
    por_tren: Counter[tuple[str, str]] = Counter()
    fechas: set[tuple[str, dt.date]] = set()
    for (codigo, dia), viaje in feed.shared_runs.items():
        billete = feed.trips[codigo]
        n = billete.train_number
        if not n.startswith("3739"):
            continue
        tren = feed.trips[viaje]
        assert tren.product == "Intercity"
        assert DIA <= dia <= dt.date(2027, 1, 24)
        assert (n, dia) not in fechas
        fechas.add((n, dia))
        por_tren[n, tren.train_number] += 1
        paradas = [p.stop_id for p in billete.stop_times]
        assert (paradas[0], paradas[-1]) == (
            ("35400", "37606") if n in {"37390", "37392", "37394"} else ("37606", "35400")
        )
        assert ("37603" in paradas) == (n in {"37390", "37395"})
        assert ("37500" in paradas) == (n not in {"37391", "37394", "37397"})
    assert por_tren == {
        ("37390", "00190"): 29,
        ("37391", "00291"): 22,
        ("37392", "00192"): 37,
        ("37393", "00293"): 22,
        ("37394", "00194"): 28,
        ("37395", "00295"): 28,
        ("37397", "00297"): 7,
        ("37399", "00299"): 15,
    }
    assert {n for n, d in fechas if d == DIA} == {"37390", "37392", "37397", "37399"}


def test_el_mismo_avant_en_trenes_de_numeros_distintos_segun_la_fecha() -> None:
    feed = _viajes()
    oferta = feed.trips["oferta"]
    feed.trips["oferta"] = replace(oferta, product="Avant")
    tren = feed.trips["viaje"]
    feed.service_dates["especial"] = {DIA, OTRO}
    feed.service_dates["diario"] = {DIA}
    feed.service_dates["segundo"] = {OTRO}
    feed.trips["otro"] = replace(tren, trip_id="otro", service_id="segundo", train_number="05")
    with pytest.raises(ValueError, match="billete"):
        link_seats(feed, [CAMBIO])
    plaza = PLAZA.model_copy(update={"ticket_product": "Avant", "other_train_numbers": ("05",)})
    cambio = TripChange(source_id="prueba", trip_ids=["oferta"], regional_seat=plaza)
    link_seats(feed, [cambio])
    assert feed.shared_runs == {("oferta", DIA): "viaje", ("oferta", OTRO): "otro"}
    # El segundo número no permite elegir a ciegas si coinciden ambos.
    feed.service_dates["diario"].add(OTRO)
    with pytest.raises(ValueError, match="único tren"):
        link_seats(feed, [cambio])


@pytest.mark.parametrize("otros", [("37",), ("04",), ("05", "05"), ("",)])
def test_los_numeros_alternativos_se_distinguen_del_principal_y_la_oferta(
    otros: tuple[str, ...],
) -> None:
    with pytest.raises(ValueError, match="oferta regional"):
        TripChange(
            source_id="prueba",
            trip_ids=["oferta"],
            regional_seat=PLAZA.model_copy(update={"other_train_numbers": otros}),
        )


def test_avant_de_calatayud_y_zaragoza_con_respaldo_de_la_ev02() -> None:
    config = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    )
    feed = read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )
    parejas: Counter[tuple[str, str]] = Counter()
    fechas: set[tuple[str, dt.date]] = set()
    pendientes: Counter[str] = Counter()
    for billete in feed.trips.values():
        par = tuple(s.stop_id for s in billete.stop_times)
        if billete.product != "Avant" or set(par) != {"04040", "70600"}:
            continue
        n = billete.train_number
        for dia in feed.service_dates[billete.service_id]:
            assert DIA <= dia <= dt.date(2027, 1, 24)
            assert (n, dia) not in fechas
            fechas.add((n, dia))
            id_tren = feed.shared_runs.get((billete.trip_id, dia))
            if id_tren is None:
                pendientes[n] += 1
                continue
            tren = feed.trips[id_tren]
            assert tren.product == "AVE"
            assert dia in feed.service_dates[tren.service_id]
            assert par == (("70600", "04040") if int(n) % 2 else ("04040", "70600"))
            paradas = [p.stop_id for p in tren.stop_times]
            i = paradas.index(par[0])
            assert paradas[i + 1] == par[1]
            assert tren.stop_times[i].departure_s == billete.stop_times[0].departure_s
            assert tren.stop_times[i + 1].arrival_s == billete.stop_times[1].arrival_s
            parejas[n, tren.train_number] += 1
    assert len(fechas) == 279
    assert parejas == {
        ("34853", "03153"): 37,
        ("34913", "03113"): 12,
        ("34942", "03142"): 37,
        ("34943", "03143"): 31,
        ("34963", "03063"): 18,
        ("34963", "03263"): 5,
        ("34982", "03182"): 31,
    }
    assert pendientes == {"34862": 22, "34962": 37, "34972": 12, "34993": 37}


def test_los_regionales_de_miranda_usan_el_mismo_cambiador_que_el_intercity() -> None:
    config = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    )
    feed = read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )
    por_tramo = [
        (load_network_spec(DATA_DIR / "curated" / f"{nombre}.json"), regla)
        for nombre, regla in [
            ("lav-madrid-barcelona", "plazas-regional-delicias-cambiador"),
            ("enlace-cambiador-zaragoza", "regional-zaragoza-miranda"),
            ("zaragoza-castejon-logrono", "regional-miranda-por-cambiador"),
        ]
    ]
    fechas: set[tuple[str, dt.date]] = set()
    paradas = ["04040", "81202", "81200", "81108", "81100", "81002", "11200"]
    for billete in feed.trips.values():
        n = billete.train_number
        if n not in ("37437", "37438"):
            continue
        vuelta = n == "37437"
        assert billete.product == "Regional"
        par = [s.stop_id for s in billete.stop_times]
        assert par == (paradas[::-1] if vuelta else paradas)
        assert [(s.pickup_type, s.drop_off_type) for s in billete.stop_times] == [
            (0, 1),
            *[(0, 0)] * 5,
            (1, 0),
        ]
        for spec, regla in por_tramo:
            r = route_for_trip(spec, billete)
            assert r is not None and r.override.id == regla and r.reversed == vuelta
            for otro in (
                replace(billete, train_number="18000"),
                replace(billete, trip_id="otro-viaje"),
                replace(billete, shared_ticket=False),
            ):
                m = route_for_trip(spec, otro)
                assert m is None or m.override.id != regla
        for dia in feed.service_dates[billete.service_id]:
            assert (n, dia) not in fechas
            fechas.add((n, dia))
            tren = feed.trips[feed.shared_runs[billete.trip_id, dia]]
            assert tren.product == "Intercity"
            assert tren.train_number == ("00437" if vuelta else "00438")
            llamadas = tren.stop_times
            i = [s.stop_id for s in llamadas].index(par[0])
            assert [s.stop_id for s in llamadas[i : i + 7]] == par
            for j, parada in enumerate(billete.stop_times):
                if j:
                    assert parada.arrival_s == llamadas[i + j].arrival_s
                if j < 6:
                    assert parada.departure_s == llamadas[i + j].departure_s
    assert fechas == {
        (n, DIA + dt.timedelta(days=i)) for n in ("37437", "37438") for i in range(37)
    }


def test_los_regionales_de_salamanca_y_miranda_se_relevan_en_valladolid() -> None:
    config = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    )
    feed = read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )
    partes = {
        "37431": ("00631", 1, ["30100", "32004", "32003", "32002", "10500", "10600"]),
        "37631": ("00631", 2, ["10600", "11014", "11200"]),
        "37632": ("00632", 1, ["11200", "11014", "10600"]),
        "37432": ("00632", 2, ["10600", "10504", "10503", "10502", "10501", "10500", "30100"]),
    }
    comprobados = set()
    for (codigo, dia), viaje in feed.shared_runs.items():
        billete = feed.trips[codigo]
        numero = billete.train_number
        if numero not in partes:
            continue
        tren = feed.trips[viaje]
        comercial, orden, paradas = partes[numero]
        assert tren.train_number == comercial and tren.product == "Intercity"
        assert billete.product == "Regional" and billete.shared_ticket
        assert feed.seat_order[codigo, dia] == orden
        assert [p.stop_id for p in billete.stop_times] == paradas
        assert (
            dia in feed.service_dates[billete.service_id]
            and dia in feed.service_dates[tren.service_id]
        )
        assert (numero, dia) not in comprobados
        comprobados.add((numero, dia))
        va = next(p for p in tren.stop_times if p.stop_id == "10600")
        extremo = billete.stop_times[-1] if orden == 1 else billete.stop_times[0]
        if orden == 1:
            assert extremo.arrival_s == va.arrival_s
        else:
            assert extremo.departure_s == va.departure_s
        assert va.departure_s - va.arrival_s == 120
    assert comprobados == {(n, DIA + dt.timedelta(days=i)) for n in partes for i in range(37)}


def test_los_billetes_avant_de_galicia_terminan_donde_acaba_la_oferta() -> None:
    config = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    )
    feed = read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )
    frecuencias = {
        "34154": 28,
        "34295": 28,
        "34314": 28,
        "34334": 20,
        "34345": 76,
        "34364": 22,
        "34375": 28,
        "34395": 28,
        "34404": 17,
        "34405": 28,
        "34475": 28,
    }
    contados: Counter[str] = Counter()
    fechas: set[tuple[str, dt.date]] = set()
    for billete in feed.trips.values():
        n = billete.train_number
        if n not in frecuencias:
            continue
        assert billete.product == "Avant" and billete.shared_ticket
        paradas = ["22100", "31400", "31412"]
        if n == "34475":
            paradas.pop()
        if int(n) % 2 == 0:
            paradas.reverse()
        assert [p.stop_id for p in billete.stop_times] == paradas
        for dia in feed.service_dates[billete.service_id]:
            assert (n, dia) not in fechas
            fechas.add((n, dia))
            tren = feed.trips[feed.shared_runs[billete.trip_id, dia]]
            assert dia in feed.service_dates[tren.service_id]
            assert tren.train_number == "0" + n[1:]
            assert tren.product == ("AVLO" if n in {"34154", "34295", "34334", "34405"} else "AVE")
            estaciones = [p.stop_id for p in tren.stop_times]
            i = estaciones.index(paradas[0])
            assert estaciones[i : i + len(paradas)] == paradas
            assert tren.stop_times[i].departure_s == billete.stop_times[0].departure_s
            assert (
                tren.stop_times[i + len(paradas) - 1].arrival_s == billete.stop_times[-1].arrival_s
            )
            if n == "34475":
                assert estaciones[-2:] == ["23004", "08223"]
            if dia > dt.date(2027, 1, 24):
                assert n == "34345"
            contados[n] += 1
    assert contados == frecuencias
    assert sum(d > dt.date(2027, 1, 24) for _, d in fechas) == 56
    assert ("34345", dt.date(2027, 4, 29)) in fechas
    assert ("34404", dt.date(2026, 12, 24)) not in fechas
