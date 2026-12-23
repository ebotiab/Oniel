"""Los horarios navideños de la R11 se limitan a las fechas con respaldo."""

import datetime as dt
from dataclasses import replace

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.regional import RegionalFiles, revise_timetable
from oniel.network.spec import load_feeds


@pytest.mark.parametrize(
    ("edicion", "correcciones", "revisiones", "dias"),
    [(19, 46, 46, 34), (22, 31, 46, 34), (23, 31, 46, 33)],
)
def test_los_46_horarios_y_las_dos_supresiones_respetan_los_demas_dias(
    edicion: int, correcciones: int, revisiones: int, dias: int
) -> None:
    (spec,) = (
        s
        for s in load_feeds(SOURCES)
        if s.source_id == "renfe-gtfs-av-ld-md"
        and s.file.endswith(f"google_transit_av_ld_md_2026-12-{edicion}.zip")
    )
    path = DATA_DIR / spec.file
    before = read_feed(path)
    after = read_feed(path, trip_changes=spec.trip_changes, active_from=spec.active_from)
    numbers = {"15738", "15850", "15770", "15862", "15866", "15868"}
    assert spec.active_from is not None
    original = {
        (t.train_number, d): t.stop_times
        for t in before.trips.values()
        if t.train_number in numbers
        for d in before.service_dates[t.service_id]
        if d >= spec.active_from
    }
    christmas = dt.date(2026, 12, 25)
    eve = dt.date(2026, 12, 24)
    seen: set[tuple[str, dt.date]] = set()
    revisados = 0
    modificados = 0
    dias_15862 = 0
    for t in after.trips.values():
        n = t.train_number
        if n not in numbers:
            continue
        for day in after.service_dates[t.service_id]:
            key = n, day
            assert key not in seen
            seen.add(key)
            old = original[key]
            if n == "15862" and day >= dt.date(2026, 12, 22):
                dias_15862 += 1
                salida = 45300 if edicion >= 22 else 43500
                assert (old[0].departure_s, old[-1].arrival_s) == (salida, salida + 9300)
            modificados += t.stop_times != old
            if (
                day < dt.date(2026, 12, 22)
                or day > dt.date(2027, 1, 6)
                or (day == eve and edicion < 23)
                or n in {"15738", "15850"}
                or (n == "15868" and old[0].stop_id == "79315")
            ):
                assert t.stop_times == old
                continue
            revisados += 1
            origin, departure, arrival, stops = {
                "15770": ("79300", 22440, 27600, 8),
                "15862": ("79315", 45300, 54600, 27),
                "15866": ("79315", 52500, 61800, 27),
                "15868": ("79309", 56760, 63600, 10),
            }[n]
            calls = t.stop_times
            assert len(calls) == stops
            assert calls[0].stop_id == origin
            assert calls[0].drop_off_type == 1
            assert calls[0].departure_s == departure and calls[-1].arrival_s == arrival
            for i, (current, previous) in enumerate(zip(calls, old[-stops:], strict=True)):
                assert current.stop_id == previous.stop_id
                assert current.pickup_type == previous.pickup_type
                assert current.drop_off_type == (previous.drop_off_type if i else 1)
    assert revisados == revisiones
    assert modificados == correcciones
    assert dias_15862 == dias
    assert set(original) - seen == {("15738", christmas), ("15850", christmas)}
    assert ("15738", eve) in seen and ("15850", eve) in seen


def test_se_rechaza_el_cambio_si_los_ficheros_dejan_de_coincidir() -> None:
    spec = [s for s in load_feeds(SOURCES) if s.source_id == "renfe-gtfs-av-ld-md"][-1]
    path = DATA_DIR / spec.file
    change = next(s for s in spec.trip_changes if s.regional_revision is not None)
    offer = change.regional_revision
    assert offer is not None
    feed = read_feed(path)
    files = RegionalFiles()
    trip = feed.trips[change.trip_ids[0]]
    first = trip.stop_times[0]
    trip.stop_times[0] = replace(first, departure_s=first.departure_s + 60)
    with pytest.raises(ValueError, match="recorrido nacional"):
        revise_timetable(feed, path, change, files)
    trip.stop_times[0] = first
    with pytest.raises(ValueError, match="fechas"):
        revise_timetable(
            feed,
            path,
            change.model_copy(
                update={
                    "regional_revision": offer.model_copy(
                        update={"except_dates": [dt.date(2026, 12, 24)]}
                    )
                }
            ),
            files,
        )
    with pytest.raises(ValueError, match="horas"):
        revise_timetable(
            feed,
            path,
            change.model_copy(
                update={"regional_revision": offer.model_copy(update={"arrival_s": 1})}
            ),
            files,
        )
    with pytest.raises(ValueError, match="referencias"):
        revise_timetable(
            feed,
            path,
            change.model_copy(
                update={
                    "regional_revision": offer.model_copy(
                        update={"trips": [*offer.trips, offer.trips[0]]}
                    )
                }
            ),
            files,
        )


def test_se_rechazan_los_permisos_desconocidos_y_las_filas_ambiguas() -> None:
    spec = [s for s in load_feeds(SOURCES) if s.source_id == "renfe-gtfs-av-ld-md"][-1]
    path = DATA_DIR / spec.file
    change = next(s for s in spec.trip_changes if s.regional_revision is not None)
    offer = change.regional_revision
    assert offer is not None
    feed = read_feed(path)
    files = RegionalFiles()
    stops = files.load(path.with_name(offer.file)).stops[offer.trips[0]]
    saved = stops[0]
    for key in ("pickup_type", "drop_off_type", "stop_sequence"):
        value = stops[1]["stop_sequence"] if key == "stop_sequence" else "1"
        stops[0] = {**saved, key: value}
        with pytest.raises(ValueError, match="horas del horario regional"):
            revise_timetable(feed, path, change, files)
    stops[0] = saved
    with pytest.raises(ValueError, match="recorrido nacional"):
        revise_timetable(feed, path, change.model_copy(update={"trip_ids": ["sin viaje"]}), files)
