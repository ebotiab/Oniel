"""Calendarios esperados y anomalías conocidas de los servicios del inventario."""

from __future__ import annotations

import hashlib
import itertools
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

from horarios import Train, category, combine, inputs, national, station_code
from red import rail_codes

INITIAL_DATE = date(2026, 12, 16)
# 15 y 16 son laborables. La misma salida de las 06:45 y de las 08:10
# tiene una combinación diferente en fin de semana (plan de 3 de diciembre).
BUS = frozenset(
    "35801 35805 35809 35811 35812 35813 35814 35820 35826 35828 35833 35834 35865 35875".split()
)
TRANSFER = frozenset("35816 35817 35822 35824 35825 35832 35835 35845 17041 18170".split())
PAT_DAYS = frozenset((date(2026, 12, 15), date(2026, 12, 16)))


CASTELLDEFELS = frozenset(date(2026, 12, i) for i in range(15, 22))
DIVERTED = frozenset("15032 15035 17050 17056 17501 17505 18093 18096".split())
# No se deduce el tipo de tren del nombre del fichero ni de una estación.
# El inventario guarda las claves de identificación, sin el horario de Cercanías.
LOCAL = {
    ("65411", "71500"): ("RT2", {str(i) for i in range(15210, 15226)}),
    ("78400", "78500"): (
        "RL3/RL4",
        set("15609 15610 15613 15621 15630 15632 15633 15634 15635 15636 15638".split()),
    ),
    ("78400", "78600"): (
        "RL4",
        set(
            "15620 15622 15623 15624 15625 15626 15627 15628 15629 15631 15632 15633 15634 15635".split()
        ),
    ),
}


def commuter(number, seq):
    if len(seq) < 2:
        return None
    pair = tuple(sorted((seq[0], seq[-1])))
    decision = LOCAL.get(pair)
    if decision and number in decision[1]:
        return decision[0]
    return None


def periods(train):
    """Separa el calendario al cambiar el servicio sin crear días nuevos."""
    if train.source == "renfe" and "71600" in train.sequence and "79400" in train.sequence:
        for days in (train.dates & CASTELLDEFELS, train.dates - CASTELLDEFELS):
            if days:
                yield replace(train, dates=days)
        return
    yield train


def without_end(seq, transfer, endpoint):
    if seq[0] == endpoint:
        return seq[seq.index(transfer) :]
    if seq[-1] == endpoint:
        return seq[: seq.index(transfer) + 1]
    raise ValueError(f"No se reconoce el extremo del transbordo en {transfer}")


