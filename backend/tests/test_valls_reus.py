"""Los dos brazos del plan de Les Borges y los regionales que siguen por Reus y por Valls."""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from pathlib import Path

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.domain.availability import availability
from oniel.domain.schemas import DatasetOut
from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.regional import RegionalFiles, supplement
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.spec import FeedSpec, load_feeds, load_network_spec
from oniel.validate import validate_turns

VALLS = "lleida-valls-sant-vicenc"
REUS = "la-plana-reus"
VILA = "reus-bif-vila-seca"
R13 = {str(i) for i in range(15040, 15048)}
R14 = {str(i) for i in range(15050, 15056)}
SHUTTLE = {str(i) for i in range(33500, 33510)}
INACTIVE = {"73004", "73005", "73006", "73007", "73008", "73009", "73010"}


@pytest.fixture(scope="module")
def services() -> dict[dt.date, tuple[FeedSpec, GtfsFeed]]:
    files = RegionalFiles()
    return {
        s.retrieved_on: (
            s,
            read_feed(
                DATA_DIR / s.file,
                trip_changes=s.trip_changes,
                active_from=s.active_from,
                regional_files=files,
            ),
        )
        for s in load_feeds(SOURCES)
        if s.operator_id == "renfe" and s.retrieved_on <= dt.date(2026, 12, 23)
    }


def test_las_lanzaderas_estan_en_el_cuadro_regional_con_sus_dias_y_sus_horas(
    services: dict[dt.date, tuple[FeedSpec, GtfsFeed]],
) -> None:
    for first in (16, 17, 18, 19, 22, 23):
        spec, feed = services[dt.date(2026, 12, first)]
        shuttles = [t for t in feed.trips.values() if t.train_number in SHUTTLE]
        assert len(shuttles) == 10
        assert {t.train_number for t in shuttles} == SHUTTLE
        days = {dt.date(2026, 12, n) for n in range(first, 32) if n != 24}
        if first >= 17:
            days.add(dt.date(2027, 1, 15))
        if first >= 18:
            days.add(dt.date(2027, 1, 16))
        if first == 23:
            days.add(dt.date(2026, 12, 24))
            days.update(dt.date(2027, 1, i) for i in [1, 2, 3, 4, 5, 6, 17, 21])
        assert all(feed.service_dates[t.service_id] == days for t in shuttles)
        dataset = DatasetOut(
            id=f"renfe-gtfs-av-ld-md-{spec.retrieved_on}",
            source_id=spec.source_id,
            operator_id=spec.operator_id,
            file=spec.file,
            sha256="prueba",
            retrieved_on=spec.retrieved_on,
            valid_from=feed.feed_start,
            valid_to=feed.feed_end,
        )
        # La oferta de cada ZIP determina la disponibilidad de las lanzaderas.
        # Desde el 7 de enero faltan además los enlaces de Lleida por Monzón.
        for offset in range((dt.date(2027, 1, 24) - spec.retrieved_on).days + 1):
            day = spec.retrieved_on + dt.timedelta(days=offset)
            borges = availability([dataset], day, location="les-borges-blanques")
            lleida = availability([dataset], day, location="lleida-pirineus")
            fuentes = availability([dataset], day, location="fuentes-de-ebro")
            enero = day >= dt.date(2027, 1, 7)
            assert bool(borges.missing) == (day not in days), (first, day)
            assert not borges.partial and not lleida.missing
            assert bool(lleida.partial) == (enero or day not in days), (first, day)
            assert bool(fuentes.missing) == enero, (first, day)
        assert all(t.product == "Regional" for t in shuttles)
        assert Counter(tuple(s.stop_id for s in t.stop_times) for t in shuttles) == {
            ("78400", "73001", "73002", "73003"): 3,
            ("78400", "73002", "73003"): 2,
            ("73003", "73002", "73001", "78400"): 2,
            ("73003", "73002", "78400"): 3,
        }
        assert {
            (t.train_number, t.stop_times[0].departure_s, t.stop_times[-1].arrival_s)
            for t in shuttles
            if t.train_number in {"33500", "33509"}
        } == {("33500", 488 * 60, 508 * 60), ("33509", 1302 * 60, 1320 * 60)}
        offer = next(
            c.regional_offer
            for c in spec.trip_changes
            if c.regional_offer and c.regional_offer.route == "R13"
        )
        # Las ediciones del 19 y 22 usan el cuadro regional del 18.
        fuente = first if first == 23 else min(first, 18)
        assert offer.file == f"rodalies_2026-12-{fuente}.zip"
        assert len(offer.trips) == {22: 110, 23: 190}.get(first, 150)
        assert sum(len(feed.service_dates[t.service_id]) for t in shuttles) == (
            {19: 140, 22: 110, 23: 190}.get(first, 150)
        )
        files = RegionalFiles()
        for update, msg in (
            ({}, "repetido"),
            ({"trips": offer.trips + offer.trips[:1]}, "repetido"),
            ({"trips": [*offer.trips[:-1], "ausente"]}, "Falta un viaje"),
            ({"route": "RT1"}, "Revisar"),
        ):
            with pytest.raises(ValueError, match=msg):
                supplement(feed, DATA_DIR / spec.file, None, offer.model_copy(update=update), files)


