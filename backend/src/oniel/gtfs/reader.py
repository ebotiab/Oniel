"""Lectura de un fichero GTFS (zip): el de Renfe y el de Ouigo.

El fichero de Renfe rellena los campos con espacios hasta una anchura fija y usa un trip_id por
ventana de validez; aquí se normaliza todo y se expande el calendario a fechas concretas.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from oniel.network.spec import TripChange

if TYPE_CHECKING:
    from oniel.gtfs.regional import RegionalFiles

WEEKDAY_COLUMNS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


@dataclass(frozen=True)
class GtfsStop:
    stop_id: str
    name: str
    lon: float
    lat: float


@dataclass(frozen=True)
class GtfsStopTime:
    seq: int
    stop_id: str
    arrival_s: int
    departure_s: int
    pickup_type: int | None
    drop_off_type: int | None


@dataclass
class GtfsTrip:
    trip_id: str
    route_id: str
    service_id: str
    train_number: str
    product: str
    stop_times: list[GtfsStopTime] = field(default_factory=list)
    #: Se pone a True solo tras comprobar el tren en todas las fechas de la oferta.
    shared_ticket: bool = False


@dataclass
class GtfsFeed:
    agency_name: str
    stops: dict[str, GtfsStop]
    trips: dict[str, GtfsTrip]
    service_dates: dict[str, set[dt.date]]
    feed_start: dt.date
    feed_end: dt.date
    #: Viajes que trae el fichero, antes de juntar los que repiten un tren el mismo día.
    trips_in_file: int = 0
    #: Números de tren que el fichero trae en más de un viaje algún día.
    merged_train_numbers: int = 0
    #: Rótulos de routes.txt, incluidas las rutas que no tienen viajes.
    route_products: frozenset[str] = frozenset()
    #: Billete y día de circulación → viaje del tren en que se vende la plaza.
    shared_runs: dict[tuple[str, dt.date], str] = field(default_factory=dict)
    seat_order: dict[tuple[str, dt.date], int] = field(default_factory=dict)

    def daily_numbers(self) -> dict[dt.date, int]:
        """Números distintos por día tras aplicar las excepciones, antes de recortar por línea."""
        numbers: dict[dt.date, set[str]] = defaultdict(set)
        for trip in self.trips.values():
            for day in self.service_dates.get(trip.service_id, ()):
                numbers[day].add(trip.train_number)
        return {day: len(ids) for day, ids in numbers.items()}

    def stop_ids_of(self, trip: GtfsTrip) -> set[str]:
        return {s.stop_id for s in trip.stop_times}


def parse_gtfs_time(value: str) -> int:
    """'8:30:00' o '25:10:00' → segundos desde la medianoche del día de servicio."""
    h, m, s = value.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def parse_gtfs_date(value: str) -> dt.date:
    return dt.datetime.strptime(value.strip(), "%Y%m%d").date()


def _rows(zf: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    with zf.open(name) as fh:
        text = io.TextIOWrapper(fh, encoding="utf-8-sig")
        reader = csv.DictReader(text)
        return [
            {k.strip(): (v or "").strip() for k, v in row.items() if k is not None}
            for row in reader
        ]


def expand_calendar(
    calendar: list[dict[str, str]], calendar_dates: list[dict[str, str]]
) -> dict[str, set[dt.date]]:
    dates: dict[str, set[dt.date]] = defaultdict(set)
    for row in calendar:
        start, end = parse_gtfs_date(row["start_date"]), parse_gtfs_date(row["end_date"])
        weekdays = [row.get(col, "0") == "1" for col in WEEKDAY_COLUMNS]
        day = start
        while day <= end:
            if weekdays[day.weekday()]:
                dates[row["service_id"]].add(day)
            day += dt.timedelta(days=1)
    for row in calendar_dates:
        day = parse_gtfs_date(row["date"])
        if row["exception_type"] == "1":
            dates[row["service_id"]].add(day)
        else:
            dates[row["service_id"]].discard(day)
    return dict(dates)


def train_number(short_name: str, product: str) -> str:
    """Número de tren sin el producto delante: el fichero de Ouigo escribe «TGV 6477»."""
    prefix = f"{product} "
    return short_name[len(prefix) :] if product and short_name.startswith(prefix) else short_name


#: Palabras que van en minúscula dentro del nombre de una estación.
_LOWERCASE_WORDS = {"de", "del", "la", "las", "el", "los", "y"}

#: Cómo se escribe cada tipo de tren. Los ficheros de Renfe lo traen en ``route_short_name`` con
#: abreviaturas y mayúsculas que cambian de un fichero a otro («AVANT», «REG.EXP.», «PROXIMDAD»):
#: aquí se les da una sola escritura, que es la que se guarda y la que enseña el visor. No se
#: cambia un tipo por otro: «Intercity» y «Regional» son los del fichero que los trae. Un rótulo
#: que no está en la tabla se deja como viene.
PRODUCT_NAMES = {
    "AVANT": "Avant",
    "AVANT EXP": "Avant Exprés",
    "ALVIA": "Alvia",
    "AVE INT": "AVE internacional",
    "EUROMED": "Euromed",
    "MD": "Media Distancia",
    "PROXIMDAD": "Proximidad",
    "REG.EXP.": "Regional Exprés",
    "REGIONAL": "Regional",
    "TRENCELTA": "Trencelta",
}


def product_name(label: str) -> str:
    """El tipo de tren con su escritura única: «AVANT» → «Avant», «REG.EXP.» → «Regional Exprés»."""
    return PRODUCT_NAMES.get(label, label)


def _route_product(route: dict[str, str]) -> str:
    """En la SNCF el nombre corto es el código de línea y no el producto del tren."""
    short = route.get("route_short_name")
    name = route.get("route_long_name", "")
    if route.get("agency_id") == "1187" and route.get("route_type") == "2":
        if short == "802A" and name == "Paris - Espagne TGV":
            return "TGV"
        if short in {"K3", "K8", "P13"} and "Port Bou Frontiere" in name:
            return "TER"
    return product_name(short or name or "")


def _route_products(routes: Iterable[dict[str, str]]) -> set[str]:
    return {label for route in routes if (label := _route_product(route))}


def feed_products(path: Path) -> set[str]:
    """Los tipos de tren que rotula un fichero, con su escritura única (solo lee ``routes.txt``)."""
    with zipfile.ZipFile(path) as zf:
        return _route_products(_rows(zf, "routes.txt"))


def stop_name(name: str) -> str:
    """Nombre de parada legible: uno escrito todo en mayúsculas pasa a mayúscula inicial.

    «MADRID-PUERTA DE ATOCHA» → «Madrid-Puerta de Atocha». Los demás se dejan como están.
    """
    if not name.isupper():
        return name
    words = re.split(r"([ /-])", name.lower())
    return "".join(
        w if i and w in _LOWERCASE_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(words)
    )


#: Nombre corregido de algunas estaciones de fuera de la red cargada, por su código de Adif. Las
#: que son un nodo llevan el nombre del nodo (lo pone el importador); estas no tienen nodo, y el
#: fichero las escribe sin tilde o sin el guion que llevan las demás.
STOP_NAMES = {
    "10610": "Valladolid-Universidad",
    "11600": "Irún",
    "79400": "Barcelona-Estació de França",
}


def rename_stops(feed: GtfsFeed, names: Mapping[str, str]) -> None:
    """Pone a las paradas del fichero el nombre que ya tienen en Oniel, por su código.

    Lo usa un fichero que trae los códigos de estación de Adif con otros nombres (una compilación
    no oficial): así la misma estación no se llama de dos maneras según de quién sea el tren.
    """
    for stop_id, name in names.items():
        stop = feed.stops.get(stop_id)
        if stop is not None:
            feed.stops[stop_id] = replace(stop, name=name)


def _is_e1_short(trip: GtfsTrip, dates: set[dt.date], start: dt.date) -> bool:
    """Trenes parciales de las dos relaciones interurbanas, hasta Durango."""
    route = (
        "ETS-2618",
        "ETS-2603",
        "ETS-2600",
        "ETS-2655",
        "ETS-2666",
        "ETS-2602",
        "ETS-2627",
        "ETS-2594",
        "ETS-2635",
        "ETS-2656",
        "ETS-2619",
        "ETS-2640",
        "ETS-2622",
    )
    stops = tuple(t.stop_id for t in trip.stop_times)
    first, last = trip.stop_times[0], trip.stop_times[-1]
    if stops == route:
        expected = 6 * 3600 + 9 * 60, 6 * 3600 + 51 * 60
        days = {dt.date(2026, 12, d) for d in (21, 22, 23, 24, 28, 29, 30, 31)}
        if start == dt.date(2026, 12, 23):
            # Solo esta edición añade el Durango–Elgoibar de las 06:09 en enero.
            days.update(dt.date(2027, 1, d) for d in (4, 5, 6, 7))
        elif start == dt.date(2026, 12, 24):
            # La siguiente completa enero y pasa el día 6 a horario de festivo.
            enero = (dt.date(2027, 1, d) for d in range(4, 30))
            days.update(d for d in enero if d.weekday() < 5 and d.day != 6)
    elif stops == route[::-1]:
        expected = 7 * 3600 + 19 * 60, 7 * 3600 + 58 * 60 + 59
        days = {dt.date(2026, 12, 20), dt.date(2026, 12, 27)}
        days.update(dt.date(2027, 1, d) for d in (3, 10, 17, 24, 31))
    elif stops == route[10::-1]:
        # Los días 24 y 31 la salida de Eibar a las 20:41 termina en Durango.
        expected = 20 * 3600 + 41 * 60, 21 * 3600 + 11 * 60
        days = {dt.date(2026, 12, 24), dt.date(2026, 12, 31)}
    else:
        return False
    return bool(dates) and dates <= days and (first.departure_s, last.arrival_s) == expected


def _matiko_hendaia(trip: GtfsTrip, dates: set[dt.date]) -> bool:
    """El único FCC interurbano del 22 de diciembre. Los otros enlazan con Lezama."""
    stops = trip.stop_times
    return (
        dates == {dt.date(2027, 1, 2)}
        and trip.trip_id == "ES:Euskotren:Journey:15791310:"
        and len(stops) == 60
        and stops[0].stop_id == "ETS-2597"
        and stops[0].departure_s == 17 * 3600 + 52 * 60
        and stops[29].stop_id == "ETS-2626"
        and stops[29].departure_s == 19 * 3600 + 26 * 60
        and [t.stop_id for t in stops[49:]]
        == [
            "ETS-2667",
            "ETS-2610",
            "ETS-2665",
            "ETS-2625",
            "ETS-2612",
            "ETS-2654",
            "ETS-2632",
            "ETS-2636",
            "ETS-2589",
            "ETS-2649",
            "ETS-2582",
        ]
        and stops[49].arrival_s == 20 * 3600 + 55 * 60
        and stops[49].departure_s == 20 * 3600 + 58 * 60
        and stops[-1].arrival_s == 21 * 3600 + 24 * 60
        and all(t.pickup_type in (None, 0) and t.drop_off_type in (None, 0) for t in stops)
    )


def _name_departures(feed: GtfsFeed, routes: Mapping[str, dict[str, str]]) -> None:
    """FGC y Euskotren dan la línea y la hora de salida, sin número comercial.

    El identificador técnico cambia con el calendario. Comprueba la unicidad antes
    de agrupar viajes para que dos trenes distintos nunca se fundan en uno.
    """
    expected = {
        "FGC": ("RL2", "RL2"),
        "Euskotren Trena": ("ES:Euskotren:Line:62:", "E1"),
    }
    if feed.agency_name not in expected:
        raise ValueError("Se esperaba un horario de FGC o de Euskotren")
    route_id, base = expected[feed.agency_name]
    products = {route_id: base}
    extra = "ES:Euskotren:Line:Inf-56:"
    if base == "E1" and extra in routes:
        products[extra] = "FCC"
    if set(routes) != set(products):
        raise ValueError(f"Se esperaba solo la {base} de {feed.agency_name}")
    for key, label in products.items():
        route = routes[key]
        if route.get("route_short_name") != label or route.get("route_type") != "2":
            raise ValueError(f"Se esperaba la {label} ferroviaria")
    days: dict[str, set[dt.date]] = defaultdict(set)
    for trip in feed.trips.values():
        if trip.route_id not in products or not trip.stop_times:
            raise ValueError(f"Viaje de la {base} sin identificar: {trip.trip_id}")
        short = products[trip.route_id]
        if short == "FCC" and not _matiko_hendaia(
            trip, feed.service_dates.get(trip.service_id, set())
        ):
            raise ValueError(f"Viaje de la FCC sin validar: {trip.trip_id}")
        if short == "E1":
            cabeceras = {trip.stop_times[0].stop_id, trip.stop_times[-1].stop_id}
            desde_matiko = "ETS-2597" in cabeceras and bool(
                cabeceras & {"ETS-2619", "ETS-2622", "ETS-2633", "ETS-2667"}
            )
            desde_pasaia = "ETS-2667" in cabeceras and bool(cabeceras & {"ETS-2618", "ETS-2633"})
            if not (
                desde_matiko
                or desde_pasaia
                or _is_e1_short(
                    trip, feed.service_dates.get(trip.service_id, set()), feed.feed_start
                )
            ):
                raise ValueError(f"Cabeceras sin validar en la E1: {trip.trip_id}")
        hour, rest = divmod(trip.stop_times[0].departure_s, 3600)
        minute, second = divmod(rest, 60)
        label = f"{short} de las {hour:02}:{minute:02}"
        dates = feed.service_dates.get(trip.service_id, set())
        # La prolongación a Hendaia sustituye a la E1 que terminaba en Pasaia.
        departure = f"{hour:02}:{minute:02}"
        if second or not days[departure].isdisjoint(dates):
            raise ValueError(f"Revisar la hora de salida de {label}")
        days[departure].update(dates)
        trip.train_number = label


def read_feed(
    path: Path,
    *,
    stop_id_prefix: str | None = None,
    stop_id_aliases: Mapping[str, str] | None = None,
    train_number_field: str = "trip_short_name",
    trip_changes: Sequence[TripChange] = (),
    active_from: dt.date | None = None,
    regional_files: RegionalFiles | None = None,
) -> GtfsFeed:
    """Lee un GTFS y deja un viaje por número de tren y día (``oniel.gtfs.variants``).

    Con ``stop_id_prefix`` se quita ese prefijo de los ``stop_id`` que lo llevan, y con
    ``stop_id_aliases`` se cambian por el código de Adif los que el fichero trae con otro.
    """
    from oniel.gtfs.changes import keep_rail, link_seats
    from oniel.gtfs.regional import RegionalFiles, revise_timetable, supplement
    from oniel.gtfs.variants import merge_same_day_trips

    aliases = stop_id_aliases or {}

    def stop_id(value: str) -> str:
        plain = value.removeprefix(stop_id_prefix) if stop_id_prefix else value
        return aliases.get(plain, plain)

    with zipfile.ZipFile(path) as zf:
        agency = _rows(zf, "agency.txt")
        stops = {
            stop_id(r["stop_id"]): GtfsStop(
                stop_id(r["stop_id"]),
                STOP_NAMES.get(stop_id(r["stop_id"])) or stop_name(r["stop_name"]),
                float(r["stop_lon"]),
                float(r["stop_lat"]),
            )
            for r in _rows(zf, "stops.txt")
        }
        route_rows = _rows(zf, "routes.txt")
        routes = {r["route_id"]: r for r in route_rows}
        trips: dict[str, GtfsTrip] = {}
        for r in _rows(zf, "trips.txt"):
            route = routes.get(r["route_id"], {})
            product = route.get("route_short_name") or route.get("route_long_name") or ""
            trips[r["trip_id"]] = GtfsTrip(
                trip_id=r["trip_id"],
                route_id=r["route_id"],
                service_id=r["service_id"],
                train_number=train_number(r.get(train_number_field) or r["trip_id"], product),
                product=_route_product(route),
            )
        for r in _rows(zf, "stop_times.txt"):
            trip = trips.get(r["trip_id"])
            if trip is None:
                continue
            trip.stop_times.append(
                GtfsStopTime(
                    seq=int(r["stop_sequence"]),
                    stop_id=stop_id(r["stop_id"]),
                    arrival_s=parse_gtfs_time(r["arrival_time"]),
                    departure_s=parse_gtfs_time(r["departure_time"]),
                    pickup_type=int(r["pickup_type"]) if r.get("pickup_type") else None,
                    drop_off_type=int(r["drop_off_type"]) if r.get("drop_off_type") else None,
                )
            )
        for trip in trips.values():
            trip.stop_times.sort(key=lambda s: s.seq)
        calendar = _rows(zf, "calendar.txt") if "calendar.txt" in zf.namelist() else []
        calendar_dates = (
            _rows(zf, "calendar_dates.txt") if "calendar_dates.txt" in zf.namelist() else []
        )
    service_dates = expand_calendar(calendar, calendar_dates)
    all_dates = {d for ds in service_dates.values() for d in ds}
    feed = GtfsFeed(
        agency_name=agency[0]["agency_name"] if agency else "",
        stops=stops,
        trips=trips,
        service_dates=service_dates,
        feed_start=min(all_dates),
        feed_end=max(all_dates),
        trips_in_file=len(trips),
        route_products=frozenset(_route_products(route_rows)),
    )
    if train_number_field == "route_departure":
        _name_departures(feed, routes)
    for change in trip_changes:
        if change.terminal and change.terminal.stop_id not in stops:
            raise ValueError(f"Parada de transbordo desconocida: {change.terminal.stop_id}")
        if change.additional_call and change.additional_call.stop_id not in stops:
            raise ValueError(f"Parada adicional desconocida: {change.additional_call.stop_id}")
    keep_rail(feed.trips, trip_changes, feed.service_dates)
    files = regional_files or RegionalFiles()
    for change in trip_changes:
        if change.regional_offer:
            anchor = change.trip_ids[0] if change.trip_ids else None
            supplement(feed, path, anchor, change.regional_offer, files)
        elif change.regional_revision:
            revise_timetable(feed, path, change, files)
    if active_from is not None:
        # Una edición puede traer solo una parte de los trenes de días ya pasados.
        # El límite se aplica tras las correcciones y antes de combinar variantes.
        if not feed.feed_start <= active_from <= feed.feed_end:
            raise ValueError(f"Inicio de uso fuera del calendario de {path.name}: {active_from}")
        feed.service_dates = {
            key: kept
            for key, days in feed.service_dates.items()
            if (kept := {day for day in days if day >= active_from})
        }
        feed.trips = {
            key: trip for key, trip in feed.trips.items() if trip.service_id in feed.service_dates
        }
        if not feed.trips:
            raise ValueError(f"Sin viajes desde {active_from} en {path.name}")
        feed.feed_start = active_from
    feed.merged_train_numbers = merge_same_day_trips(feed)
    link_seats(feed, trip_changes)
    return feed


def select_corridor_trips(
    feed: GtfsFeed,
    required_stop_ids: list[str],
    any_of_stop_ids: list[str],
    *,
    min_node_stops: int = 0,
    node_stop_ids: frozenset[str] = frozenset(),
    exclude_stop_ids: list[str] | None = None,
) -> list[GtfsTrip]:
    """Viajes que recorren la línea según el filtro de corredor de su especificación.

    Un viaje entra si para en todas las ``required_stop_ids``, en alguna de ``any_of_stop_ids``
    (si se dan), en al menos ``min_node_stops`` paradas distintas que sean nodos de la línea y en
    ninguna de ``exclude_stop_ids``.
    """
    required, any_of = set(required_stop_ids), set(any_of_stop_ids)
    excluded = set(exclude_stop_ids or ())
    selected = []
    for trip in feed.trips.values():
        ids = feed.stop_ids_of(trip)
        if not required <= ids or (any_of and not ids & any_of) or ids & excluded:
            continue
        if min_node_stops and len(ids & node_stop_ids) < min_node_stops:
            continue
        selected.append(trip)
    selected.sort(key=lambda t: (t.train_number, t.trip_id))
    return selected
