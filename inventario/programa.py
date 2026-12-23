"""Calendarios esperados y anomalías conocidas de los servicios del inventario."""

from __future__ import annotations

import hashlib
import itertools
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from alcoi import contrastar as contrastar_alcoi
from algeciras import contrastar as contrastar_algeciras
from cartagena import contrastar as contrastar_cartagena
from castelldefels import ajustar, descontar
from el_chorro import C2
from el_chorro import contrastar as contrastar_chorro
from guadalquivir import contrastar as contrastar_jaen
from horarios import Train, category, combine, inputs, national, station_code
from huercal import contrastar as contrastar_huercal
from navidad_r11 import locales_r11, navidad_r11
from navidad_r16 import navidad
from ordinario import cotejar, resto
from r11 import comparar as comparar_r11
from r16 import DESVIOS, corregir, regional
from raiano import expected as raiano_expected
from raiano import facts as raiano_facts
from red import rail_codes
from valls import recorrido_en_tren, separar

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
    ("54403", "54413"): ("C2 de Málaga", set(C2)),
    ("05139", "21010"): ("C1 de Ferrol", {"71800"}),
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


def es_rl3_1917(train: Train) -> bool:
    return oferta_rl3_1917(
        train.number,
        train.sequence,
        tuple(c.departure if i < 8 else c.arrival for i, c in enumerate(train.calls)),
    )


def oferta_rl3_1917(number, seq, times):
    """El cuadro de Generalitat lo rotula como RL3 33541. Exigir la secuencia y las nueve horas."""
    return (
        number == "15639"
        and tuple(seq) == tuple("78500 78408 78407 78406 78405 78404 78403 78402 78400".split())
        and tuple(times)
        == tuple(m * 60 for m in (1157, 1167, 1171, 1176, 1180, 1184, 1189, 1197, 1208))
    )


def commuter(number, seq):
    if len(seq) < 2:
        return None
    pair = tuple(sorted((seq[0], seq[-1])))
    decision = LOCAL.get(pair)
    if decision and number in decision[1]:
        return decision[0]
    return None


# Correspondencias comprobadas el 16/12. Se vuelven a verificar para cada fecha.
# No se deduce la equivalencia por un prefijo o por los extremos de la línea.
SUBSETS = {
    "30555": "15655",  # Tardienta – Villanueva
    "30508": "15032",
    "30532": "15032",
    "30535": "15035",
    "30537": "15035",
    "33552": "15032",  # desvío de Caspe
    "33577": "15035",
}


def same_section(short: Train, long: Train) -> bool:
    """Contrasta las horas útiles incluso en los extremos de un fragmento."""
    n = len(short.calls)
    if n < 2 or n >= len(long.calls):
        return False
    for i in range(len(long.calls) - n + 1):
        segment = long.calls[i : i + n]
        if all(
            a.stop == b.stop
            and (j == 0 or a.arrival == b.arrival)
            and (j == n - 1 or a.departure == b.departure)
            for j, (a, b) in enumerate(zip(short.calls, segment, strict=True))
        ):
            return True
    return False


def regional_sections(trains, reference, issues):
    """Comprueba el solape con el horario nacional antes de descontar un fragmento."""
    index = defaultdict(list)
    for service in reference:
        if service.number in SUBSETS.values():
            for day in service.dates:
                index[service.number, day].append(service)
    for train in trains:
        number = SUBSETS.get(train.number)
        if number is not None:
            for day in train.dates:
                matches = [t for t in index[number, day] if same_section(train, t)]
                if len(matches) != 1:
                    raise ValueError(f"{day}: revisar el tramo regional {train.number} y {number}")
            issues[f"fragmento {train.number} de {number} con horarios coincidentes"] += len(
                train.dates
            )
            continue
        if train.label == "R11" and train.sequence[-3:] == ("79315", "79316", "79315"):
            # Portbou – Cerbère – Portbou. El regreso se conserva con el identificador de
            # la fuente hasta resolver las diferencias comerciales del cuadro impreso.
            if not (train.calls[-2].boarding and train.calls[-1].alighting):
                raise ValueError(f"{train.number}: revisar el permiso de regreso a Portbou")
            issues["R11 con regreso de Cerbère a Portbou"] += len(train.dates)
            yield replace(train, calls=train.calls[:-1])
            yield replace(train, calls=train.calls[-2:])
            continue
        yield train