def test_valls_y_reus_desde_el_inicio_del_historico(
    services: dict[dt.date, tuple[FeedSpec, GtfsFeed]],
) -> None:
    lines = {
        key: load_network_spec(DATA_DIR / f"curated/{key}.json") for key in (VALLS, REUS, VILA)
    }
    # Viajes por tramo de red en cada edición, antes de elegir el fichero que rige una fecha.
    totals = {
        (11, 8): (288, 194, 1424),
        (11, 12): (256, 172, 1264),
        (11, 17): (216, 146, 1070),
        (12, 16): (478, 218, 1675),
        (12, 17): (462, 206, 1573),
        (12, 18): (454, 200, 1522),  # diez lanzaderas más el sábado 16 de enero
        (12, 19): (436, 194, 1471),
        (12, 22): (382, 178, 1322),
        (12, 23): (454, 172, 1279),
    }
    assert {(d.month, d.day) for d in services} == totals.keys()
    for day, (_, feed) in services.items():
        trips = {key: list(select_trips_for_spec(feed, spec)) for key, spec in lines.items()}
        assert (
            tuple(sum(len(feed.service_dates[t.service_id]) for t in ts) for ts in trips.values())
            == totals[day.month, day.day]
        )
        numbers = {key: {t.train_number for t in ts} for key, ts in trips.items()}
        assert numbers[VALLS] == R13 | (SHUTTLE if day.month == 12 else set())
        assert numbers[REUS] == R14
        assert numbers[VILA] & numbers[VALLS] == set()
        assert numbers[REUS] <= numbers[VILA]
        assert numbers[VILA].isdisjoint({"15201", "15203", "15205", "15207", "15209"})
        assert {"15021", "15022", "15023", "15024"} <= numbers[VILA]
        for train in [*trips[VALLS], *trips[REUS]]:
            calls = [s.stop_id for s in train.stop_times]
            assert INACTIVE.isdisjoint(calls)
            if train.train_number in SHUTTLE:
                assert "73100" not in calls
            else:
                assert "73100" in (calls[0], calls[-1])
                assert "78400" not in calls
                assert ("71400" in calls) == (train.train_number in R14)
                assert ("76004" in calls) == (train.train_number in R13)


