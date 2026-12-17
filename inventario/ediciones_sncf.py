"""Compara las circulaciones completas de dos recortes independientes de SNCF."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from horarios import ROOT, read_trains
from red import checked_path


def expand(path: Path):
    trains, stops, problems = read_trains("sncf", path)
    if problems:
        raise ValueError(f"Incidencias de origen en {path}: {problems}")
    services = {}
    for train in trains:
        for day in train.dates:
            key = (day, train.number)
            if key in services:
                raise ValueError(f"Más de una circulación con la misma clave {key}")
            services[key] = train.label, train.route, train.calls
    return services, stops


def compare(older, newer):
    first, last = [], []
    for trains in (older, newer):
        first.append(min(k[0] for k in trains))
        last.append(max(k[0] for k in trains))
    start, end = max(first), min(last)
    if end < start:
        raise ValueError("Los periodos no se solapan")
    report = {}
    for name, keys in (
        ("altas", newer.keys() - older.keys()),
        ("bajas", older.keys() - newer.keys()),
        ("cambios", {k for k in newer.keys() & older.keys() if newer[k] != older[k]}),
    ):
        report[name] = dict(sorted(Counter(k[0].isoformat() for k in keys).items()))
    report["desde"] = start.isoformat()
    report["hasta"] = end.isoformat()
    report["coincidencias"] = sum(1 for k in newer.keys() & older.keys() if newer[k] == older[k])
    return report


def audit(key, base=ROOT, previous="sncf-20261216"):
    sources = json.loads((base / "fuentes.json").read_text())
    old, stops = expand(checked_path(sources, previous, base))
    new, next_stops = expand(checked_path(sources, key, base))
    return {
        "consulta": sources[key]["consulta"],
        "original_sha256": sources[key]["original_sha256"],
        "fuente": key,
        "mismas_paradas": stops == next_stops,
        "trenes_día_antes": len(old),
        "trenes_día_después": len(new),
        **compare(old, new),
    }


if __name__ == "__main__":
    from argparse import ArgumentParser

    cli = ArgumentParser(description=__doc__)
    cli.add_argument("edición")
    cli.add_argument("--anterior", default="sncf-20261216")
    args = cli.parse_args()
    print(json.dumps(audit(args.edición, previous=args.anterior), indent=2, ensure_ascii=False))
