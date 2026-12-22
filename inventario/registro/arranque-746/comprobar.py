"""Contrasta las 38 secciones de la prueba de compatibilidad por fecha de servicio."""

import csv
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.request import urlopen


def check(get):
    with Path(__file__).with_name("recuentos.tsv").open(encoding="utf-8") as fh:
        reader = csv.reader(fh, delimiter="\t")
        first, *dates = next(reader)
        if first != "tramo" or dates != [
            (date(2026, 12, 19) + timedelta(days=n)).isoformat() for n in range(37)
        ]:
            raise ValueError("Revisar el periodo del contraste")
        lines = defaultdict(dict)
        for key, *values in reader:
            items = lines[key.split(":")[0]]
            if key in items or len(values) != len(dates):
                raise ValueError(key)
            items[key] = list(map(int, values))
    queries = passes = 0
    for line, segments in lines.items():
        for offset, day in enumerate(dates):
            data = get(f"lines/{line}?date={day}")
            if data["date"] != day:
                raise ValueError(f"{line} sin datos de {day}")
            keys = {s["id"] for s in data["segments"]}
            for segment, expected in segments.items():
                actual = data["counts"].get(segment, 0)
                if segment not in keys or actual != expected[offset]:
                    raise ValueError(
                        f"{day} {segment} esperaba {expected[offset]}, recibí {actual}"
                    )
                queries += 1
                passes += actual
    if (queries, passes) != (1406, 43140):
        raise ValueError((queries, passes))
    print(f"{queries} recuentos y {passes} pasos comprobados")


if __name__ == "__main__":
    [base] = sys.argv[1:]

    def request(path):
        with urlopen(f"{base.rstrip('/')}/api/{path}", timeout=60) as response:
            return json.load(response)

    check(request)
