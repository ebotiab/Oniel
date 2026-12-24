"""Circulaciones y horarios de la R11 y la R13 contrastados con el GTFS regional de Renfe."""

from __future__ import annotations

import datetime as dt
import zipfile
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

from oniel.gtfs.reader import (
    GtfsFeed,
    GtfsStopTime,
    GtfsTrip,
    _rows,
    expand_calendar,
    parse_gtfs_time,
)
from oniel.network.spec import RegionalOffer, TripChange


def _check_times(trip: GtfsTrip, rows: list[dict[str, str]]) -> None:
    """Coteja el viaje regional con el nacional del mismo número.

    Los trenes de Cerbère incluyen la vuelta a Portbou, ya publicada con otro número.
    """
    ordered = sorted(rows, key=lambda row: int(row["stop_sequence"]))
    returning = trip.stop_times[-1].stop_id == "79316"
    if returning and [r["stop_id"] for r in ordered[-3:]] != ["79315", "79316", "79315"]:
        raise ValueError("Revisar el regreso de Cerbère")
    # El cuadro regional no contiene restricciones de venta. Se respetan las del tren
    # de idéntico horario publicado en el fichero de larga y media distancia.
    full = [(s.stop_id, s.arrival_s, s.departure_s) for s in trip.stop_times]
    outward = [
        (r["stop_id"], parse_gtfs_time(r["arrival_time"]), parse_gtfs_time(r["departure_time"]))
        for r in (ordered[:-1] if returning else ordered)
    ]
    if (
        len(outward) != len(full)
        or outward[:-1] != full[:-1]
        or outward[-1][:2] != full[-1][:2]
        or full[-1][1] != full[-1][2]
        or any(r.get("pickup_type") or r.get("drop_off_type") for r in ordered)
    ):
        raise ValueError("El trayecto regional no coincide con las paradas y horas del nacional")


def _shuttles(
    feed: GtfsFeed,
    routes: set[str],
    matches: list[dict[str, str]],
    stops: dict[str, list[dict[str, str]]],
    days: dict[str, set[dt.date]],
) -> None:
    """Lanzaderas de Les Borges. No hay un viaje equivalente en el fichero nacional."""
    used = {
        (t.train_number, day)
        for t in feed.trips.values()
        if t.train_number.startswith("3350")
        for day in feed.service_dates[t.service_id]
    }
    # El fichero regional da una clave distinta por día. Solo se juntan horarios idénticos.
    combined: dict[tuple[str, str, tuple[GtfsStopTime, ...]], set[dt.date]] = defaultdict(set)
    for row in matches:
        key, service = row["trip_id"], row["service_id"]
        number = key.removeprefix(service).removesuffix("R13")
        if (
            row["route_id"] not in routes
            or key != service + number + "R13"
            or number not in {f"3350{i}" for i in range(10)}
            or row.get("block_id") != service + number
        ):
            raise ValueError(f"Revisar el número y la línea de la lanzadera {key}")
        calls: list[GtfsStopTime] = []
        for i, r in enumerate(sorted(stops[key], key=lambda st: int(st["stop_sequence"])), 1):
            arr, dep = parse_gtfs_time(r["arrival_time"]), parse_gtfs_time(r["departure_time"])
            if (
                r["stop_id"] not in feed.stops
                or int(r["stop_sequence"]) != i
                or r.get("pickup_type")
                or r.get("drop_off_type")
                or arr > dep
                or (calls and calls[-1].departure_s >= arr)
            ):
                raise ValueError(f"Revisar la parada de la lanzadera {key}")
            calls.append(GtfsStopTime(i, r["stop_id"], arr, dep, None, None))
        ids = [c.stop_id for c in calls]
        if ids and ids[0] == "73003":
            ids.reverse()
        if ids not in (["78400", "73001", "73002", "73003"], ["78400", "73002", "73003"]):
            raise ValueError(f"Revisar el trayecto de la lanzadera {key}")
        dates = days.get(service)
        if (
            not dates
            or min(dates) < feed.feed_start
            or max(dates) > feed.feed_end
            or any((number, d) in used for d in dates)
        ):
            raise ValueError(f"Viaje de la R13 repetido o fuera del calendario en {key}")
        used.update((number, d) for d in dates)
        combined[(number, row["route_id"], tuple(calls))].update(dates)
    for (number, route, times), dates in combined.items():
        name = f"{number}@R13-{min(dates)}"
        if name in feed.trips or name in feed.service_dates:
            raise ValueError(f"Viaje regional duplicado {name}")
        feed.trips[name] = GtfsTrip(name, route, name, number, "Regional", list(times))
        feed.service_dates[name] = dates


