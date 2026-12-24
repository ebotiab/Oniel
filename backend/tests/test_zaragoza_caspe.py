"""Los trenes del túnel de Zaragoza y el cambio de ancho a la salida de Delicias."""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.changes import _confirm_departure
from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import resolve_passes
from oniel.validate import loaded_line, validate_turns

TUNEL = "zaragoza-delicias-miraflores"
CASPE = "miraflores-caspe-reus"
MONZON = "miraflores-tardienta-lleida"
HUESCA = "lav-zaragoza-huesca"
R15 = {
    "15009",
    "15030",
    "15031",
    "15032",
    "15035",
    "15036",
    "15038",
    "15039",
    "15308",
    "15309",
    "15311",
    "17050",
    "17056",
    "17501",
    "17505",
}


def test_en_delicias_la_200_continua_en_el_mismo_anden_convencional() -> None:
    ebro, portillo = (
        build_network(load_network_spec(DATA_DIR / "curated" / f"{key}.json"), DATA_DIR).segments[0]
        for key in ("zaragoza-castejon-logrono", TUNEL)
    )
    # La ficha de estación se comparte con la LAV. La vía de ibérico no
    # puede saltar al eje de alta velocidad para alcanzar ese marcador.
    lon, lat = ebro.coords[0]
    x, y = portillo.coords[0]
    assert abs(x - lon) < 0.000005 and abs(y - lat) < 0.000005
    assert 1.515 < portillo.length_km < 1.517
    assert portillo.source_id == "adif-tramos-v68"