def test_en_los_dos_transbordos_solo_se_da_la_hora_y_el_permiso_del_tren(
    services: dict[dt.date, tuple[FeedSpec, GtfsFeed]],
) -> None:
    for day, (spec, feed) in services.items():
        checked = set()
        departures = set()
        for t in feed.trips.values():
            n = t.train_number
            first, last = t.stop_times[0], t.stop_times[-1]
            for boarding, stop in ((True, first), (False, last)):
                if stop.stop_id == "73100" and n in (R13 | R14) - {"15050", "15055"}:
                    checked.add(n)
                elif stop.stop_id == "71600" and n in {"15001", "15041", "15043", "15055"}:
                    departures.add((n, stop.departure_s // 60))
                else:
                    continue
                assert (stop.pickup_type != 1, stop.drop_off_type != 1) == (boarding, not boarding)
                assert stop.arrival_s == stop.departure_s
        assert checked == (R13 | R14) - {"15050", "15055"}
        if day >= dt.date(2026, 12, 22):
            # El plan de Castelldefels acabó el 21. El transbordo de La Plana continúa.
            assert not departures
            assert not any(t.train_number == "35569" for t in feed.trips.values())
            assert {
                (t.train_number, t.stop_times[0].stop_id, t.stop_times[-1].stop_id)
                for t in feed.trips.values()
                if t.train_number in {"15001", "15041", "15043", "15055"}
            } == {
                ("15001", "79400", "71400"),
                ("15041", "79400", "73100"),
                ("15043", "79400", "73100"),
                ("15055", "79400", "73100"),
            }
        elif day.month == 12:
            assert departures == {("15001", 469), ("15041", 496), ("15043", 946), ("15055", 1279)}
            terminals = [
                c.terminal for c in spec.trip_changes if c.terminal and "15041" in c.terminal.times
            ]
            (terminal,) = terminals
            (ultimo,) = [t for t in feed.trips.values() if t.train_number == "35569"]
            torredembarra, altafulla = ultimo.stop_times[1:3]
            assert feed.stops[torredembarra.stop_id].name == "Torredembarra"
            assert feed.stops[altafulla.stop_id].name == "Altafulla-Tamarit"
            assert (altafulla.stop_id, altafulla.arrival_s, altafulla.departure_s) == (
                "71502",
                84720,
                84720,
            )
            assert (torredembarra.stop_id, torredembarra.arrival_s, torredembarra.departure_s) == (
                "71503",
                84480,
                84540,
            )
            assert [s.stop_id for s in ultimo.stop_times] == [
                "71600",
                "71503",
                "71502",
                "71500",
                "71401",
                "71400",
            ]
            assert len(terminal.times) == 43
            assert sum(a != b for a, b in terminal.times.values()) == 18


def test_estacion_y_paet_de_l_espluga_no_forman_un_empalme(tmp_path: Path) -> None:
    path = DATA_DIR / f"curated/{VALLS}.json"
    other = DATA_DIR / "curated/lav-madrid-barcelona.json"
    assert load_network_spec(path).stop_mappings["73007"].node == "l-espluga-de-francoli-estacion"
    station = next(n for n in load_network_spec(other).nodes if n.id == "lleida-pirineus")
    assert station.details["track_groups"] == {
        "lav-madrid-barcelona": "estandar",
        "lleida-la-pobla": "iberico",
        VALLS: "iberico",
        "miraflores-tardienta-lleida": "iberico",
    }
    # La ficha de la LAV incluye también los grupos de vías de Delicias y Calatayud.
    lines = [
        other,
        DATA_DIR / "curated/lleida-la-pobla.json",
        DATA_DIR / "curated/zaragoza-delicias-miraflores.json",
        DATA_DIR / "curated/zaragoza-castejon-logrono.json",
        DATA_DIR / "curated/guadalajara-casetas.json",
        DATA_DIR / "curated/miraflores-tardienta-lleida.json",
        DATA_DIR / "curated/zaragoza-teruel-sagunt.json",
        DATA_DIR / "curated/valencia-castello-tarragona.json",
        DATA_DIR / "curated/lav-zaragoza-huesca.json",
    ]
    assert not validate_turns([*lines, path], DATA_DIR)["problems"]
    same = tmp_path / "colision.json"
    same.write_text(
        path.read_text().replace("l-espluga-de-francoli-estacion", "l-espluga-de-francoli")
    )
    problems = validate_turns([*lines, same], DATA_DIR)["problems"]
    assert any("l-espluga-de-francoli: lo definen" in p for p in problems)
    broken = tmp_path / "grupos.json"
    spec = json.loads(other.read_text())
    data = next(n for n in spec["nodes"] if n["id"] == "lleida-pirineus")
    del data["details"]["track_groups"][VALLS]
    broken.write_text(json.dumps(spec))
    problems = validate_turns([broken, *lines[1:], path], DATA_DIR)["problems"]
    assert any("lleida-pirineus: los grupos de vías" in p for p in problems)

    # La excepción por tramo solo tiene sentido si la vía toca la estación.
    grupos_ajenos = tmp_path / "ajenos.json"
    huesca = json.loads(lines[-1].read_text())
    nodo = next(n for n in huesca["nodes"] if n["id"] == "tardienta")
    grupos = nodo["details"]["track_groups"]
    assert grupos.pop("lav-zaragoza-huesca:tardienta:bif-hoya-de-huesca") == "estandar iberico"
    grupos["zaragoza-delicias-miraflores:zaragoza-portillo:zaragoza-goya"] = "estandar iberico"
    grupos_ajenos.write_text(json.dumps(huesca))
    problems = validate_turns([*lines[:-1], grupos_ajenos, path], DATA_DIR)["problems"]
    assert any("tardienta: los grupos de vías" in p for p in problems)
