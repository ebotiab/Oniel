"""Reconoce por viaje las llamadas de tres puntos que solo delimitan tramos."""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from horarios import ROOT, calendars
from recortar import kind, rows

CODES = {"13100": {"C3"}, "10010": {"C7", "C10"}, "10007": {"C7", "C10"}}


def passenger(row):
    return row.get("pickup_type") != "1" or row.get("drop_off_type") != "1"


def verify(source, expected):
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != expected:
        raise ValueError("La edición del horario mixto es distinta. Repetir la revisión.")
    with ZipFile(source) as z:
        dates = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        routes = {r["route_id"]: r for r in rows(z, "routes")}
        trips = {t["trip_id"]: t for t in rows(z, "trips")}
        calls = defaultdict(Counter)
        days = defaultdict(set)
        for row in rows(z, "stop_times"):
            code = row["stop_id"]
            if code not in CODES or not passenger(row):
                continue
            trip = trips[row["trip_id"]]
            route = routes[trip["route_id"]]
            name = route["route_short_name"]
            if (
                kind("rodalies", name, route["route_type"]) != "cercanías"
                or name not in CODES[code]
            ):
                raise ValueError(f"Revisar servicio de la línea {name} en {code}")
            calendar = dates[trip["service_id"]]
            days[code].update(calendar)
            calls[code][name] += len(calendar)
    result = {}
    for code, names in CODES.items():
        if not days[code] or names != {k for k, v in calls[code].items() if v}:
            raise ValueError(f"Faltan servicios de referencia en {code}")
        result[code] = dict(
            desde=min(days[code]).isoformat(),
            hasta=max(days[code]).isoformat(),
            días=len(days[code]),
            paradas=dict(sorted(calls[code].items())),
        )
    return {"sha256": digest, "referencias": result}


def check_oniel(root):
    feeds = json.loads((root / "curated/sources.json").read_bytes())["feeds"]
    checked = {}
    for entry in feeds:
        name = entry["file"]
        file = root / name
        with ZipFile(file) as z:
            for row in rows(z, "stop_times"):
                if row["stop_id"] in CODES and passenger(row):
                    raise ValueError(f"Se debe revisar la parada de {row['stop_id']} en {name}")
        checked[name] = hashlib.sha256(file.read_bytes()).hexdigest()
    return checked


if __name__ == "__main__":
    ref = json.loads((ROOT / "fuentes.json").read_bytes())["rodalies"]
    report = verify(Path(sys.argv[1]), ref["original_sha256"])
    report.update(
        autor=ref["autor"],
        licencia=ref["licencia"],
        origen=ref["origen"],
        consulta=ref["consulta"],
        horarios_sin_parada=check_oniel(ROOT.parent / "backend" / "data"),
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