def avant_puertollano(train):
    return train.label == "AVANT" and train.sequence in (
        ("60000", "37200", "37300"),
        ("37300", "37200", "60000"),
    )


def periods(train):
    """Separa el calendario al cambiar el servicio sin crear días nuevos."""
    if train.source == "renfe" and avant_puertollano(train):
        for days in (train.dates & PAT_DAYS, train.dates - PAT_DAYS):
            if days:
                yield replace(train, dates=days)
        return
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
        if "LFP-frontera" in sequence and code in {"87374", "FR-87784009"}:
            # La huella horaria incluye la parada contigua de Perpiñán. La frontera
            # solo sirve de extremo del patrón español y nunca adquiere una hora.
            code = "LFP-frontera"
        # La hora cotejada es la de la estación del otro lado, no la del límite.
        if "ETS-Bidasoa" in sequence and code == "ETS-2582":
            code = "ETS-Bidasoa"
        if "SNCF-portbou" in sequence and code == "FR-87785006":
            code = "SNCF-portbou"
        labels = rail_codes((code,))
        if (c.alighting or c.boarding) and labels and labels[0] in sequence:
            subset.append((labels[0], c.arrival, c.departure, c.boarding, c.alighting))
    if tuple(x[0] for x in subset) != sequence:
        # La frontera no es una parada comercial. Algunas prolongaciones proceden
        # de un segundo cuadro que habrá que comprobar por separado.
        return None
    return time_fingerprint(subset)


def technical(train, stations, public):
    """Extremos expresos del horario ferroviario sin subida ni bajada de viajeros."""
    raw = train.calls
    if not raw or all(c.alighting or c.boarding for c in (raw[0], raw[-1])):
        return None
    # Una parada comercial recortada por autobús o frontera no es un paso técnico.
    full = []
    for c in raw:
        code = station_code(train.source, c.stop, stations)
        labels = rail_codes((code,))
        if not labels:
            return None
        full.append((labels[0], c.arrival, c.departure, c.boarding, c.alighting))
    if tuple(r[0] for r in full if r[3] or r[4]) != tuple(public):
        return None
    return tuple(r[0] for r in full), time_fingerprint(full)


