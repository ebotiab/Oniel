"""Calendarios y secuencias de paradas del inventario, sin leer ni importar el visor."""

from __future__ import annotations

import hashlib
import itertools
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

from recortar import kind, rows

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ROOT = Path(__file__).resolve().parent
SOURCES = ("renfe", "rodalies", "fgc", "iryo", "sncf", "ouigo", "euskotren")
OPERATORS = {"rodalies": "renfe"}


# El archivo de posiciones de Renfe sitúa al 14123 en la Universidad de Alicante ese día.
# El contraste está en registro/vias-20261223.
VILLENA_POR_UNIVERSIDAD = frozenset({date(2026, 12, 15)})


def calendars(weekly, changes):
    """Expande todas las semanas. Un servicio puede existir solo en calendar_dates."""
    dates = {}
    for rule in weekly:
        key = rule["service_id"]
        start, end = (date.fromisoformat(rule[c]) for c in ("start_date", "end_date"))
        if end < start or key in dates or any(rule[w] not in ("0", "1") for w in DAYS):
            raise ValueError(f"Calendario incoherente o duplicado en {key}")
        dates[key] = {
            start + timedelta(days=i)
            for i in range((end - start).days + 1)
            if rule[DAYS[(start.weekday() + i) % 7]] == "1"
        }
    seen = set()
    for change in changes:
        service = change["service_id"]
        day = date.fromisoformat(change["date"])
        key = service, day
        if key in seen:
            raise ValueError(f"Excepción repetida en {key}")
        seen.add(key)
        days = dates.setdefault(service, set())
        action = change["exception_type"]
        if action == "1":
            days.add(day)
        elif action == "2":
            days.discard(day)
        else:
            raise ValueError(f"Excepción {action} desconocida para {key}")
    return dates


def seconds(clock: str) -> int:
    h, m, s = map(int, clock.split(":"))
    if h < 0 or not 0 <= m < 60 or not 0 <= s < 60:
        raise ValueError(f"Hora incoherente: {clock}")
    return h * 3600 + m * 60 + s


@dataclass(frozen=True)
class Call:
    stop: str
    arrival: int
    departure: int
    boarding: bool
    alighting: bool


@dataclass(frozen=True)
class Train:
    source: str
    trip: str
    number: str
    label: str
    route: str
    calls: tuple[Call, ...]
    dates: frozenset[date]
    block: str = ""

    @property
    def operator(self):
        return OPERATORS.get(self.source, self.source)

    @property
    def sequence(self):
        return tuple(c.stop for c in self.calls)

    @property
    def public_stops(self):
        return tuple(c.stop for c in self.calls if c.boarding or c.alighting)


def train_number(source, trip, short):
    if source == "ouigo":
        return trip["trip_short_name"].removeprefix("TGV ")
    if source == "sncf":
        return trip["trip_headsign"]
    if source == "rodalies":
        # Identificador de servicio + número + línea (el fichero no trae trip_short_name).
        key = trip["trip_id"]
        service = trip["service_id"]
        if not (key.startswith(service) and key.endswith(short)):
            raise ValueError(f"No se reconoce el identificador de servicio {key}")
        return key[len(service) : -len(short)]
    # En FGC el identificador sirve para cotejar, no es un número comercial.
    return trip.get("trip_short_name") or trip["trip_id"]


def read_trains(source, path):
    with ZipFile(path) as z:
        dates = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        routes = {r["route_id"]: r for r in rows(z, "routes")}
        stops = {r["stop_id"]: r for r in rows(z, "stops")}
        times = defaultdict(dict)
        for t in rows(z, "stop_times"):
            trip, seq = t["trip_id"], int(t["stop_sequence"])
            stop = t["stop_id"]
            if stop not in stops or seq in times[trip]:
                raise ValueError(
                    f"{source}: parada desconocida o secuencia repetida en {trip}, {seq}"
                )
            times[trip][seq] = Call(
                stop,
                seconds(t["arrival_time"]),
                seconds(t["departure_time"]),
                t.get("pickup_type") != "1",
                t.get("drop_off_type") != "1",
            )
        result = []
        problems = Counter()
        for row in rows(z, "trips"):
            product = routes[row["route_id"]]
            short = product["route_short_name"]
            mode = product["route_type"]
            if source in {"rodalies", "fgc"} and kind(source, short, mode) != "regional":
                raise ValueError(f"{source}: servicio ajeno al recorte {short}")
            if mode not in {"2", "100", "101", "102", "103", "106", "109"}:
                raise ValueError(f"Modo inesperado {mode} en {short}")
            code = row["trip_id"]
            times_by_sequence = times.pop(code, {})
            calls = tuple(times_by_sequence[s] for s in sorted(times_by_sequence))
            if len(calls) < 2:
                problems[
                    f"{source} {train_number(source, row, short)} {short} con {len(calls)} paradas"
                ] += 1
                continue
            if any(c.departure < c.arrival for c in calls) or any(
                a.departure > b.arrival for a, b in itertools.pairwise(calls)
            ):
                problems["horas no monótonas"] += 1
            days = dates.get(row["service_id"])
            if days is None:
                raise ValueError(f"{source}: no hay calendario para {code}")
            if not days:
                problems["sin días efectivos"] += 1
                continue
            result.append(
                Train(
                    source,
                    code,
                    train_number(source, row, short),
                    short or product["route_long_name"],
                    row["route_id"],
                    calls,
                    frozenset(days),
                    row.get("block_id", "") if source == "rodalies" else "",
                )
            )
        if times:
            raise ValueError(f"{source}: hay horarios sin viaje")
    return result, stops, problems


