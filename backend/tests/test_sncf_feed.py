"""Los TGV oficiales: extracto reproducible, calendarios, límites y ausencia de duplicados."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

import pytest
from conftest import DATA_DIR, FEED, SOURCES, SPECS, database_url_for_tests, requires_db

from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.sncf_extract import extract, rows
from oniel.gtfs.trips import route_for_trip, select_trips_for_spec
from oniel.network.spec import FeedSpec, load_feeds, load_network_spec

SNAPSHOT = DATA_DIR / "raw/sncf/gtfs_sncf_paris_espagne_2026-11-26.zip"
DAY = dt.date(2026, 11, 26)
NUMBERS = {"9706", "9708", "9713", "9715"}


@pytest.fixture(scope="module")
def declared() -> FeedSpec:
    """Configuración para reproducir el primer extracto, limitado a los TGV."""
    current = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("gtfs_sncf_espagne_2026-11-26.zip")
    )
    aliases = {
        k: v
        for k, v in current.stop_id_aliases.items()
        if not k.startswith("StopPoint:OCETrain TER-")
    }
    return current.model_copy(
        update={
            "file": str(SNAPSHOT.relative_to(DATA_DIR)),
            "product": "TGV",
            "stop_id_aliases": aliases,
        }
    )


@pytest.fixture(scope="module")
def sncf(declared: FeedSpec) -> GtfsFeed:
    return read_feed(
        SNAPSHOT,
        stop_id_prefix=declared.stop_id_prefix,
        stop_id_aliases=declared.stop_id_aliases,
        train_number_field=declared.train_number_field,
    )


def test_calendarios_numeros_y_restricciones_del_original(
    sncf: GtfsFeed, declared: FeedSpec
) -> None:
    """Las 63 variantes representan cuatro trenes el 26/11, sin inventar servicio nacional."""
    assert sncf.agency_name == "SNCF VOYAGEURS"
    assert (sncf.feed_start, sncf.feed_end) == (dt.date(2026, 11, 25), dt.date(2027, 4, 30))
    assert len(sncf.trips) == 63 and sncf.merged_train_numbers == 0
    assert declared.product == "TGV" and not declared.names_stops
    assert declared.train_number_field == "trip_headsign"
    days = Counter(
        (t.train_number, d) for t in sncf.trips.values() for d in sncf.service_dates[t.service_id]
    )
    assert len(days) == 626 and set(days.values()) == {1}
    current = [t for t in sncf.trips.values() if DAY in sncf.service_dates[t.service_id]]
    assert {t.train_number for t in current} == NUMBERS
    for trip in current:
        spanish = [s for s in trip.stop_times if s.stop_id in {"71801", "79300", "04307"}]
        assert len(spanish) == 3
        towards_france = trip.stop_times[0].stop_id == "71801"
        assert {(s.pickup_type, s.drop_off_type) for s in spanish} == (
            {(0, 1)} if towards_france else {(1, 0)}
        )
    # No se adivina el número comercial a partir de cualquier destino de otro proveedor.
    plain = read_feed(SNAPSHOT)
    assert all(t.train_number == t.trip_id for t in plain.trips.values())


def test_solo_entran_en_la_alta_velocidad_hasta_el_limite(sncf: GtfsFeed) -> None:
    """Ningún TGV se suma a la línea convencional ni crea líneas o estaciones francesas."""
    selected = {}
    for path in SPECS:
        spec = load_network_spec(path)
        trips = select_trips_for_spec(sncf, spec)
        if not trips:
            continue
        selected[spec.line.id] = len(trips)
        if spec.line.id == "llers-frontera-pertus":
            for trip in trips:
                route = route_for_trip(spec, trip)
                assert route and {route.first_stop_id, route.last_stop_id} == {"04307", "87374"}
            assert spec.stop_mappings["87374"].exits == ["frontera-pertus"]
            continue
        for trip in trips:
            for stop in trip.stop_times:
                mapping = spec.stop_mappings[stop.stop_id]
                if stop.stop_id.startswith("87"):
                    assert mapping.node is None and mapping.exits == [
                        "limite-seccion-internacional"
                    ]
                    if stop.stop_id == "87374":
                        assert mapping.via[0].external_exit == "frontera-pertus"
                    else:
                        assert not mapping.via
    assert selected == {"lav-barcelona-figueres": 63, "llers-frontera-pertus": 63}


def test_las_estaciones_francesas_compartidas_reutilizan_su_codigo(
    declared: FeedSpec, feed: GtfsFeed
) -> None:
    """Nombre y posición del original confirman los cinco destinos compartidos con Renfe."""
    from oniel.geo import haversine_km

    original = read_feed(SNAPSHOT, stop_id_prefix=declared.stop_id_prefix)
    aliases = {
        "87784009": "87374",
        "87781104": "87088",
        "87773002": "87173",
        "87775007": "87302",
        "87763029": "87810",
    }
    assert all(declared.stop_id_aliases[a] == b for a, b in aliases.items())
    for sncf_id, renfe_id in aliases.items():
        a, b = original.stops[sncf_id], feed.stops[renfe_id]
        assert haversine_km((a.lon, a.lat), (b.lon, b.lat)) < 0.15
    # Las dos estaciones de Montpellier y las dos de Nimes siguen siendo distintas.
    assert "87688887" not in declared.stop_id_aliases
    assert "87703975" not in declared.stop_id_aliases


def test_extracto_conserva_referencias_y_es_reproducible(tmp_path: Path) -> None:
    """Filtra otra ruta sin perder padres, excepciones ni metadatos de la que permanece."""
    original = tmp_path / "original.zip"
    with zipfile.ZipFile(SNAPSHOT) as source, zipfile.ZipFile(original, "w") as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "routes.txt":
                data += b"otra,1187,,Otra ruta,,2,,,\n"
            target.writestr(name, data)
    provenance = {"sha256": hashlib.sha256(original.read_bytes()).hexdigest()}
    out = tmp_path / "extracto.zip"
    manifest = extract(original, out, provenance)
    assert out.read_bytes() == SNAPSHOT.read_bytes()
    assert manifest["extract"]["size_bytes"] < 10_000
    with zipfile.ZipFile(out) as archive:
        tables = {n: list(rows(archive, n)) for n in archive.namelist()}
    stops = {s["stop_id"] for s in tables["stops.txt"]}
    assert len(stops) == 28
    assert all(not s["parent_station"] or s["parent_station"] in stops for s in tables["stops.txt"])
    assert all(s["stop_id"] in stops for s in tables["stop_times.txt"])
    services = {s["service_id"] for s in tables["calendar_dates.txt"]}
    assert all(t["service_id"] in services for t in tables["trips.txt"])
    assert "calendar.txt" not in tables
    assert tables["transfers.txt"] == [] and len(tables["feed_info.txt"]) == 1
    # Un cambio de esquema del productor necesita revisión, no una pérdida silenciosa.
    with zipfile.ZipFile(original, "a") as archive:
        archive.writestr("fare_rules.txt", "fare_id,route_id\nnueva,otra\n")
    provenance["sha256"] = hashlib.sha256(original.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="Tablas que requieren revisión"):
        extract(original, out, provenance)
    with pytest.raises(ValueError, match="huella"):
        extract(original, out, {"sha256": "incorrecta"})


@requires_db
async def test_importacion_repetida_fichas_y_destinos(declared: FeedSpec) -> None:
    """La misma fuente se importa dos veces y conserva cuatro trenes en cada estación y tramo."""
    from oniel.db.migrate import drop_everything, migrate
    from oniel.db.pool import connect
    from oniel.gtfs.importer import import_gtfs
    from oniel.network.importer import import_network
    from oniel.repo.services_repo import calls_at_node, destinations_from_node, passes_on_segment

    dsn = database_url_for_tests()
    assert dsn is not None
    async with connect(dsn) as conn:
        await drop_everything(conn)
        await migrate(conn)
        for spec in SPECS:
            await import_network(conn, spec, SOURCES, DATA_DIR)
        for _ in range(2):
            result = await import_gtfs(
                conn,
                SNAPSHOT,
                SPECS,
                source_id=declared.source_id,
                operator_id=declared.operator_id,
                retrieved_on=declared.retrieved_on,
                data_dir=DATA_DIR,
                product=declared.product,
                stop_id_prefix=declared.stop_id_prefix,
                stop_id_aliases=declared.stop_id_aliases,
                names_stops=declared.names_stops,
                train_number_field=declared.train_number_field,
            )
            assert result["trips_imported"] == 63
        assert await conn.fetchval("SELECT count(*) FROM datasets") == 1
        assert await conn.fetchval("SELECT count(*) FROM services") == 63
        assert await conn.fetchval("SELECT count(*) FROM service_dates") == 626
        for node in ("barcelona-sants", "girona", "figueres-vilafant"):
            calls = await calls_at_node(conn, node, DAY)
            assert len(calls) == 4
            assert {c["train_number"] for c in calls} == NUMBERS
            assert all(c["operator_id"] == "sncf" and c["product"] == "TGV" for c in calls)
            destinations = await destinations_from_node(conn, node, DAY)
            assert destinations
            # Restricción comercial del GTFS: los TGV no venden trayectos entre estas estaciones.
            assert all(
                d.node_id not in {"barcelona-sants", "girona", "figueres-vilafant"}
                for d in destinations
            )
        segments = await conn.fetch(
            "SELECT id FROM segments WHERE line_id IN ('lav-barcelona-figueres','llers-frontera-pertus')"
        )
        assert len(segments) == 7 + 2
        for segment in segments:
            passes = await passes_on_segment(conn, segment["id"], DAY)
            assert len(passes) == 4
            assert {p.service.train_number for p in passes} == NUMBERS
        assert (
            await conn.fetchval(
                "SELECT count(*) FROM service_segment_passes p JOIN segments s ON s.id=p.segment_id WHERE s.line_id NOT IN ('lav-barcelona-figueres','llers-frontera-pertus')"
            )
            == 0
        )

        # Los destinos externos compartidos también se agrupan: un solo Perpignan con ambos operadores.
        await import_gtfs(
            conn,
            FEED,
            SPECS,
            source_id="renfe-gtfs-av-ld-md",
            operator_id="renfe",
            data_dir=DATA_DIR,
        )
        for node in ("barcelona-sants", "girona", "figueres-vilafant"):
            destinations = await destinations_from_node(conn, node, DAY)
            perpignan = [d for d in destinations if d.name == "Perpignan"]
            assert len(perpignan) == 1
            assert perpignan[0].stop_id == "87374"
            assert {o.operator_id for o in perpignan[0].operators} == {"sncf", "renfe"}
            assert perpignan[0].trains == sum(o.trains for o in perpignan[0].operators)


def test_tgv_de_diciembre_cuatro_al_dia_y_dos_estaciones_distintas_en_valence(
    declared: FeedSpec, sncf: GtfsFeed
) -> None:
    """Misma oferta en España en los 137 días comunes y ocho circulaciones por Valence Ville."""
    path = SNAPSHOT.with_name("gtfs_sncf_espagne_2026-12-16.zip")
    definition = next(f for f in load_feeds(SOURCES) if f.file == str(path.relative_to(DATA_DIR)))
    assert definition.retrieved_on == dt.date(2026, 12, 16)
    aliases = definition.stop_id_aliases
    assert {
        k: v for k, v in aliases.items() if not k.startswith("StopPoint:OCETrain TER-")
    } == declared.stop_id_aliases
    assert aliases["StopPoint:OCETrain TER-71793150"] == "79315"
    assert aliases["StopPoint:OCETrain TER-87785006"] == "87785006"
    assert aliases["StopPoint:OCETrain TER-87784009"] == aliases["87784009"] == "87374"
    assert sum(k.startswith("StopPoint:OCETrain TER-") for k in aliases) == 38
    manifest = json.loads(path.with_suffix(".json").read_text())
    assert manifest["extract"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest["extract"]["rows"]["stops.txt"] == 98
    assert manifest["criterion"]["trips_at_terminal"] == 33
    assert manifest["original"]["archive_url"].endswith("83582.20261216.003105.338462.zip")
    current = read_feed(
        path,
        stop_id_prefix=definition.stop_id_prefix,
        stop_id_aliases=definition.stop_id_aliases,
        train_number_field=definition.train_number_field,
    )
    assert (current.feed_start, current.feed_end) == (dt.date(2026, 12, 15), dt.date(2027, 5, 31))
    assert len(current.trips) == 107 and current.merged_train_numbers == 0
    assert sum(t.product == "TGV" for t in current.trips.values()) == 74
    assert sum(t.product == "TER" for t in current.trips.values()) == 33
    assert current.route_products == {"TGV", "TER"}
    assert current.stops["87761007"].name == "Valence Ville"
    assert "TGV" in current.stops["87810"].name
    line = load_network_spec(DATA_DIR / "curated/lav-barcelona-figueres.json")
    assert len(select_trips_for_spec(current, line)) == 74
    section = load_network_spec(DATA_DIR / "curated/llers-frontera-pertus.json")
    assert len(select_trips_for_spec(current, section)) == 74
    assert line.stop_mappings["87761007"].exits == ["limite-seccion-internacional"]
    assert line.stop_mappings["87761007"].node is None

    def calendar(
        feed: GtfsFeed,
    ) -> dict[tuple[dt.date, str], list[tuple[str, int, int, int | None, int | None]]]:
        result = {}
        for trip in feed.trips.values():
            if trip.product == "TER":
                continue
            stops = [
                (s.stop_id, s.arrival_s, s.departure_s, s.pickup_type, s.drop_off_type)
                for s in trip.stop_times
            ]
            for day in feed.service_dates[trip.service_id]:
                key = day, trip.train_number
                assert key not in result
                result[key] = stops
        return result

    old, new = calendar(sncf), calendar(current)
    assert set(new) == {
        (current.feed_start + dt.timedelta(days=i), number)
        for i in range(168)
        for number in ("9704", "9708", "9711", "9715")
    }
    assert len(set(old) & set(new)) == 137 * 4
    valence = {key for key, stops in new.items() if any(s[0] == "87761007" for s in stops)}
    assert valence == {
        (dt.date(2027, 5, day), number)
        for day, numbers in [
            (8, ("9708",)),
            (15, ("9704",)),
            (16, ("9704", "9708", "9711", "9715")),
            (22, ("9708",)),
            (29, ("9708",)),
        ]
        for number in numbers
    }
    for key, stops in new.items():
        spanish = [(s[0], s[3], s[4]) for s in stops if s[0] in {"71801", "79300", "04307"}]
        if key[1] in {"9704", "9708"}:
            assert spanish == [("71801", 0, 1), ("79300", 0, 1), ("04307", 0, 1)]
        else:
            assert spanish == [("04307", 1, 0), ("79300", 1, 0), ("71801", 1, 0)]
        if key in old:
            assert [s for s in stops if s[0] != "87703975"] == [
                s for s in old[key] if s[0] != "87703975"
            ]
    changes = {k for k in old.keys() & new.keys() if old[k] != new[k]}
    assert changes == {(dt.date(2027, 3, d), "9711") for d in (1, 2, 5, 8, 9, 12)}
    for key in changes:
        arrival = 9 * 3600 + 49 * 60
        departure = 9 * 3600 + 52 * 60
        previous = next(s for s in old[key] if s[0] == "87703975")
        current_stop = next(s for s in new[key] if s[0] == "87703975")
        assert previous[1:3] == (arrival - 60, departure)
        assert current_stop[1:3] == (arrival, departure)
        assert previous[3:] == current_stop[3:]


def test_el_extracto_ampliado_de_noviembre_conserva_los_tgv_y_recupera_portbou(
    sncf: GtfsFeed,
) -> None:
    path = SNAPSHOT.with_name("gtfs_sncf_espagne_2026-11-26.zip")
    spec = next(f for f in load_feeds(SOURCES) if f.file == str(path.relative_to(DATA_DIR)))
    manifest = json.loads(path.with_suffix(".json").read_text())
    old = json.loads(SNAPSHOT.with_suffix(".json").read_text())
    assert manifest["original"]["sha256"] == old["original"]["sha256"]
    assert manifest["extract"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest["criterion"]["trips_at_terminal"] == 63
    combined = read_feed(
        path,
        stop_id_prefix=spec.stop_id_prefix,
        stop_id_aliases=spec.stop_id_aliases,
        train_number_field=spec.train_number_field,
    )
    assert (combined.feed_start, combined.feed_end) == (sncf.feed_start, sncf.feed_end)
    assert len(combined.trips) == 126 and len(sncf.trips) == 63
    for code, trip in sncf.trips.items():
        assert combined.trips[code] == trip
        assert combined.service_dates[trip.service_id] == sncf.service_dates[trip.service_id]
    section = load_network_spec(DATA_DIR / "curated/portbou-estandar.json")
    trains = select_trips_for_spec(combined, section)
    assert len(trains) == 63
    assert {t.product for t in trains} == {"TER"}
    assert len({t.train_number for t in trains}) == 24
    calendar = Counter(
        (train.train_number, day)
        for train in trains
        for day in combined.service_dates[train.service_id]
    )
    assert len(calendar) == 2187 and set(calendar.values()) == {1}
    assert sum(day == dt.date(2026, 12, 11) for _, day in calendar) == 14