@dataclass
class Pattern:
    operator: str
    group: str
    sequence: tuple[str, ...]
    via: str = ""
    labels: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    schedules: dict[tuple[str, str, str], set[date]] = field(
        default_factory=lambda: defaultdict(set)
    )
    movements: dict[tuple[str, str, tuple[str, ...], str], set[date]] = field(
        default_factory=lambda: defaultdict(set)
    )
    notices: set[str] = field(default_factory=set)
    trains: dict[str, set[date]] = field(default_factory=lambda: defaultdict(set))
    days: dict[str, set[date]] = field(default_factory=lambda: defaultdict(set))

    @property
    def key(self):
        value = "|".join([self.operator, self.group, *self.sequence])
        if self.via:
            value += "|" + self.via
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
        if es_rl3_1917(train):
            return (), [
                "servicio de Cercanías contrastado RL3, 15639 en Renfe y 33541 en el cuadro"
            ]
        if line := commuter(train.number, seq):
            return (), [f"servicio de Cercanías contrastado {line}"]
        if "73100" in seq and "78400" in seq:
            seq = without_end(seq, "73100", "78400")
            notes.append("R13/R14 en tren hasta La Plana-Picamoixons, lanzadera independiente")
        if "71600" in seq and "79400" in seq and train.dates and train.dates <= CASTELLDEFELS:
            if train.number in DIVERTED:
                seq = tuple(n for n in seq if n != "71700")
                notes.append("desvío por Vilafranca del Penedès del 15 al 21 de diciembre")
            else:
                seq = without_end(seq, "71600", "79400")
                notes.append("Castelldefels, autobús y enlace de Cercanías después de Sant Vicenç")
        if train.number in {"15770", "15866", "15868"} and date(2026, 12, 24) in train.dates:
            notes.append(
                "R11 de Nochebuena, oferta regional del 23 confirmada en el cuadro de Navidad"
            )
        if train.number == "15738" and date(2026, 12, 24) in train.dates:
            notes.append("R11, el 15738 falta el 24 en el regional. El cuadro lo excluye el 25")
        if train.number == "15862" and date(2026, 12, 24) in train.dates:
            notes.append("R11, el 24 coinciden el cuadro y los dos horarios a las 12:35")
        if train.number in {"15904", "15916", "15918"} and "79316" in train.sequence:
            notes.append("R11 a Cerbère con diferencias en las horas o el último tramo")
        if train.label == "Regional":
            if train.number in {"17307"} or {"84101", "84103", "82100"}.intersection(seq):
                return (), ["Soria–Madrid por carretera"]
            if {"67200", "67011", "67017", "67020", "67013"}.intersection(seq):
                return (), ["Zaragoza–Teruel–Sagunt por carretera"]
            if {"70300", "70302", "70403", "70500", "70600", "70700"}.intersection(seq):
                return (), ["autobús del Jalón o enlace en Cercanías"]
        # El horario ordinario no acredita trenes de Atocha a Puertollano durante el
        # plan. Los refuerzos de Atocha Cercanías a Ciudad Real se comprueban aparte.
        if train.dates and train.dates <= PAT_DAYS and avant_puertollano(train):
            return (), ["Avant ordinarios suspendidos el 15 y el 16 de diciembre"]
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
        if train.number in {"11092", "11093", "11182", "11183"} and "61015" in seq:
            pat = ("60600", "61005", "61012", "61015", "61200", "61303", "61304", "61307")
            if train.number == "11093" and tuple(seq) == pat[4::-1]:
                return (), ["autobús del plan por Archena entre Murcia y Albacete"]
            if tuple(seq) != (pat if train.number in {"11092", "11182"} else pat[::-1]):
                raise ValueError(f"Revisar el recorrido del autobús por Archena {train.number}")
            return (), ["autobús del plan de transporte Albacete–Cartagena por Archena"]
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
            seq = without_end(seq, "73100", "78400")
            notes.append(
                "R13/R14 en tren hasta La Plana, corte de Les Borges aún sin fecha de reapertura"
            )
        if train.number == "15918" and train.sequence[-1] == "79315":
            notes.append("15918 en enero hasta Portbou en un solo horario")
    if train.source == "sncf" and "límite-portbou" in seq:
        if set(seq) != {"79315", "límite-portbou"} or len(seq) != 2:
            raise ValueError("Revisar el acceso de la 677000 a Portbou")
        seq = tuple("SNCF-portbou" if x == "límite-portbou" else x for x in seq)
    seq = rail_codes(seq)
    if len(set(seq)) != len(seq) and not (
        train.source == "renfe"
        and train.number in {"18054", "18055", "18093", "18096"}
        and seq.count("65402") == 2
        and len(seq) - len(set(seq)) == 1
        and seq.index("65402") < seq.index("65400") < len(seq) - 1 - seq[::-1].index("65402")
    ):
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


def paso_burgos(operador, grupo, paradas, numero):
    """Dos itinerarios sin parada entre Valladolid y Burgos en el mismo regional a Miranda."""
    if operador != "renfe" or grupo != "MD":
        return ""
    orden = ("10600", "11014", "11200")
    if tuple(paradas) not in (orden, orden[::-1]):
        return ""
    if numero in {"37631", "37632"}:
        return ""
    if numero in {"37167", "37267", "37086", "37186"}:
        return "080"
    return "Valladolid–Burgos por contrastar"