def earlier_runs(older, current):
    """Recupera los días previos si en los días comunes coinciden viaje, paradas y horas."""
    by_id = {t.trip: t for t in current}
    previous = {t.trip: t for t in older}
    if len(by_id) != len(current) or len(previous) != len(older):
        raise ValueError("Identificador de viaje repetido")
    start = min(min(t.dates) for t in current)
    finish = max(max(t.dates) for t in older)
    if start > finish or not previous.keys() <= by_id.keys():
        raise ValueError("No se pueden conciliar las dos ediciones")
    result = []
    for key, train in by_id.items():
        past = previous.get(key)
        days = past.dates if past else frozenset()
        if past and replace(past, dates=train.dates) != train:
            raise ValueError(f"Ha cambiado el itinerario o las horas de {key}")
        if {d for d in days if d >= start} != {d for d in train.dates if d <= finish}:
            raise ValueError(f"Ha cambiado el calendario de {key} en las fechas compartidas")
        result.append(replace(train, dates=train.dates | days))
    return result


def relevo(older: list[Train], newer: list[Train], start: date) -> list[Train]:
    """Una sola edición por día, incluso si la nueva aún arrastra fragmentos de ayer."""
    if not any(start in t.dates for t in newer):
        raise ValueError(f"Relevo fuera del calendario disponible el {start}")
    result = []
    for services, current in ((older, False), (newer, True)):
        for train in services:
            days = frozenset(day for day in train.dates if (day >= start) == current)
            if days:
                result.append(replace(train, dates=days))
    return result


SNCF_22 = "6cd7e8048dc242151ce1023f9454aba8cd189edb7a9bbcbf7972d2bc9b91a636"


def suprimir_ter(trains, prueba):
    """El TER de Avignon a Portbou del 23 figura anulado en SIRI y GTFS-RT."""
    dia = date(2026, 12, 23)
    if (
        prueba["fecha"] != dia.isoformat()
        or prueba["tren"] != "86983"
        or prueba["hora_prevista"] != "13:46"
        or "0837" not in prueba["avisos_coincidentes"]
    ):
        raise ValueError("Revisar el aviso del TER a Portbou")
    (viaje,) = [t for t in trains if t.trip == prueba["viaje"]]
    if (
        viaje.source != "sncf"
        or viaje.number != "86983"
        or dia not in viaje.dates
        or len(viaje.dates) != 110
        or len(viaje.calls) != 26
        or viaje.calls[0].stop[-8:] != "87765008"
        or viaje.calls[0].departure != 34440
        or viaje.calls[-1].stop[-8:] != "71793150"
        or viaje.calls[-1].arrival != 49560
    ):
        raise ValueError("No coincide la expedición anulada del 23 de diciembre")
    return [replace(t, dates=t.dates - {dia}) if t is viaje else t for t in trains]


