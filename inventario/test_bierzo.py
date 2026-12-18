"""Equivalencia puntual entre los paneles de Adif y la oferta con número de Renfe."""

import csv
import gzip
import json
import unittest
from datetime import date
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from red import checked_path

ROOT = Path(__file__).resolve().parent


def rows(z, name):
    with z.open(name + ".txt") as h:
        yield from csv.DictReader(line.rstrip() for line in TextIOWrapper(h, encoding="utf-8-sig"))


def en_servicio(z, day):
    weekday = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[
        day.weekday()
    ]
    valid = {
        r["service_id"]
        for r in rows(z, "calendar")
        if date.fromisoformat(r["start_date"]) <= day <= date.fromisoformat(r["end_date"])
        and r[weekday] == "1"
    }
    for r in rows(z, "calendar_dates"):
        if date.fromisoformat(r["date"]) == day:
            if r["exception_type"] == "1":
                valid.add(r["service_id"])
            elif r["exception_type"] == "2":
                valid.discard(r["service_id"])
            else:
                raise ValueError(r)
    return {
        r["trip_id"]: r["trip_short_name"] for r in rows(z, "trips") if r["service_id"] in valid
    }


class Ponferrada(unittest.TestCase):
    def test_el_12606_de_los_paneles_coincide_con_el_12604_de_renfe_el_17(self):
        record = json.loads((ROOT / "criterios/ponferrada-20261217.json").read_text())
        sources = json.loads((ROOT / "fuentes.json").read_text())
        key = next(k for k, r in sources.items() if r["sha256"] == record["sha256_gtfs"])
        self.assertEqual(record["adif"], "12606")
        with ZipFile(checked_path(sources, key, ROOT)) as z:
            trips = en_servicio(z, date.fromisoformat(record["fecha"]))
            check = [(p["parada"], p["hora"]) for p in record["salidas"]]
            self.assertEqual(len(check), 5)
            matches = {}
            for r in rows(z, "stop_times"):
                pair = r["stop_id"], r["departure_time"][:5]
                t = r["trip_id"]
                if t in trips and pair in check:
                    matches.setdefault(t, []).append((int(r["stop_sequence"]), pair))
            found = {
                t for t, observed in matches.items() if [p for _, p in sorted(observed)] == check
            }
            self.assertEqual(found, {record["servicio_del_gtfs"]})
            self.assertEqual(trips[record["servicio_del_gtfs"]], record["numero_de_renfe"])
            self.assertEqual(record["numero_de_renfe"], "12604")
        self.assertEqual(len(set(record["fuentes_de_posiciones"])), 7)
        for key in record["fuentes_de_posiciones"]:
            with gzip.open(checked_path(sources, key, ROOT)) as h:
                self.assertEqual(
                    [
                        r["vehicle"]["trip"]["tripId"]
                        for r in json.load(h)["entity"]
                        if r["id"] == "VP_12604"
                    ],
                    [record["servicio_del_gtfs"]],
                )
