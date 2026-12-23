"""Solo la R11 y los TER que cruzan el túnel de los Belitres, cada uno en su ancho."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import zipfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.domain.availability import reference_day
from oniel.gtfs.reader import GtfsFeed, GtfsStopTime, read_feed
from oniel.gtfs.regional import supplement
from oniel.gtfs.sncf_extract import CERBERE, CERBERE_COACH, PORTBOU, PORTBOU_COACH, extract, rows
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.spec import FeedSpec, load_feeds, load_network_spec

DAYS = {dt.date(2026, 12, d) for d in (16, 17, 18, 21, 22, 23, 24, 28, 29, 30, 31)}


def _definition(operator: str) -> FeedSpec:
    return next(
        f
        for f in load_feeds(SOURCES)
        if f.operator_id == operator and f.retrieved_on == dt.date(2026, 12, 16)
    )


def _read(source: FeedSpec) -> GtfsFeed:
    return read_feed(
        DATA_DIR / source.file,
        stop_id_prefix=source.stop_id_prefix,
        stop_id_aliases=source.stop_id_aliases,
        train_number_field=source.train_number_field,
        trip_changes=source.trip_changes,
    )


@pytest.fixture(scope="module")
def renfe() -> GtfsFeed:
    return _read(_definition("renfe"))


def test_once_dias_solo_en_el_regional_y_sin_duplicar_el_regreso(renfe: GtfsFeed) -> None:
    trip = renfe.trips["15900@R11-2026-12-16"]
    assert renfe.service_dates[trip.service_id] == DAYS
    calls = trip.stop_times
    assert len(calls) == 28
    assert (calls[0].stop_id, calls[0].departure_s) == ("71801", 6 * 3600 + 16 * 60)
    assert [s.stop_id for s in calls[-2:]] == ["79315", "79316"]
    assert calls[-1].arrival_s == 8 * 3600 + 56 * 60
    assert calls == renfe.trips["1590012027-01-04"].stop_times
    for day in DAYS:
        linked = [
            t
            for t in renfe.trips.values()
            if t.train_number in {"15900", "30900"} and day in renfe.service_dates[t.service_id]
        ]
        assert sorted(t.train_number for t in linked) == ["15900", "30900"]
        back = next(t for t in linked if t.train_number == "30900")
        assert [s.stop_id for s in back.stop_times] == ["79316", "79315"]
        assert back.stop_times[0].departure_s == 9 * 3600 + 4 * 60
        assert back.stop_times[1].arrival_s == 9 * 3600 + 8 * 60


def test_rechaza_solapamiento_y_servicio_de_cercanias(renfe: GtfsFeed) -> None:
    source = _definition("renfe")
    change = next(c for c in source.trip_changes if c.regional_offer)
    offer = change.regional_offer
    assert offer is not None
    path = DATA_DIR / source.file
    with pytest.raises(ValueError, match="repetido"):
        supplement(renfe, path, change.trip_ids[0], offer)
    with pytest.raises(ValueError, match="R11"):
        supplement(renfe, path, change.trip_ids[0], offer.model_copy(update={"route": "R1"}))


def test_dos_anchos_dos_sentidos_sin_confundir_los_tgv(renfe: GtfsFeed) -> None:
    sncf = _read(_definition("sncf"))
    for name, feed, terminal, variants, inbound, outbound, days in [
        ("iberico", renfe, "79316", 80, 235, 223, 41),
        ("estandar", sncf, "87785006", 33, 1252, 1046, 168),
    ]:
        section = load_network_spec(DATA_DIR / f"curated/portbou-{name}.json")
        trips = select_trips_for_spec(feed, section)
        assert len(trips) == variants
        assert not select_trips_for_spec(sncf if feed is renfe else renfe, section)
        pairs: Counter[tuple[str, str]] = Counter()
        dates: set[dt.date] = set()
        for train in trips:
            stops = [s.stop_id for s in train.stop_times]
            assert stops.count(terminal) == stops.count("79315") == 1
            index = min(stops.index(terminal), stops.index("79315"))
            active = feed.service_dates[train.service_id]
            pairs[(stops[index], stops[index + 1])] += len(active)
            dates.update(active)
        assert len(dates) == days
        assert pairs == {(terminal, "79315"): inbound, ("79315", terminal): outbound}


def test_la_referencia_no_pierde_regionales_por_un_tren_mas() -> None:
    # Tras el cambio de la K8, 1.259 el 15 de enero frente a 1.258 el 18 de diciembre.
    first = dt.date(2027, 1, 15)
    second = dt.date(2026, 12, 18)
    third = dt.date(2026, 12, 17)
    editions = [("renfe-gtfs-av-ld-md-2026-12-17", third)]
    assert reference_day([first, second, third], editions) == second
    assert reference_day([dt.date(2026, 12, 24), second], editions) == second
    assert reference_day([first, dt.date(2027, 1, 8)], editions) == first
    assert reference_day([first, second], []) == first
    assert reference_day([first, second], [("sncf-horarios-abiertos-2026-12-17", third)]) == first


def _services(
    feed: GtfsFeed, start: dt.date
) -> dict[tuple[dt.date, str], tuple[GtfsStopTime, ...]]:
    result = {}
    for t in feed.trips.values():
        for day in feed.service_dates[t.service_id]:
            if day < start:
                continue
            key = day, t.train_number
            assert key not in result
            result[key] = tuple(t.stop_times)
    return result


def test_cambian_solo_dos_ter_el_18_de_diciembre() -> None:
    earlier = _read(_definition("sncf"))
    definition = next(
        f
        for f in load_feeds(SOURCES)
        if f.operator_id == "sncf" and f.retrieved_on == dt.date(2026, 12, 17)
    )
    path = DATA_DIR / definition.file
    current = _read(definition)
    manifest = json.loads(path.with_suffix(".json").read_text())
    assert manifest["extract"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest["criterion"]["trips_at_terminal"] == 33
    assert len(manifest["criterion"]["excluded_coaches"]) == 2
    assert (current.feed_start, current.feed_end) == (dt.date(2026, 12, 17), dt.date(2027, 5, 31))
    assert len(current.trips) == 107

    expected = _services(earlier, current.feed_start)
    for number in ("86960", "86989"):
        expected.pop((dt.date(2026, 12, 18), number))
    actual = _services(current, current.feed_start)
    assert len(actual) == 2932
    assert expected == actual
    assert not {n for _, n in actual} & {"459960", "459989"}
    tgv = Counter(day for day, n in actual if n in {"9704", "9708", "9711", "9715"})
    assert len(tgv) == 166 and set(tgv.values()) == {4}
    assert Counter(
        stops[0].stop_id == "79315" for (_, n), stops in actual.items() if n.startswith("86")
    ) == {True: 1033, False: 1235}


def test_la_edicion_del_18_restituye_un_ter_y_retira_cinco_del_domingo() -> None:
    day = dt.date(2026, 12, 18)
    sunday = dt.date(2026, 12, 20)
    definitions = {f.retrieved_on: f for f in load_feeds(SOURCES) if f.operator_id == "sncf"}
    earlier = _read(definitions[dt.date(2026, 12, 17)])
    current = _read(definitions[day])
    path = DATA_DIR / definitions[day].file
    manifest = json.loads(path.with_suffix(".json").read_text())
    assert manifest["extract"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest["criterion"]["trips_at_terminal"] == 36
    assert len(manifest["criterion"]["excluded_coaches"]) == 3
    assert (current.feed_start, current.feed_end) == (day, dt.date(2027, 5, 31))
    assert len(current.trips) == 110
    old, new = _services(earlier, day), _services(current, day)
    assert len(new) == 2910
    assert new.keys() - old.keys() == {(day, "86960")}
    assert old.keys() - new.keys() == {
        (sunday, n) for n in ("86970", "86973", "86974", "86975", "86987")
    }
    assert not {n for _, n in new} & {"459960", "459973", "459989"}
    assert new[day, "86960"][0].departure_s == 20 * 3600 + 6 * 60
    changed = {k for k in new.keys() & old.keys() if new[k] != old[k]}
    assert changed == {(dt.date(2026, 12, 19), "86985"), (sunday, "86978")}
    for key in changed:
        # El 86985 se salta una parada francesa. Las dos últimas conservan horas y permisos.
        offset = 1 if key[1] == "86985" else 0
        border = [p for p in old[key] if p.stop_id in ("79315", "87785006")]
        assert len(border) == 2
        assert [p for p in new[key] if p.stop_id in ("79315", "87785006")] == [
            replace(p, seq=p.seq - offset) for p in border
        ]
    tgv = Counter(d for d, n in new if n in {"9704", "9708", "9711", "9715"})
    assert len(tgv) == 165 and set(tgv.values()) == {4}
    assert Counter(
        stops[0].stop_id == "79315" for (_, n), stops in new.items() if n.startswith("86")
    ) == {True: 1026, False: 1224}


def test_ter_suprimidos_en_portbou_el_22_y_el_23_de_diciembre() -> None:
    start = dt.date(2026, 12, 22)
    first, second = dt.date(2026, 12, 22), dt.date(2026, 12, 23)
    definitions = {f.retrieved_on: f for f in load_feeds(SOURCES) if f.operator_id == "sncf"}
    path = DATA_DIR / definitions[first].file
    manifest = json.loads(path.with_suffix(".json").read_text())
    assert manifest["extract"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest["criterion"]["trips_at_terminal"] == 34
    assert len(manifest["criterion"]["excluded_coaches"]) == 1
    # El extracto de las 22:31 se verifica por separado del aviso del día siguiente.
    current = _read(definitions[first].model_copy(update={"trip_changes": []}))
    assert (current.feed_start, current.feed_end) == (start, dt.date(2027, 5, 31))
    before = _services(_read(definitions[dt.date(2026, 12, 18)]), start)
    after = _services(current, start)
    assert len(after) == 2828
    assert after.keys() <= before.keys()
    assert manifest["original"]["sha256"] == (
        "19a0f258f723c003396c102a19f12d3fd414697904569df75a3b6a6edd63674e"
    )
    assert sum(n.startswith("97") for _, n in after) == 644
    assert sum(n.startswith("86") for _, n in after) == 2184
    assert before.keys() - after.keys() == {
        (first, "86985"),
        (first, "86994"),
        *(
            (second, n)
            for n in (
                "86960",
                "86964",
                "86967",
                "86969",
                "86979",
                "86981",
                "86985",
                "86987",
                "86989",
                "86990",
                "86992",
                "86994",
                "86996",
            )
        ),
    }
    assert not any(n == "459994" for _, n in after)
    # La revisión de la noche retira el 86979. El 23 solo queda una llegada.
    assert {
        n: (s[-2].stop_id, s[-1].stop_id)
        for (d, n), s in after.items()
        if d == second and n.startswith("86")
    } == {
        "86983": ("87785006", "79315"),
    }
    assert {k for k in after if before[k] != after[k]} == {
        *((dt.date(2027, 2, d), "86981") for d in range(22, 27)),
        (dt.date(2027, 5, 16), "9715"),
        (dt.date(2027, 5, 29), "9711"),
    }


def test_extracto_no_toma_toda_la_ruta_francesa(tmp_path: Path) -> None:
    original = tmp_path / "nacional.zip"
    out = tmp_path / "frontera.zip"

    def prepare(
        adjacent: str = CERBERE,
        kind: int = 2,
        connection: str = CERBERE_COACH,
        coach_kind: int = 2,
        tgv_origin: str = "Sants",
    ) -> dict[str, str]:
        with zipfile.ZipFile(original, "w") as archive:
            archive.writestr("agency.txt", "agency_id\n1187\n")
            archive.writestr(
                "routes.txt",
                "route_id,route_long_name,route_short_name,route_type,agency_id\n"
                "A,Paris - Espagne TGV,802A,2,1187\n"
                f"B,Occitanie,K3,{kind},1187\n"
                f"C,Occitanie,K8,{coach_kind},1187\n",
            )
            archive.writestr(
                "trips.txt",
                "trip_id,route_id,trip_headsign,service_id\n"
                "tgv,A,9706,x\nter,B,86960,x\ninterior,B,23456,y\n"
                "autocar,C,459960,y\n",
            )
            archive.writestr(
                "stops.txt",
                f"stop_id\n{PORTBOU}\n{CERBERE}\n{PORTBOU_COACH}\n{CERBERE_COACH}\nStopPoint:OCETrain TER-11111111\nSants\n",
            )
            archive.writestr(
                "stop_times.txt",
                "trip_id,stop_id,stop_sequence\n"
                f"tgv,{tgv_origin},1\ntgv,StopPoint:OCETrain TER-11111111,2\n"
                f"ter,StopPoint:OCETrain TER-11111111,1\nter,{adjacent},2\nter,{PORTBOU},3\n"
                f"interior,StopPoint:OCETrain TER-11111111,1\ninterior,{CERBERE},2\n"
                f"autocar,{PORTBOU_COACH},1\nautocar,{connection},2\n",
            )
            archive.writestr(
                "calendar_dates.txt",
                "service_id,date,exception_type\nx,20261217,1\ny,20261218,1\n",
            )
        return {"sha256": hashlib.sha256(original.read_bytes()).hexdigest()}

    provenance = prepare()
    first = extract(original, out, provenance, include_portbou=True)
    again = extract(original, out, provenance, include_portbou=True)
    assert first == again
    assert first["criterion"]["excluded_coaches"] == ["autocar"]
    with zipfile.ZipFile(out) as archive:
        assert {t["trip_id"] for t in rows(archive, "trips.txt")} == {"tgv", "ter"}
        assert {s["stop_id"] for s in rows(archive, "stops.txt")}.isdisjoint(
            {PORTBOU_COACH, CERBERE_COACH}
        )
        assert [d["service_id"] for d in rows(archive, "calendar_dates.txt")] == ["x"]
    with pytest.raises(ValueError, match="paso entre Portbou y Cerbère"):
        extract(original, out, prepare("StopPoint:OCETrain TER-11111111"), include_portbou=True)
    with pytest.raises(ValueError, match="autocares de la K8"):
        extract(original, out, prepare(coach_kind=3), include_portbou=True)
    with pytest.raises(ValueError, match="tipo de transporte"):
        extract(original, out, prepare(kind=3), include_portbou=True)
    with pytest.raises(ValueError, match="paradas de autocar"):
        extract(original, out, prepare(tgv_origin=CERBERE_COACH), include_portbou=True)
    with pytest.raises(ValueError, match="tipo de transporte"):
        extract(original, out, prepare(CERBERE_COACH), include_portbou=True)
    with pytest.raises(ValueError, match="recorrido en autocar"):
        extract(original, out, prepare(connection=CERBERE), include_portbou=True)
    with pytest.raises(ValueError, match="tipo de transporte"):
        extract(original, out, prepare("StopPoint:Otro-71793150"), include_portbou=True)


def test_los_dos_avisos_retiraron_solo_una_llegada_el_23_de_diciembre() -> None:
    dia = dt.date(2026, 12, 23)
    inicio = dt.date(2026, 12, 22)
    (fuente,) = [
        f for f in load_feeds(SOURCES) if f.operator_id == "sncf" and f.retrieved_on == inicio
    ]
    original = _services(_read(fuente.model_copy(update={"trip_changes": []})), inicio)
    efectivo = _services(_read(fuente), inicio)
    assert len(original) == 2828 and len(efectivo) == 2827
    assert original.keys() - efectivo.keys() == {(dia, "86983")}
    assert {k: original[k] for k in efectivo} == efectivo
    assert sum(n == "86983" for _, n in efectivo) == 109
    assert sum(n.startswith("97") for _, n in efectivo) == 644
    assert {n for d, n in efectivo if d == dia} == {"9704", "9708", "9711", "9715"}
    avisos = json.loads((DATA_DIR / "raw/sncf/ter_portbou_2026-12-23.json").read_bytes())
    siri, rt = avisos["SIRI"]["tren"], avisos["GTFS-RT"]["tren"]
    (cambio,) = fuente.trip_changes
    assert cambio.source_id == "sncf-ter-portbou-2026-12-23"
    assert list(cambio.trip_ids) == [rt["referencia"]]
    assert rt["fecha"] == "20261223" and rt["estado"] == "CANCELED" and siri["anulada"] == "true"
    assert len(rt["paradas"]) == len(siri["paradas"]) == 26
    for parada, aviso in zip(original[dia, "86983"], rt["paradas"], strict=True):
        assert aviso["estado"] == "SKIPPED"
        if parada.stop_id == "79315":
            assert aviso["punto"].endswith("71793150")
    assert all(p["anulada"] == "true" for p in siri["paradas"])
    assert (
        siri["paradas"][-1]["AimedArrivalTime"]
        == rt["paradas"][-1]["llegada"]
        == "2026-12-23T13:46:00+01:00"
    )