def time_fingerprint(calls):
    """Incluye permisos y segundos sin publicar una segunda copia del horario."""
    import json

    payload = json.dumps(calls, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def schedule(train, stations, sequence):
    subset = []
    for c in train.calls:
        code = station_code(train.source, c.stop, stations)
        labels = rail_codes((code,))
        if (c.alighting or c.boarding) and labels and labels[0] in sequence:
            subset.append((labels[0], c.arrival, c.departure, c.boarding, c.alighting))
    if tuple(x[0] for x in subset) != sequence:
        # La frontera no es una parada comercial. Algunas prolongaciones proceden
        # de un segundo cuadro que habrá que comprobar por separado.
        return None
    return time_fingerprint(subset)


@dataclass
class Pattern:
    operator: str
    group: str
    sequence: tuple[str, ...]
    labels: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    schedules: dict[tuple[str, str, str], set[date]] = field(
        default_factory=lambda: defaultdict(set)
    )
    notices: set[str] = field(default_factory=set)
    trains: dict[str, set[date]] = field(default_factory=lambda: defaultdict(set))
    days: dict[str, set[date]] = field(default_factory=lambda: defaultdict(set))

    @property
    def key(self):
        value = "|".join([self.operator, self.group, *self.sequence])
        return self.operator + "-" + hashlib.sha256(value.encode()).hexdigest()[:14]

    @property
    def dates(self):
        return set().union(*self.days.values())

    def add(self, train, notices):
        self.labels.add(train.label)
        self.sources.add(train.source)
        self.days[train.source].update(train.dates)
        self.trains[train.number].update(train.dates)
        self.notices.update(notices)


def rail_portion(train: Train, stops):
    seq = national(train, stops)
    notes = []
    if train.source == "renfe":
        if line := commuter(train.number, seq):
            return (), [f"servicio de Cercanías contrastado {line}"]
        if "73100" in seq and "78400" in seq:
            seq = without_end(seq, "73100", "78400")
            notes.append("R13/R14 en tren hasta La Plana-Picamoixons, lanzadera independiente")
        if "71600" in seq and "79400" in seq and train.dates and train.dates <= CASTELLDEFELS:
            if train.number in DIVERTED:
                seq = tuple(n for n in seq if n != "71700")
                notes.append("desvío por Vilafranca del Penedès del 15 al 21 de diciembre")
            elif train.number in {"18084", "18189"}:
                return (), ["prolongación de los regionales de Vinaròs incluida en 18054/18055"]
            else:
                seq = without_end(seq, "71600", "79400")
                notes.append("Castelldefels, autobús y enlace de Cercanías después de Sant Vicenç")
                if train.number in {"18054", "18055"}:
                    if seq[0] == "65400":
                        seq = ("65312", "65314", *seq)
                    elif seq[-1] == "65400":
                        seq = (*seq, "65314", "65312")
                    else:
                        raise ValueError("Revisar el paso por Tortosa")
                    notes.append("Vinaròs y Ulldecona según el cuadro R16 de las obras")
        if train.label == "Regional":
            if train.number in {"17307"} or {"84101", "84103", "82100"}.intersection(seq):
                return (), ["Soria–Madrid por carretera"]
            if {"67200", "67011", "67017", "67020", "67013"}.intersection(seq):
                return (), ["Zaragoza–Teruel–Sagunt por carretera"]
            if {"70300", "70302", "70403", "70500", "70600", "70700"}.intersection(seq):
                return (), ["autobús del Jalón o enlace en Cercanías"]
        if train.number == "35800" and train.dates <= PAT_DAYS and seq == ("37200", "37300"):
            return (), ["autobús de las 07:15 desde Ciudad Real"]
        if "05778" in seq:
            notes.append("acceso de León sin tren hasta La Asunción")
        if (
            train.dates
            and train.dates.issubset(PAT_DAYS)
            and {"18000", "37200", "37300"}.issubset(seq)
        ):
            if train.number in BUS:
                return (), ["solo carretera en el plan de refuerzo"]
            if train.number in TRANSFER:
                seq = tuple(n for n in seq if n != "37300")
                notes.append("sin tren Ciudad Real–Puertollano en el plan de refuerzo")
                if train.number == "35824":
                    notes.append("las horas de llegada difieren del plan publicado")
        if train.number in {"88146", "88418"} and set(train.sequence) == {
            "61200",
            "06006",
            "07004",
        }:
            return (), ["solo carretera Murcia–Lorca–Águilas"]
        if train.number in {"01460", "01463"} and "06006" in seq:
            # La rama de Cartagena ya incluye el tramo común desde Murcia.
            return (), ["rama sustitutiva de Lorca ya cubierta desde Murcia"]
        if train.number in {"17902", "17907"} and "40100" in seq:
            if "51003" not in {seq[0], seq[-1]}:
                raise ValueError(f"{train.number}: revisar el extremo de Sevilla")
            seq = tuple(code for code in seq if code != "51003")
            notes.append("carretera entre Zafra y Sevilla")
        if train.number in {"35807", "35902"} and "40100" in seq:
            return (), ["enlace por carretera y Cercanías del mismo tren Madrid–Zafra"]
        if {"22402", "22308"}.issubset(train.sequence):
            return (), ["Celta suspendido en España, autobús Vigo–Valença"]
        if train.number in {"12607", "12608", "12614", "12623"} and "22308" in seq:
            if "22200" not in seq:
                raise ValueError(f"{train.number}: revisar enlace con el autobús")
            seq = tuple(n for n in seq if n not in {"22308", "22300", "22201"})
            notes.append("autobús Vigo–Guillarei, solo se cuenta el tren desde Guillarei")
        if train.number in {"00530", "00533"}:
            notes.append("contrastar el extremo de Irún con el aviso de septiembre")
    if train.source == "rodalies":
        if "73100" in seq and "78400" in seq:
            notes.append("contradice el corte por obras de Les Borges el 24/12 o desde el 01/01")
        if train.number in {"33552", "33577"} and train.dates <= CASTELLDEFELS:
            notes.append("fragmento de un servicio desviado por Vilafranca")
    seq = rail_codes(seq)
    if len(set(seq)) != len(seq):
        notes.append("dependencia repetida en la secuencia")
    return seq, notes


def check_zafra(grouped: list[Train]):
    """Las conexiones a Sevilla deben usar el mismo tren Madrid–Zafra en todo el calendario."""
    numbers = {"35807": "17907", "35902": "17902"}

    def rail(t):
        k = t.sequence.index("40100")
        return t.calls[k:] if t.number.endswith("07") else t.calls[: k + 1]

    simple = {
        (t.number, day): rail(t)
        for t in grouped
        if t.number in numbers.values() and "40100" in t.sequence
        for day in t.dates
    }
    for t in grouped:
        if t.number in numbers and "40100" in t.sequence:
            for day in t.dates:
                if simple.get((numbers[t.number], day)) != rail(t):
                    raise ValueError(f"{t.number} {day}: revisar el enlace en Zafra")


def patterns(downloads: Path | None = None):
    catalogue = {}
    audit = {}
    index = defaultdict(set)
    collisions = defaultdict(set)
    for source, (raw, stations, issues) in inputs(downloads=downloads):
        grouped = combine(raw, issues)
        if source == "renfe":
            check_zafra(grouped)
        days = set()
        numbers = set()
        for train in itertools.chain.from_iterable(map(periods, grouped)):
            seq, notes = rail_portion(train, stations)
            if not seq:
                for note in notes:
                    issues[note] += len(train.dates)
                continue
            if len(seq) < 2:
                issues["menos de dos puntos del ámbito"] += 1
                continue
            tag = category(train)
            if tag in {"comprobar itinerario", "internacional a contrastar"}:
                tag = "IC"
            key = (train.operator, tag, seq)
            p = catalogue.setdefault(key, Pattern(*key))
            p.add(train, notes)
            signature = schedule(train, stations, seq)
            if signature:
                p.schedules[train.source, train.number, signature].update(train.dates)
            days.update(train.dates)
            numbers.add(train.number)
            for day in train.dates:
                index[train.operator, train.number, day].add(p.key)
                stop_times = tuple((c.stop, c.arrival, c.departure) for c in train.calls)
                collisions[train.operator, day, stop_times].add(train.number)
        audit[source] = dict(
            viajes_leídos=len(raw),
            variantes_agrupadas=len(grouped),
            números=len(numbers),
            días_con_servicio=len(days),
            inicio=min(days).isoformat(),
            fin=max(days).isoformat(),
            incidencias=dict(issues),
        )
    add_raiano(catalogue, audit)
    duplicate = Counter()
    for (op, num, _), ids in sorted(index.items()):
        if len(ids) > 1:
            duplicate[op, num, "varios patrones para un número y día", " ".join(sorted(ids))] += 1
    for (op, _, calls), numbers in sorted(collisions.items()):
        if len(numbers) > 1:
            duplicate[
                op,
                " ".join(sorted(numbers)),
                "mismas horas y paradas con varios números",
                f"{calls[0][0]}–{calls[-1][0]}",
            ] += 1
    return sorted(catalogue.values(), key=lambda p: p.key), audit, duplicate


def add_raiano(catalogue, audit):
    """Cuatro trenes de CP. Hechos del cuadro oficial y del calendario, sin redistribuir horarios.

    El fichero de CP indica la terminal en la ruta y omite la parada española. La
    salida y llegada se comprueban en el cuadro de la Linha do Leste del 13/12.
    """
    first = date(2026, 12, 13)
    last = date(2027, 12, 11)
    daily = {first + timedelta(days=i) for i in range((last - first).days + 1)}
    for seq, numbers in (
        (("37610", "37606"), ("481", "485")),
        (("37606", "37610"), ("482", "486")),
    ):
        p = Pattern("cp", "MD", seq)
        p.sources.add("cp")
        p.labels.add("Regional Raiano")
        p.notices.add("La parada española consta en el PDF y falta en el GTFS de CP")
        p.days["cp"].update(daily)
        for n in numbers:
            p.trains[n].update(daily)
        catalogue[p.operator, p.group, p.sequence] = p
    audit["cp"] = dict(
        viajes_leídos=4,
        variantes_agrupadas=4,
        números=4,
        días_con_servicio=len(daily),
        inicio=first.isoformat(),
        fin=last.isoformat(),
        incidencias={"Badajoz ausente de stop_times": 4},
    )


def dates_as_ranges(days):
    result = []
    for _, group in itertools.groupby(
        enumerate(sorted(days)), key=lambda pair: pair[1].toordinal() - pair[0]
    ):
        dates = [d for _, d in group]
        result.append(
            dates[0].isoformat()
            if len(dates) == 1
            else f"{dates[0].isoformat()}/{dates[-1].isoformat()}"
        )
    return " ".join(result)
