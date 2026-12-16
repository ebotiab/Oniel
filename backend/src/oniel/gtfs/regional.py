"""Circulaciones de la R11 publicadas solo en el horario regional de Renfe."""

from __future__ import annotations

import datetime as dt
import zipfile
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from oniel.gtfs.reader import GtfsFeed, GtfsTrip, _rows, expand_calendar, parse_gtfs_time
from oniel.network.spec import RegionalOffer


def _check_times(trip: GtfsTrip, rows: list[dict[str, str]]) -> None:
    """La R11 termina con Cerbère y la vuelta a Portbou, ya publicada con otro número."""
    ordered = sorted(rows, key=lambda row: int(row["stop_sequence"]))
    if [r["stop_id"] for r in ordered[-3:]] != ["79315", "79316", "79315"]:
        raise ValueError("Revisar el regreso de Cerbère")
    # El cuadro regional no contiene restricciones de venta. Se respetan las del tren
    # de idéntico horario publicado en el fichero de larga y media distancia.
    full = [(s.stop_id, s.arrival_s, s.departure_s) for s in trip.stop_times]
    outward = [
        (r["stop_id"], parse_gtfs_time(r["arrival_time"]), parse_gtfs_time(r["departure_time"]))
        for r in ordered[:-1]
    ]
    if (
        len(outward) != len(full)
        or outward[:-1] != full[:-1]
        or outward[-1][:2] != full[-1][:2]
        or full[-1][1] != full[-1][2]
        or any(r.get("pickup_type") or r.get("drop_off_type") for r in ordered)
    ):
        raise ValueError("El trayecto regional no coincide con las paradas y horas del nacional")


def supplement(feed: GtfsFeed, path: Path, code: str, offer: RegionalOffer) -> None:
    """Lee los días del fichero regional sin modificar ningún calendario del nacional."""
    trip = feed.trips.get(code)
    if not trip or trip.product != "Regional" or offer.route != "R11":
        raise ValueError("Revisar el tren de referencia de la R11")
    with zipfile.ZipFile(path.with_name(offer.file)) as archive:
        tables = set(archive.namelist())
        days = expand_calendar(
            _rows(archive, "calendar.txt") if "calendar.txt" in tables else [],
            _rows(archive, "calendar_dates.txt") if "calendar_dates.txt" in tables else [],
        )
        routes = {
            r["route_id"]
            for r in _rows(archive, "routes.txt")
            if r["route_short_name"] == offer.route and r["route_type"] == "2"
        }
        wanted = set(offer.trips)
        matches = [r for r in _rows(archive, "trips.txt") if r["trip_id"] in wanted]
        stops = defaultdict(list)
        for row in _rows(archive, "stop_times.txt"):
            if row["trip_id"] in wanted:
                stops[row["trip_id"]].append(row)
    if (
        len(matches) != len(offer.trips)
        or {r["trip_id"] for r in matches} != wanted
        or len(offer.trips) != len(wanted)
    ):
        raise ValueError("Falta un viaje regional o está repetido")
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