def patterns(downloads: Path | None = None):
    catalogue = {}
    audit = {}
    index = defaultdict(set)
    collisions = defaultdict(set)
    reference = []
    ficheros = dict(inputs(downloads=downloads))
    for source, (raw, stations, issues) in ficheros.items():
        grouped = contrastar_jaen(raw, issues) if source == "renfe" else combine(raw, issues)
        if source == "renfe":
            grouped = contrastar_algeciras(grouped, issues)
            grouped = list(contrastar_huercal(grouped, issues))
            grouped = list(contrastar_cartagena(grouped, issues))
            grouped = contrastar_alcoi(grouped, issues)
            grouped = contrastar_chorro(grouped, issues)
            check_zafra(grouped)
            grouped = corregir(grouped, ficheros["rodalies"][0], issues)
            grouped = ajustar(grouped, ficheros["rodalies"][0], issues)
            grouped = navidad(grouped, ficheros["rodalies"][0], issues)
            grouped = cotejar(grouped, ficheros["rodalies"][0], issues)
            grouped = list(navidad_r11(grouped, ficheros["rodalies"][0], issues))
            reference = grouped
        elif source == "rodalies":
            grouped = separar(grouped, reference, issues, SUBSETS)
            grouped = list(locales_r11(grouped, reference, issues))
        services = (
            regional_sections(
                comparar_r11(
                    resto(
                        descontar(t for t in grouped if not regional(t) and t.number not in DESVIOS)
                    ),
                    reference,
                    issues,
                ),
                reference,
                issues,
            )
            if source == "rodalies"
            else grouped
        )
        days = set()
        numbers = set()
        for train in itertools.chain.from_iterable(map(periods, services)):
            train = recorrido_en_tren(train, issues)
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
            # El 18093 de obras y otros trenes ordinarios tienen las mismas paradas
            # entre Barcelona y Tortosa, pero siguen dos itinerarios distintos.
            via = "Vilafranca" if any(n.startswith("desvío por Vilafranca") for n in notes) else ""
            via = via or paso_burgos(train.operator, tag, seq, train.number)
            if (
                train.operator == "renfe"
                and tag == "MD"
                and train.number == "17031"
                and tuple(seq) == ("37606", "35400")
            ):
                via = "Montijo por contrastar"
                notes.append(
                    "El 17031 no tiene parada entre Badajoz y Cáceres. Las posiciones de Renfe no acreditan el itinerario entre Montijo y Granja-Las Encinas."
                )
            key = (train.operator, tag, seq, via)
            p = catalogue.setdefault(key, Pattern(*key))
            p.add(train, notes)
            movement = technical(train, stations, seq)
            if movement:
                p.movements[train.source, train.number, *movement].update(train.dates)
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

    CP identifica la frontera o Badajoz en la ruta y omite la parada española. La
    salida y llegada se comprueban en el cuadro de la Linha do Leste del 13/12.
    """
    trains = raiano_expected(raiano_facts())
    all_dates = set()
    for number, (days, calls) in trains.items():
        seq = tuple(s[0] for s in calls)
        key = ("cp", "MD", seq)
        p = catalogue.setdefault(key, Pattern("cp", "MD", seq))
        p.sources.update(("cp", "cp-cuadro"))
        p.labels.add("Regional Raiano")
        if date(2026, 12, 25) not in days:
            p.notices.add(f"Sin confirmar el {number} del 25/12 en el cuadro general de CP")
        p.days["cp"].update(days)
        p.trains[number].update(days)
        p.schedules["cp", number, time_fingerprint(calls)].update(days)
        all_dates.update(days)
    audit["cp"] = dict(
        viajes_leídos=sum(len(dates_as_ranges(d).split()) for d, _ in trains.values()),
        variantes_agrupadas=len(trains),
        trenes_día=sum(len(d) for d, _ in trains.values()),
        números=len(trains),
        días_con_servicio=len(all_dates),
        inicio=min(all_dates).isoformat(),
        fin=max(all_dates).isoformat(),
        incidencias={"Badajoz ausente del GTFS y contrastada en el cuadro de CP": len(trains)},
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