def inputs(base=ROOT, downloads=None):
    data = json.loads((base / "fuentes.json").read_text(encoding="utf-8"))
    for source in SOURCES:
        record = data[source]
        path = base / record["archivo"]
        if downloads and (downloads / path.name).is_file():
            path = downloads / path.name
        if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"{source}: la huella no coincide con la de la descarga comprobada")
        trains, stops, issues = read_trains(source, path)
        if source == "sncf" and record["sha256"] == SNCF_22:
            aviso = base / "registro/sncf-20261223/supresion.json"
            trains = suprimir_ter(trains, json.loads(aviso.read_bytes()))
        if source == "euskotren":
            from arroa import completar
            from recorte_e1 import ENERO, NAVIDAD, NUEVA, comprobar

            comprobar(trains, stops, NAVIDAD)
            trains = list(completar(trains))
        # De la edición más reciente a la más antigua. Cada relevo respeta
        # la fecha de entrada efectiva, aunque el fichero incluya el día anterior.
        historic = sorted(
            (
                name
                for name in data
                if name.startswith(source + "-")
                and len(name) == len(source) + 9
                and name[-8:].isdigit()
                and source in {"renfe", "rodalies", "sncf", "ouigo", "euskotren"}
                # El 20 y el 21 se hicieron dos recortes de la misma edición.
                # El segundo incluye los tres cortos y sustituye al primero.
                and name != "euskotren-20261220"
            ),
            reverse=True,
        )
        current = record
        for last in historic:
            previous = data[last]
            start = date.fromisoformat(current["desde"])
            if date.fromisoformat(last[-8:]) >= start:
                raise ValueError(f"Edición anterior fuera de orden {last}")
            old = base / previous["archivo"]
            if downloads and (downloads / old.name).is_file():
                old = downloads / old.name
            if hashlib.sha256(old.read_bytes()).hexdigest() != previous["sha256"]:
                raise ValueError(f"La huella de {last} no coincide")
            older, stations, problems = read_trains(source, old)
            if source == "sncf" and previous["sha256"] == SNCF_22:
                aviso = base / "registro/sncf-20261223/supresion.json"
                older = suprimir_ter(older, json.loads(aviso.read_bytes()))
            if source == "euskotren":
                from recorte_e1 import comprobar, mismas_paradas

                if last == "euskotren-20261223":
                    comprobar(older, stations, ENERO)
                elif last == "euskotren-20261222":
                    comprobar(older, stations, NUEVA)
                else:
                    comprobar(older, stations)
                mismas_paradas(stations, stops)
            elif any(stops[k] != stations[k] for k in stops.keys() & stations.keys()):
                raise ValueError(f"Revisar los cambios de paradas de {source}")
            stops = stations | stops
            issues.update(problems)
            trains = relevo(older, trains, start)
            current = previous
        if source == "fgc" and "fgc-1041" in data:
            previous = data["fgc-1041"]
            old = base / previous["archivo"]
            if hashlib.sha256(old.read_bytes()).hexdigest() != previous["sha256"]:
                raise ValueError("La huella de la edición anterior de FGC no coincide")
            older, stations, problems = read_trains(source, old)
            if problems or any(stops.get(k) != v for k, v in stations.items()):
                raise ValueError("Revisar la relación de viajes y paradas de FGC")
            trains = earlier_runs(older, trains)
        yield source, (trains, stops, issues)


def combine(trains: list[Train], issues: Counter) -> list[Train]:
    """Agrupa fragmentos de una misma circulación únicamente en los días de solape.

    Un servicio que cambia de paradas algún día origina patrones distintos. Si
    dos trozos no comparten ninguna estación no se inventa una unión entre ellos.
    """
    by_day = defaultdict(list)
    for train in trains:
        for day in train.dates:
            by_day[train.number, day].append(train)
    variations = defaultdict(set)
    for (_, day), group in by_day.items():
        variations[tuple(sorted(group, key=lambda x: (-len(x.calls), x.trip)))].add(day)
    merged = []
    for group, days in variations.items():
        main, *rest = group
        # Un número puede comercializar dos ramas, cada una con su propia
        # llegada a Murcia. Unirlas por hora inventaría un viaje de Lorca a
        # Cartagena. Se conservan las ramas originales y se señala el solape.
        if len(group) > 1:
            maximal = [
                train
                for train in group
                if not any(set(train.sequence) < set(other.sequence) for other in group)
            ]
            known = set(main.sequence)
            for _ in range(len(group)):
                for t in group:
                    if set(t.sequence).intersection(known):
                        known.update(t.sequence)
            disconnected = any(not set(t.sequence).intersection(known) for t in group)
            competing = {t.sequence[0] for t in group} >= {"06006", "61307"} or {
                t.sequence[-1] for t in group
            } >= {"06006", "61307"}
            # Las ofertas 38123 y 14123 del 15 de diciembre figuran con
            # salidas de Villena distintas. Mezclarlos colocaría Sant Vicent
            # Centre antes de Novelda. Se informa la colisión y se conserva
            # la oferta que circuló, por la Universidad de Alicante a las 08:22.
            conflicting = (
                main.source == "renfe"
                and main.number in {"38123", "14123"}
                and len({c.departure for t in group for c in t.calls if c.stop == "60902"}) > 1
            )
            if disconnected or competing or conflicting:
                issues["días con ramas incompatibles para un mismo número"] += len(days)
                if conflicting and days <= VILLENA_POR_UNIVERSIDAD:
                    maximal = [t for t in maximal if "60913" not in t.sequence]
                for t in maximal:
                    merged.append(
                        Train(
                            t.source, t.trip, t.number, t.label, t.route, t.calls, frozenset(days)
                        )
                    )
                continue
        calls = list(main.calls)
        known = {c.stop: c for c in calls}
        if rest:
            issues["días con varios fragmentos para un mismo número"] += len(days)
        for t in rest:
            if t.label != main.label:
                issues["productos distintos para un mismo número"] += len(days)
            for c in t.calls:
                if c.stop not in known:
                    i = next(
                        (i for i, other in enumerate(calls) if c.arrival < other.arrival),
                        len(calls),
                    )
                    calls.insert(i, c)
                    known[c.stop] = c
                elif (known[c.stop].arrival, known[c.stop].departure) != (c.arrival, c.departure):
                    old = known[c.stop]
                    if (c.arrival == old.arrival or c.departure == old.departure) and (
                        c.arrival == c.departure or old.arrival == old.departure
                    ):
                        issues["horas de espera distintas en fragmentos"] += len(days)
                    else:
                        issues["horas contradictorias entre fragmentos"] += len(days)
        if rest and any(a.departure > b.arrival for a, b in itertools.pairwise(calls)):
            issues["solape temporal tras agrupar fragmentos"] += len(days)
        code = "+".join(t.trip for t in group)
        merged.append(
            Train(
                main.source,
                code,
                main.number,
                main.label,
                main.route,
                tuple(calls),
                frozenset(days),
            )
        )
    return sorted(merged, key=lambda x: (x.number, x.trip))