def test_caspe_y_el_tunel_de_zaragoza_en_las_siete_ediciones() -> None:
    lines = [
        load_network_spec(DATA_DIR / f"curated/{key}.json")
        for key in (TUNEL, CASPE, MONZON, HUESCA)
    ]
    teruel = load_network_spec(DATA_DIR / "curated/zaragoza-teruel-sagunt.json")
    # Trenes-día por Miraflores hacia Tardienta, desde allí a Huesca en ancho
    # ibérico o en ambos anchos, por Monzón y a la salida de Binéfar hacia Lleida.
    viajeros = {
        (11, 8): (606, 408, 634, 198, 142),
        (11, 12): (542, 365, 575, 177, 126),
        (11, 17): (460, 309, 499, 151, 108),
        (12, 16): (652, 461, 617, 191, 129),
        (12, 17): (610, 434, 582, 176, 117),
        (12, 18): (592, 422, 566, 170, 113),
        (12, 19): (574, 410, 550, 164, 109),
    }
    # Trenes-día antes del recorte de cada edición por la siguiente y paradas
    # comerciales en Fuentes de Ebro y Val de Pilas (solo los regionales de Móra).
    totals = {
        (11, 8): (1377, 504, 72),
        (11, 12): (1231, 449, 65),
        (11, 17): (1044, 379, 55),
        (12, 16): (1443, 499, 43),
        (12, 17): (1351, 470, 38),
        (12, 18): (1311, 456, 36),
        (12, 19): (1269, 442, 34),
    }
    files = RegionalFiles()
    seen = set()
    for spec in load_feeds(SOURCES):
        day = spec.retrieved_on
        if spec.operator_id != "renfe" or day > dt.date(2026, 12, 19):
            continue
        feed = read_feed(
            DATA_DIR / spec.file,
            trip_changes=spec.trip_changes,
            active_from=spec.active_from,
            regional_files=files,
        )
        key = day.month, day.day
        seen.add(key)
        _comprobar_cambiador(feed, key)
        _comprobar_canfranc(feed, key)
        # La sustitución de los regionales por carretera cubre todo su recorrido.
        # Los ocho números tampoco deben reaparecer en las vías compartidas.
        cambios = [c for c in spec.trip_changes if c.source_id == "renfe-pat-teruel-2025-02"]
        assert cambios and all(c.road == "todo" for c in cambios)
        buses = [trip for c in cambios for trip in c.trip_ids]
        assert len(set(buses)) == len(buses) == (27 if day.month == 11 else 67)
        assert not set(buses).intersection(feed.trips)
        numeros = {"18500", "18502", "18504", "18506", "18511", "18515", "18517", "18523"}
        assert {k[:5] for k in buses} == numeros
        assert not numeros.intersection(t.train_number for t in feed.trips.values())
        assert not list(select_trips_for_spec(feed, teruel))
        trains = [list(select_trips_for_spec(feed, line)) for line in lines]
        tunnel, caspe, monzon, huesca = ({t.train_number for t in ts} for ts in trains)
        assert len(monzon) == 24 and monzon < tunnel and not monzon & caspe
        assert len(huesca) == 19 and len(monzon & huesca) == 15
        assert monzon - huesca == {
            "15506",
            "15507",
            "15509",
            "15510",
            "15550",
            "15650",
            "15657",
            "17052",
            "17503",
        }
        by_day: Counter[str] = Counter()
        expres = {(11, 8): 14, (11, 12): 12}.get(key, 0)
        assert Counter(t.product for t in trains[2]) == Counter(
            {"Regional Exprés": expres, "Regional": len(trains[2]) - expres}
        )
        for train in trains[2]:
            ids = {stop.stop_id for stop in train.stop_times}
            assert {"04040", "70806", "70807", "71100", "78200"} <= ids
            assert ("78302" in ids) != ("74200" in ids)
            days = feed.service_dates[train.service_id]
            for code in ids:
                by_day[code] += len(days)
            if day.month == 12:
                if train.train_number in {"17052", "17503"}:
                    assert max(days) <= dt.date(2027, 1, 6)
                if train.train_number == "15650":
                    assert train.stop_times[-1].stop_id == "78302"
                if train.train_number == "17052":
                    assert all(("78400" not in ids) == (d.weekday() == 5) for d in days)
        assert by_day["78201"] == by_day["78203"] == by_day["78301"] == by_day["78302"]
        assert by_day["71100"] == by_day["74200"] + by_day["78302"]
        assert (
            by_day["71100"],
            by_day["74200"],
            sum(len(feed.service_dates[t.service_id]) for t in trains[3]),
            by_day["78302"],
            by_day["78400"],
        ) == viajeros[key]
        assert {t.trip_id for t in trains[3] if t.product == "Regional"} == {
            t.trip_id for t in trains[2] if "74200" in {s.stop_id for s in t.stop_times}
        }
        assert len(tunnel) == 52
        assert caspe == R15
        assert caspe & tunnel == {"15308", "15309", "15311", "17050", "17056", "17501", "17505"}
        assert (
            tuple(sum(len(feed.service_dates[t.service_id]) for t in ts) for ts in trains[:2])
            == totals[key][:2]
        )
        for station in ("71103", "71205"):
            stops: Counter[str] = Counter()
            for train in trains[1]:
                if station in {s.stop_id for s in train.stop_times}:
                    stops[train.train_number] += len(feed.service_dates[train.service_id])
            assert set(stops) == {"15308", "15309", "15311"}
            assert sum(stops.values()) == totals[key][2]
        if day.month != 12:
            continue
        dep = next(
            u.confirmed_departure
            for u in spec.trip_changes
            if u.confirmed_departure and u.confirmed_departure.stop_id == "71802"
        )
        checked = set()
        for train in trains[1]:
            if train.train_number != "17501":
                continue
            (stop,) = [s for s in train.stop_times if s.stop_id == "71802"]
            for date in feed.service_dates[train.service_id]:
                assert date not in checked
                checked.add(date)
                assert (stop.arrival_s, stop.departure_s) == (
                    (32040, 32100) if date < dt.date(2026, 12, 22) else (32100, 32160)
                )
            # No sobreescribir un cambio de hora de la fuente si se vuelve a leer.
            with pytest.raises(ValueError, match="Horario incompatible"):
                _confirm_departure(deepcopy(train), dep)
        start = dt.date(2026, 12, 15) if day.day == 16 else day
        assert checked == {
            start + dt.timedelta(days=i) for i in range((dt.date(2027, 1, 7) - start).days)
        }
    assert seen == totals.keys()


