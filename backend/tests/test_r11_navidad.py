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
            if not dt.date(2026, 12, 22) <= day <= dt.date(2027, 1, 6):
                # Lo comprueba la prueba del cuadro ordinario.
                seen.add((n, day))
                dias_15862 += n == "15862" and day > dt.date(2027, 1, 6)
                continue
            key = n, day
            assert key not in seen
            seen.add(key)
            old = original[key]
            if n == "15862":
                dias_15862 += 1
                salida = 45300 if edicion >= 22 else 43500
                assert (old[0].departure_s, old[-1].arrival_s) == (salida, salida + 9300)
            modificados += t.stop_times != old
            if (
                (day == eve and edicion < 23)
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


ORDINARIO = {
    "15770": ("79300", 22440, 27600, 8),
    "15862": ("79315", 45300, 54600, 27),
    "15866": ("79315", 52500, 61800, 27),
    "15868": ("79309", 56760, 63600, 10),
}


@pytest.mark.parametrize(
    ("edicion", "desde", "hasta"),
    [
        (16, dt.date(2026, 12, 15), dt.date(2026, 12, 16)),
        (17, dt.date(2026, 12, 17), dt.date(2026, 12, 17)),
        (18, dt.date(2026, 12, 18), dt.date(2026, 12, 18)),
        (19, dt.date(2026, 12, 19), dt.date(2026, 12, 21)),
        (23, dt.date(2026, 12, 23), dt.date(2027, 1, 24)),
    ],
)
def test_fuera_de_navidad_rige_el_cuadro_ordinario_de_la_r11(
    edicion: int, desde: dt.date, hasta: dt.date
) -> None:
    """El cuadro de 2026 y el fichero regional dan las mismas cuatro salidas todo el periodo."""
    (spec,) = (
        s
        for s in load_feeds(SOURCES)
        if s.source_id == "renfe-gtfs-av-ld-md"
        and s.file.endswith(f"google_transit_av_ld_md_2026-12-{edicion}.zip")
    )
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    festivos = {dt.date(2026, 12, 25), dt.date(2027, 1, 1), dt.date(2027, 1, 6)}
    vistos: set[tuple[str, dt.date]] = set()
    for t in feed.trips.values():
        if t.train_number not in ORDINARIO:
            continue
        for day in feed.service_dates[t.service_id]:
            if not desde <= day <= hasta:
                continue
            laborable = day.weekday() < 5 and day not in festivos
            if t.train_number == "15868" and not laborable:
                assert (t.stop_times[0].stop_id, t.stop_times[0].departure_s) == ("79315", 55440)
                continue
            if t.train_number == "15868" and day == dt.date(2026, 12, 15):
                continue  # El fichero nacional une ese día las dos variantes del tren.
            origen, salida, llegada, paradas = ORDINARIO[t.train_number]
            assert len(t.stop_times) == paradas
            assert (t.stop_times[0].stop_id, t.stop_times[0].departure_s) == (origen, salida)
            assert t.stop_times[-1].arrival_s == llegada
            vistos.add((t.train_number, day))
    dias = [desde + dt.timedelta(days=i) for i in range((hasta - desde).days + 1)]
    laborables = {d for d in dias if d.weekday() < 5 and d not in festivos}
    assert vistos == (
        {(n, d) for n in ("15862", "15866") for d in dias}
        | {("15770", d) for d in laborables}
        | {("15868", d) for d in laborables - {dt.date(2026, 12, 15)}}
    )


def test_los_festivos_y_las_visperas_siguen_el_calendario_regional() -> None:
    spec = [s for s in load_feeds(SOURCES) if s.source_id == "renfe-gtfs-av-ld-md"][-1]
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    salidas = {
        (t.train_number, d): (t.stop_times[0].stop_id, t.stop_times[0].departure_s)
        for t in feed.trips.values()
        if t.train_number in {"15710", "15784"}
        for d in feed.service_dates[t.service_id]
    }
    # En festivo el 15784 sale de Girona a las 17:49. Los laborables viene de Figueres.
    for d in (dt.date(2026, 12, 25), dt.date(2027, 1, 1), dt.date(2027, 1, 6)):
        assert salidas["15784", d] == ("79300", 64140)
    for d in (dt.date(2026, 12, 24), dt.date(2027, 1, 4), dt.date(2027, 1, 5)):
        assert salidas["15784", d] == ("79309", 62160)
    # El 15710 es de viernes laborables y vísperas de festivo.
    assert {d for n, d in salidas if n == "15710"} == {
        dt.date(2026, 12, 24),
        dt.date(2026, 12, 31),
        dt.date(2027, 1, 5),
        dt.date(2027, 1, 8),
        dt.date(2027, 1, 15),
        dt.date(2027, 1, 22),
    }


def test_un_dia_del_aviso_no_puede_repetir_el_del_fichero_regional() -> None:
    spec = [s for s in load_feeds(SOURCES) if s.source_id == "renfe-gtfs-av-ld-md"][-1]
    path = DATA_DIR / spec.file
    change = next(
        s for s in spec.trip_changes if s.regional_revision and s.regional_revision.notice_dates
    )
    offer = change.regional_revision
    assert offer is not None
    for dias in ([], [*offer.notice_dates, dt.date(2027, 1, 21)], [*offer.notice_dates] * 2):
        with pytest.raises(ValueError, match="fechas"):
            revise_timetable(
                read_feed(path),
                path,
                change.model_copy(
                    update={"regional_revision": offer.model_copy(update={"notice_dates": dias})}
                ),
                RegionalFiles(),
            )


def test_los_trenes_a_cerbere_toman_las_horas_regionales_sin_la_vuelta() -> None:
    spec = [s for s in load_feeds(SOURCES) if s.source_id == "renfe-gtfs-av-ld-md"][-1]
    feed = read_feed(
        DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
    )
    cerbere = {
        (t.train_number, d): (t.stop_times[-2].departure_s, t.stop_times[-1])
        for t in feed.trips.values()
        if t.train_number in {"15904", "15918"}
        for d in feed.service_dates[t.service_id]
    }
    for (numero, dia), (portbou, final) in cerbere.items():
        assert final.stop_id == "79316" and final.arrival_s == final.departure_s
        if numero == "15904":
            # Sale de Portbou a las 10:00, como en el cuadro.
            assert (portbou, final.arrival_s) == (36000, 36240)
        else:
            # Las 18:04 son la salida de vuelta. En enero hay días en que el regional
            # termina en Portbou y se conserva el nacional.
            regional = dia <= dt.date(2027, 1, 12) or dia in {
                dt.date(2027, 1, d) for d in (15, 22, 23, 24)
            }
            assert final.arrival_s == (64560 if regional else 65040)
