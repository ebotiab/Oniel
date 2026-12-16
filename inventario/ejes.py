"""Itinerarios independientes. Los pasos se expresan como dependencia, línea, dependencia."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import cached_property

import networkx as nx

from horarios import ROOT
from red import Network, Part


@dataclass(frozen=True)
class Leg:
    origin: str
    destination: str
    part: Part

    def reverse(self):
        return Leg(self.destination, self.origin, self.part)


@dataclass(frozen=True)
class Axis:
    key: str
    scope: str
    name: str
    steps: tuple[Leg, ...]
    evidence: str

    @cached_property
    def stations(self):
        return (self.steps[0].origin, *(s.destination for s in self.steps))

    @property
    def length(self):
        return sum(s.part.length for s in self.steps)

    def cut(self, a, b):
        i, j = self.stations.index(a), self.stations.index(b)
        if i == j:
            raise ValueError(f"Tramo vacío de {self.key} en {a}")
        if i > j:
            return tuple(s.reverse() for s in reversed(self.steps[j:i]))
        return self.steps[i:j]


def path(model: Network, origin, line, destination):
    """Una secuencia solo es admisible cuando identifica un único camino posible."""
    options = nx.MultiGraph()
    for part in model.parts.values():
        if part.section.line == line:
            options.add_edge(part.a, part.b, key=part.key)
    if origin not in options or destination not in options or origin == destination:
        raise ValueError(f"Extremos desconocidos o coincidentes en {origin} {line} {destination}")
    paths = nx.all_simple_edge_paths(options, origin, destination)
    unique = next(paths, None)
    if not unique or next(paths, None) is not None:
        raise ValueError(f"Tramo ambiguo o discontinuo {origin} {line} {destination}")
    return tuple(Leg(a, b, model.parts[k]) for a, b, k in unique)


def axis(model, row):
    sequence = row["secuencia"].split()
    if len(sequence) < 3 or len(sequence) % 2 == 0:
        raise ValueError(f"Secuencia inválida en {row['id']}")
    steps = []
    for i in range(0, len(sequence) - 1, 2):
        steps.extend(path(model, *sequence[i : i + 3]))
    members = [s.part.key for s in steps]
    if len(set(members)) != len(members):
        raise ValueError(f"Eje que vuelve sobre sí mismo {row['id']}")
    return Axis(row["id"], row["ámbito"], row["corredor"], tuple(steps), row["contraste"])


def read_table(name, base=ROOT):
    with (base / "criterios" / f"{name}.tsv").open(encoding="utf-8", newline="") as file:
        yield from csv.DictReader(file, delimiter="\t")


def corridors(model, base=ROOT):
    result = {}
    for row in read_table("ejes", base):
        entry = axis(model, row)
        if entry.key in result:
            raise ValueError(f"Eje repetido {entry.key}")
        result[entry.key] = entry
    return result