def _comprobar_cambiador(feed: GtfsFeed, key: tuple[int, int]) -> None:
    name = "enlace-cambiador-zaragoza"
    spec = load_network_spec(DATA_DIR / f"curated/{name}.json")
    own = loaded_line(build_network(spec, DATA_DIR))
    viajes = select_trips_for_spec(feed, spec)
    transbordo = key in {(11, 8), (11, 12), (11, 17)}
    plazas = {"37437", "37438"} if transbordo or key in {(12, 17), (12, 18), (12, 19)} else set()
    assert {t.train_number for t in viajes} == {
        *plazas,
        "00437",
        "00438",
        "00530",
        "00533",
        "00562",
        "00563",
        "00621",
        "00622",
    }
    sentidos: Counter[bool] = Counter()
    regionales: Counter[str] = Counter()
    for viaje in viajes:
        paradas = [p.stop_id for p in viaje.stop_times]
        z = paradas.index("04040")
        ruta = route_for_trip(spec, viaje)
        if viaje.train_number in plazas:
            # La oferta regional termina o empieza en Delicias. Ocupa plazas de
            # los trenes que siguen a Lleida o vienen de allí.
            regla = "regional-zaragoza-miranda"
            if transbordo:
                regla += "-transbordo-logrono"
                assert "81100" in paradas and "11200" not in paradas
            assert viaje.shared_ticket and ruta and ruta.override.id == regla
            sale = viaje.train_number == "37438"
            assert (paradas if sale else paradas[::-1])[:2] == ["04040", "81202"]
            regionales[viaje.train_number] += 1
        else:
            sale = paradas[z - 1 : z + 2] == ["78400", "04040", "81202"]
            if not sale:
                assert paradas[z - 1 : z + 2] == ["81202", "04040", "78400"]
            sentidos[sale] += 1
            assert ruta and ruta.override.id == "lleida-tudela-cambiador-zaragoza"
        pasos = calls_for_trip(viaje, feed, spec, route=ruta)
        tramos, estado = resolve_passes(calls_on_line(pasos, ruta), own.nodes, own.segments)
        assert estado == "completa"
        assert {t.segment_id for t in tramos} == {
            f"{name}:bif-cambiador-zaragoza:cambiador-zaragoza-delicias",
            f"{name}:cambiador-zaragoza-delicias:aguja-cim-zaragoza",
        }
        assert all(t.km_increasing is sale and not t.later_passes for t in tramos)
    assert regionales == ({"37437": 3, "37438": 2} if plazas else {})
    assert (sentidos[True], sentidos[False]) == {
        (11, 8): (15, 20),
        (11, 12): (13, 17),
        (11, 17): (13, 17),
        (12, 16): (10, 10),
        (12, 17): (10, 10),
        (12, 18): (10, 10),
        # La variante del 00562 del viernes 18 queda en el histórico.
        (12, 19): (9, 10),
    }[key]