# Paradas extranjeras de la edición contrastada. 94002 y 94004 pertenecen
# a Ciudad Real y no se descartan con una prueba de prefijos portugueses.
FRANCE = {"87089", "87912", "87814", "87302", "87173", "87088", "87374", "87303", "87810"}
PORTUGAL = {"94346", "94021", "96122", "94033", "22402"}
BORDER = "límite-"
FRENCH_CODES = {"71718010": "71801", "71793000": "79300", "71043075": "04307", "71793150": "79315"}


def station_code(source, stop, stops):
    if source == "ouigo":
        if not stop.startswith("0071"):
            raise ValueError(f"Revisar el código de Ouigo {stop}")
        return stop[4:]
    if source == "iryo" and stop == "37700":
        # Puertollano en el fichero no oficial.
        return "37300"
    if source == "sncf":
        uic = stop.rsplit("-", 1)[-1]
        if uic.startswith("71"):
            return FRENCH_CODES[uic]
        return "FR-" + uic
    if source == "euskotren":
        from recorte_e1 import codigo

        return codigo(stops[stop].get("parent_station") or stop)
    if source == "fgc":
        parent = stops[stop].get("parent_station") or stop
        return "78400" if parent == "LE" else "FGC-" + parent
    return stop


def national(train, stops):
    """Recorta los servicios internacionales en la frontera, no en la última parada."""
    result = []
    for c in train.calls:
        code = station_code(train.source, c.stop, stops)
        if code == "ETS-2582":
            code = BORDER + "bidasoa"
        elif code in PORTUGAL:
            code = BORDER + "miño"
        elif code in FRANCE or code.startswith("FR-"):
            code = BORDER + ("pertús" if train.label in {"AVE", "802A", "AVE INT"} else "portbou")
        elif code == "79316":
            code = BORDER + "portbou"
        if code.startswith(BORDER) and result and result[-1] == code:
            continue
        if c.alighting or c.boarding or code.startswith(BORDER):
            result.append(code)
    return tuple(result)


def category(train: Train):
    """El uso de una LAV por un tren de otras marcas requiere contrastar su itinerario."""
    if train.source in {"iryo", "ouigo"} or train.label in {
        "802A",
        "AVE",
        "AVLO",
        "AVE Euromed",
        "AVE INT",
    }:
        return "AV"
    if train.label in {"AVANT", "AVANT EXP"}:
        return "AV+MD"
    if train.source in {"rodalies", "fgc", "euskotren"} or train.label in {
        "K8",
        "K3",
        "P13",
        "Regional",
        "MD",
        "REG.EXP.",
    }:
        return "MD"
    if train.label == "Intercity" and PORTUGAL.intersection(train.sequence):
        return "internacional a contrastar"
    return "comprobar itinerario"


def inspect_days(trains):
    """Posibles trenes de doble numeración, incluidos los que solo tienen dos paradas."""
    same = defaultdict(set)
    for t in trains:
        when = tuple((c.stop, c.arrival, c.departure) for c in t.calls)
        for d in t.dates:
            same[t.operator, d, when].add(t.number)
    duplicates = Counter()
    for (op, _day, calls), numbers in same.items():
        if len(numbers) > 1:
            duplicates[op, calls[0][0], calls[-1][0], " ".join(sorted(numbers))] += 1
    return duplicates
