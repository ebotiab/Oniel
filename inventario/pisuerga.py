"""Contrasta en el horario de Renfe las plazas de Media Distancia en trenes de larga distancia."""

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from horarios import Call, Train, combine, inputs
from programa import INITIAL_DATE

NUMEROS = frozenset("37167 37267 37086 37186 37088 37179 37072 37193 37631 37632".split())


def same(places: tuple[Call, ...], line: tuple[Call, ...]) -> bool:
    """En las cabeceras cuentan la salida en origen y la llegada al destino."""
    n = len(places)
    return n >= 2 and any(
        p[0].stop == places[0].stop
        and p[0].departure == places[0].departure
        and p[-1].stop == places[-1].stop
        and p[-1].arrival == places[-1].arrival
        and all(
            (a.stop, a.arrival, a.departure) == (b.stop, b.arrival, b.departure)
            for a, b in zip(p[1:-1], places[1:-1], strict=True)
        )
        for i in range(len(line) - n + 1)
        for p in (line[i : i + n],)
    )


def compare(trains: list[Train], start: date = INITIAL_DATE):
    long = defaultdict(list)
    for t in trains:
        if t.source == "renfe" and t.number.startswith("0"):
            for day in t.dates:
                for k in set(t.sequence):
                    long[day, k].append(t)
    rows = []
    for t in trains:
        if t.source != "renfe" or t.number not in NUMEROS:
            continue
        for day in t.dates:
            if day < start:
                continue
            options = tuple(
                sorted(q.number for q in long[day, t.sequence[0]] if same(t.calls, q.calls))
            )
            rows.append((t.number, day, t.sequence, options))
    return sorted(rows)


def save(downloads: Path, out: Path):
    trains, _, alerts = dict(inputs(downloads=downloads))["renfe"]
    goods = combine(trains, alerts)
    rows = compare(goods)
    pairs = Counter()
    for r, _, _, options in rows:
        pairs[r, options] += 1
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_ALL)
        writer.writerow(("servicio", "fecha", "paradas", "números_coincidentes"))
        for r, day, seq, options in rows:
            writer.writerow((r, day, " ".join(seq), " ".join(options)))
    for (r, others), count in sorted(pairs.items()):
        print(r, ",".join(others), count)
    print("Fechas con oferta por número", len(rows))
    absent = NUMEROS - {r for r, _, _, _ in rows}
    duplicates = [k for k, v in Counter((r, d) for r, d, _, _ in rows).items() if v > 1]
    if absent or duplicates or any(not v for _, _, _, v in rows):
        raise ValueError(
            f"Revisar días sin correspondencia, ausencias {sorted(absent)} o fechas repetidas {duplicates}"
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--originales", type=Path, required=True)
    cli.add_argument("--salida", type=Path, required=True)
    args = cli.parse_args()
    save(args.originales, args.salida)