@dataclass
class _Tables:
    dates: dict[str, set[dt.date]]
    routes: dict[str, set[str]]
    trips: list[dict[str, str]]
    stops: dict[str, list[dict[str, str]]]


def _read(path: Path) -> _Tables:
    with zipfile.ZipFile(path) as archive:
        tables = set(archive.namelist())
        days = expand_calendar(
            _rows(archive, "calendar.txt") if "calendar.txt" in tables else [],
            _rows(archive, "calendar_dates.txt") if "calendar_dates.txt" in tables else [],
        )
        routes: dict[str, set[str]] = defaultdict(set)
        for row in _rows(archive, "routes.txt"):
            if row["route_type"] == "2" and row["route_short_name"] in ("R11", "R13"):
                routes[row["route_short_name"]].add(row["route_id"])
        trips = list(_rows(archive, "trips.txt"))
        allowed = {code for group in routes.values() for code in group}
        wanted = {r["trip_id"] for r in trips if r["route_id"] in allowed}
        stops: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in _rows(archive, "stop_times.txt"):
            if row["trip_id"] in wanted:
                stops[row["trip_id"]].append(row)
    return _Tables(days, routes, trips, stops)


class RegionalFiles:
    """Una lectura por fichero regional, aunque se use en varias ediciones nacionales."""

    def __init__(self) -> None:
        self._files: dict[Path, _Tables] = {}

    def load(self, path: Path) -> _Tables:
        if path not in self._files:
            self._files[path] = _read(path)
        return self._files[path]


def supplement(
    feed: GtfsFeed,
    path: Path,
    code: str | None,
    offer: RegionalOffer,
    files: RegionalFiles | None = None,
) -> None:
    """Lee los días del fichero regional sin modificar ningún calendario del nacional."""
    data = (files or RegionalFiles()).load(path.with_name(offer.file))
    routes = data.routes.get(offer.route, set())
    days, stops = data.dates, data.stops
    wanted = set(offer.trips)
    matches = [r for r in data.trips if r["trip_id"] in wanted]
    if (
        len(matches) != len(offer.trips)
        or {r["trip_id"] for r in matches} != wanted
        or len(offer.trips) != len(wanted)
    ):
        raise ValueError("Falta un viaje regional o está repetido")
    if code is None and offer.route == "R13":
        _shuttles(feed, routes, matches, stops, days)
        return
    trip = feed.trips.get(code) if code is not None else None
    if not trip or trip.product != "Regional" or offer.route != "R11":
        raise ValueError("Revisar el tren de referencia de la R11")
    existing = {
        day
        for other in feed.trips.values()
        if other.train_number == trip.train_number
        for day in feed.service_dates[other.service_id]
    }
    dates: set[dt.date] = set()
    for row in matches:
        key = row["trip_id"]
        if (
            row["route_id"] not in routes
            or key != row["service_id"] + trip.train_number + offer.route
        ):
            raise ValueError(f"Número de tren o servicio regional incorrecto en {key}")
        _check_times(trip, stops[key])
        extra = days.get(row["service_id"])
        if not extra or (extra & (dates | existing)):
            raise ValueError(f"Viaje regional sin fechas o repetido en {key}")
        if min(extra) < feed.feed_start or max(extra) > feed.feed_end:
            raise ValueError(f"El viaje {key} está fuera de la vigencia del horario")
        dates.update(extra)
    name = f"{trip.train_number}@{offer.route}-{min(dates)}"
    if name in feed.trips or name in feed.service_dates:
        raise ValueError(f"Viaje regional duplicado {name}")
    feed.trips[name] = replace(
        trip, trip_id=name, service_id=name, stop_times=list(trip.stop_times)
    )
    feed.service_dates[name] = dates