def _comprobar_canfranc(feed: GtfsFeed, key: tuple[int, int]) -> None:
    canfranc = load_network_spec(DATA_DIR / "curated/canfranc-huesca.json")
    huesca = load_network_spec(DATA_DIR / f"curated/{HUESCA}.json")
    mixta = loaded_line(build_network(huesca, DATA_DIR))
    ramal = loaded_line(build_network(canfranc, DATA_DIR))
    viajes = select_trips_for_spec(feed, canfranc)
    seleccion = {t.trip_id for t in select_trips_for_spec(feed, huesca)}
    paradas = [
        "04040",
        "70806",
        "70807",
        "71100",
        "78005",
        "78200",
        "74200",
        "74204",
        "74206",
        "74207",
        "74208",
        "74209",
        "74211",
        "74213",
        "74214",
        "74216",
        "74217",
    ]
    assert {t.train_number for t in viajes} == {
        "15640",
        "15642",
        "15645",
        "15648",
        "15653",
        "15655",
    }
    dias: Counter[bool] = Counter()
    for tren in viajes:
        assert tren.trip_id in seleccion
        paradas_tren = [p.stop_id for p in tren.stop_times]
        sube = paradas_tren[0] == "04040"
        assert paradas_tren == (paradas if sube else paradas[::-1])
        dias[sube] += len(feed.service_dates[tren.service_id])
        ruta = route_for_trip(huesca, tren)
        assert ruta and ruta.override.id == "regional-huesca-villanueva"
        visitas = calls_for_trip(tren, feed, huesca, route=ruta, nodes=mixta.nodes, others=[ramal])
        pasos, estado = resolve_passes(calls_on_line(visitas, ruta), mixta.nodes, mixta.segments)
        assert estado == "completa"
        por_tramo = {p.segment_id: p for p in pasos}
        acceso = por_tramo.pop(f"{HUESCA}:tardienta:bif-hoya-de-huesca")
        assert acceso.km_increasing is sube and not acceso.later_passes
        comun = f"{HUESCA}:bif-hoya-de-huesca:huesca"
        llegada, salida = por_tramo.pop(comun).visits
        assert not por_tramo
        assert llegada.km_increasing and salida.km_increasing is False
        parada = next(p for p in tren.stop_times if p.stop_id == "74200")
        assert llegada.exit_s == parada.arrival_s and salida.enter_s == parada.departure_s
        llamadas = calls_for_trip(tren, feed, canfranc, nodes=ramal.nodes, others=[mixta])
        segunda, resolucion = resolve_passes(
            calls_on_line(llamadas, None), ramal.nodes, ramal.segments
        )
        assert resolucion == "completa" and len(segunda) == 17
        (compartido,) = (t for t in segunda if t.segment_id == comun)
        ida, vuelta = compartido.visits
        assert ida.km_increasing and vuelta.km_increasing is False
        assert ida.exit_s == llegada.exit_s and vuelta.enter_s == salida.enter_s
        assert all(
            t.km_increasing is (not sube) and not t.later_passes
            for t in segunda
            if t.segment_id != comun
        )
    esperado = {
        (11, 8): 72,
        (11, 12): 65,
        (11, 17): 55,
        (12, 16): 81,
        (12, 17): 76,
        (12, 18): 74,
        (12, 19): 72,
    }[key]
    assert dias == {True: esperado, False: esperado}


def test_inversiones_en_sagunt_exigen_dos_tramos_de_la_estacion_y_fuente(tmp_path: Path) -> None:
    path = DATA_DIR / "curated/valencia-castello-tarragona.json"
    lines = [DATA_DIR / "curated/zaragoza-teruel-sagunt.json", path]
    assert not validate_turns(lines, DATA_DIR)["problems"]
    data = json.loads(path.read_text())
    details = next(n for n in data["nodes"] if n["id"] == "sagunt")["details"]
    pair = details["reversal_pairs"][0]
    broken = tmp_path / "invalida.json"
    for extra in (
        {"reversal_pairs": [[pair[0], pair[0]]]},
        {"reversal_pairs": [pair, pair[::-1]]},
        {"reversal_pairs": [[pair[0], "ajeno"]]},
        {"reversal_pairs_source_id": "fuente-inexistente"},
        {"reversal_pairs_checked_on": "2026-02-31"},
    ):
        before = details.copy()
        details.update(extra)
        broken.write_text(json.dumps(data))
        errors = validate_turns([lines[0], broken], DATA_DIR)["problems"]
        assert any(p.startswith("sagunt:") for p in errors)
        details.update(before)
