"""Desglose previo de las paradas, inversiones y enlaces que requieren revisión manual."""

from __future__ import annotations

import csv
from collections import defaultdict
from itertools import pairwise

from control import dump, official_key, table


def boundaries(axis, users, expected):
    """Retener los pasos sin parada y las salidas por los dos lados de una misma estación."""
    positions = set(axis.stations)
    calls = defaultdict(set)
    exits = defaultdict(set)
    turns = defaultdict(set)
    without = set()
    ends = {step.part.key: (step.part.a, step.part.b) for step in axis.steps}
    for key in sorted(users):
        service = expected[key]
        sequence = [official_key(x) for x in service["paradas"]]
        for station in set(sequence) & positions:
            calls[station].add(key)
        if not positions.intersection(sequence):
            without.add(key)
        for a, b in pairwise(sequence):
            if a in positions and b not in positions:
                exits[a, b].add(key)
            if b in positions and a not in positions:
                exits[b, a].add(key)
        # No borrar el tramo ajeno entre dos pasos porque puede haber un
        # recorrido entero por otra línea antes de que el tren vuelva.
        for (one, direction), (two, other) in pairwise(service["tramos"]):
            if one in ends and one == two and direction == -other:
                turns[ends[one][1 if direction == 1 else 0]].add(key)
    return calls, exits, turns, without


def dossiers(survey, output, axes, pending, tested, model, expected):
    """La correspondencia solo se toma del cotejo. No se asigna un código por cercanía."""
    with survey.with_name("estaciones.tsv").open(encoding="utf-8", newline="") as f:
        matched = {
            r["código"]: r["identificadores_oniel"] for r in csv.DictReader(f, delimiter="\t")
        }
    nodes = []
    neighbors = []
    nonstops = []
    templates = {}
    for code in sorted(pending):
        axis = axes[code]
        result, _, users = tested[code]
        calls, exits, turns, without = boundaries(axis, users, expected)
        for i, k in enumerate(axis.stations):
            nodes.append(
                (
                    code,
                    i,
                    k,
                    model.names.get(k, ""),
                    matched.get(k, ""),
                    len(calls[k]),
                    " ".join(sorted(turns[k])),
                    axis.steps[i - 1].part.key if i else "",
                    axis.steps[i].part.key if i < len(axis.steps) else "",
                )
            )
        for (inside, outside), ks in sorted(exits.items()):
            neighbors.append(
                (code, inside, outside, matched.get(outside, ""), " ".join(sorted(ks)))
            )
        for k in sorted(without):
            svc = expected[k]
            nonstops.append((code, k, svc["operador"], " ".join(svc["paradas"])))
        if "lector" in result and not result["tramos_con_iguales_extremos"]:
            data = result["lector"]
            templates[code] = {
                "source_id": "adif-tramos-v68",
                "adif_sections": data["secciones"],
                "from": data["desde"],
                "to": data["hasta"],
                "trim": True,
            }
    table(
        output,
        "nodos",
        "eje orden código dependencia identificadores_oniel patrones_con_parada inversiones desde hasta",
        nodes,
    )
    table(output, "salidas", "eje dentro fuera identificadores_oniel patrones", neighbors)
    table(output, "sin-parada", "eje patrón operador secuencia", nonstops)
    dump(output, "partes", templates)
    return {
        "nodos_por_revisar": len(nodes),
        "pares_de_paradas_de_enlace": len(neighbors),
        "pasos_sin_parada_por_eje": len(nonstops),
        "partes_sin_paralelas": len(templates),
    }