def revise_timetable(feed: GtfsFeed, path: Path, change: TripChange, files: RegionalFiles) -> None:
    """Coteja un horario publicado con dos GTFS sin trasladar permisos entre ellos."""
    from oniel.gtfs.changes import _split_period

    revision = change.regional_revision
    period = change.period
    if not revision or not period:
        raise ValueError("La revisión regional necesita su vigencia")
    data = files.load(path.with_name(revision.file))
    ids = set(revision.trips)
    routes = data.routes.get(revision.route, set())
    matches = [r for r in data.trips if r["trip_id"] in ids]
    if (
        not ids
        or len(matches) != len(revision.trips)
        or len(ids) != len(matches)
        or {row["trip_id"] for row in matches} != ids
    ):
        raise ValueError("Revisar las referencias del horario regional")
    # Cada referencia debe respaldar las mismas paradas y horas. Las fechas se
    # cotejan contra las variantes nacionales antes de dividir un solo calendario.
    dates: set[dt.date] = set()
    schedule: tuple[tuple[str, int, int], ...] = ()
    for row in matches:
        ref = row["trip_id"]
        days = data.dates.get(row["service_id"], set())
        if (
            row["route_id"] not in routes
            or not ref.endswith(revision.number + revision.route)
            or not days
            or dates & days
        ):
            raise ValueError(f"Revisar el número o los días de {ref}")
        dates.update(days)
        ordered = sorted(data.stops.get(ref, []), key=lambda x: int(x["stop_sequence"]))
        if revision.destination == "79316":
            # El regional incluye la vuelta desde Cerbère, que el nacional da con otro número.
            if [x["stop_id"] for x in ordered[-3:]] != ["79315", "79316", "79315"]:
                raise ValueError(f"Revisar el regreso de Cerbère en {ref}")
            last = ordered[-2]
            ordered = [*ordered[:-2], {**last, "departure_time": last["arrival_time"]}]
        clocks = tuple(
            (x["stop_id"], parse_gtfs_time(x["arrival_time"]), parse_gtfs_time(x["departure_time"]))
            for x in ordered
        )
        if (
            len(clocks) < 2
            or len({int(x["stop_sequence"]) for x in ordered}) != len(ordered)
            or any(x.get("pickup_type") or x.get("drop_off_type") for x in ordered)
            or (schedule and schedule != clocks)
            or clocks[0][0] != revision.origin
            or clocks[0][2] != revision.departure_s
            or clocks[-1][0] != revision.destination
            or clocks[-1][1] != revision.arrival_s
            or any(arr > dep for _, arr, dep in clocks)
            or any(a[2] > b[1] for a, b in zip(clocks, clocks[1:], strict=False))
        ):
            raise ValueError(f"Revisar las horas del horario regional {ref}")
        schedule = clocks
    expected: set[dt.date] = set()
    variants: dict[str, list[GtfsStopTime]] = {}
    for key in change.trip_ids:
        train = feed.trips.get(key)
        if train is None or not train.stop_times or train.service_id not in feed.service_dates:
            raise ValueError(f"Revisar el recorrido nacional {key}")
        days = {
            day for day in feed.service_dates[train.service_id] if period[0] <= day <= period[1]
        }
        stops = train.stop_times[-len(schedule) :]
        if (
            train.train_number != revision.number
            or train.stop_times[0].stop_id != revision.previous_origin
            or train.stop_times[0].departure_s != revision.previous_departure_s
            or [s.stop_id for s in stops] != [p[0] for p in schedule]
            or days & expected
            or not days
        ):
            raise ValueError(f"Revisar el recorrido nacional {key}")
        expected.update(days)
        # Una salida desde una estación posterior no admite bajada en el nuevo origen.
        variants[key] = [
            replace(
                stop,
                arrival_s=arr,
                departure_s=dep,
                drop_off_type=1 if i == 0 else stop.drop_off_type,
            )
            for i, (stop, (_, arr, dep)) in enumerate(zip(stops, schedule, strict=True))
        ]
    omitted = frozenset(revision.except_dates)
    noticed = set(revision.notice_dates)
    if (
        not omitted <= expected
        or len(noticed) != len(revision.notice_dates)
        or noticed & (dates | omitted)
        or dates | noticed != expected - omitted
    ):
        raise ValueError(f"Revisar las fechas de {revision.number} en los dos horarios")
    for key, times in variants.items():
        updated = _split_period(feed.trips, feed.service_dates, key, period, omitted)
        feed.trips[updated].stop_times = times
