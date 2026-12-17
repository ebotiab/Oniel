"""Cambios comerciales de Renfe por número y día, sin depender de los id internos."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from horarios import read_trains


def expand(trains):
    services = defaultdict(Counter)
    for train in trains:
        if not train.number:
            raise ValueError(f"Falta número de tren en {train.trip}")
        for day in train.dates:
            # Algunos números tienen varios fragmentos. Importan su multiplicidad,
            # el orden de las paradas y cada permiso, incluso con la misma hora.
            services[day, train.number][train.label, train.calls] += 1
    return dict(services)


def compare(old, new, start: date):
    changes = defaultdict(Counter)
    numbers = defaultdict(Counter)
    earlier = Counter()
    for day, number in sorted(old.keys() | new.keys()):
        key = day, number
        if old.get(key) == new.get(key):
            continue
        reason = "alta" if key not in old else "baja" if key not in new else "cambio"
        if day < start:
            earlier[reason] += 1
            continue
        changes[day.isoformat()][reason] += 1
        numbers[number][reason] += 1
    return {
        "desde": start.isoformat(),
        "fechas": len(changes),
        "números": len(numbers),
        "diferencias": sum(changes.values(), Counter()),
        "anteriores_al_corte": earlier,
        "por_fecha": dict(changes),
        "por_número": dict(numbers),
    }


def audit(previous: Path, current: Path, start: date):
    files = []
    runs = []
    for path in (previous, current):
        trains, stops, problems = read_trains("renfe", path)
        if problems:
            raise ValueError(f"Revisar {path.name} antes de comparar: {problems}")
        entries = expand(trains)
        if not entries:
            raise ValueError(f"Horario sin viajes en {path.name}")
        runs.append(entries)
        files.append(
            {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "variantes": len(trains),
                "paradas_declaradas": len(stops),
                "números_día": len(entries),
                "primera_fecha": min(entries)[0].isoformat(),
                "última_fecha": max(entries)[0].isoformat(),
            }
        )
    return {"ediciones": files, **compare(*runs, start)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("anterior", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--desde", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    print(json.dumps(audit(args.anterior, args.actual, args.desde), ensure_ascii=False, indent=2))
