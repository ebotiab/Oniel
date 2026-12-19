"""Resuelve las reglas declaradas, sin deducir ningún paso por cercanía o por velocidad."""

from __future__ import annotations

import itertools
from collections import defaultdict
from dataclasses import dataclass

from ejes import Leg, read_table
from horarios import ROOT


def bypass(steps, axes, calls):
    """En las directas del Ebro se sustituye el ramal solo al atravesarlo entero."""
    steps = list(steps)
    for station, key in (("04040", "050-z"), ("78400", "050-l")):
        if station in calls:
            continue
        direct = axes[key]
        start, end = direct.stations[0], direct.stations[-1]
        nodes = [steps[0].origin, *(s.destination for s in steps)]
        if station not in nodes or start not in nodes or end not in nodes:
            continue
        i, j = sorted((nodes.index(start), nodes.index(end)))
        if not i < nodes.index(station) < j:
            continue
        steps[i:j] = direct.cut(nodes[i], nodes[j])
    return tuple(steps)


def ordered(stops, nodes):
    cursor = iter(nodes)
    return all(s in cursor for s in stops)


@dataclass(frozen=True)
class Rule:
    kind: str
    a: str
    b: str
    condition: str
    axes: str

    def applies(self, stops):
        if self.condition == "-":
            return True
        conditions = self.condition.split("&")
        if any(c[:1] not in ("+", "-") or len(c) < 2 for c in conditions):
            raise ValueError(f"Condición desconocida {self.condition}")
        return all((c[1:] in stops) == c.startswith("+") for c in conditions)

    def travel(self, axes, stops):
        labels = self.axes.split()
        if len(labels) % 2 != 1:
            raise ValueError(f"Se necesita un eje entre dos enlaces en {self.axes}")
        seq = [self.a, *labels, self.b]
        steps: list[Leg] = []
        for i in range(0, len(seq) - 1, 2):
            start, name, end = seq[i : i + 3]
            steps.extend(axes[name].cut(start, end))
        if "050-sur" in labels:
            steps = bypass(steps, axes, stops)
        if stops[0] == self.b:
            steps = [s.reverse() for s in reversed(steps)]
        if any(a.destination != b.origin for a, b in itertools.pairwise(steps)):
            raise ValueError(f"Discontinuidad en {self.axes}")
        if not ordered(stops, [steps[0].origin, *(s.destination for s in steps)]):
            return ()
        return tuple(steps)


def read_rules(base=ROOT):
    data = defaultdict(list)
    for r in read_table("itinerarios", base):
        entry = Rule(r["grupo"], r["de"], r["a"], r["condición"], r["ejes"])
        k = (entry.kind, *sorted((entry.a, entry.b)))
        if any(other.condition == entry.condition for other in data[k]):
            raise ValueError(f"Regla duplicada {k}")
        data[k].append(entry)
    return data


def itinerary(axes, reg, group, calls, operator, via=""):
    if via == "Vilafranca":
        # Hasta contrastar los empalmes de #365, no asignar el recorrido de la costa.
        return (), "sin asignar"
    if via == "080" and group == "MD" and operator == "renfe":
        group = "MD-080"
    elif via in ("Valladolid–Burgos por contrastar", "Montijo por contrastar"):
        return (), "sin asignar"
    elif via:
        raise ValueError(f"Itinerario desconocido por {via}")
    # La vía normal hasta Portbou no es la de ancho ibérico hasta C7931.
    if (
        group == "MD"
        and calls
        and (
            (operator == "sncf" and "C7931" in calls)
            or (operator != "sncf" and "SNCF-portbou" in calls)
        )
    ):
        return (), "ancho incompatible en Portbou"
    key = (group, *sorted((calls[0], calls[-1])))
    alternatives = [r for r in reg.get(key, []) if r.applies(calls)]
    if not alternatives:
        return (), "sin asignar"
    if len(alternatives) != 1:
        return (), "reglas incompatibles"
    route = alternatives[0].travel(axes, calls)
    if not route:
        return (), "paradas fuera de orden o del trazado"
    return route, "asignado"
