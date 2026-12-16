"""Crea una tabla local de los cuatro enlaces Badajoz–Elvas, con horas de Madrid."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import zipfile
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from horarios import ROOT
from raiano import ELVAS, ENTRONCAMENTO, TOWARDS_ENTRONCAMENTO, facts, verify
from recortar import rows


def local_time(day, stamp):
    pt = datetime.combine(day, time.fromisoformat(stamp), ZoneInfo("Europe/Lisbon"))
    return pt.astimezone(ZoneInfo("Europe/Madrid")).strftime("%H:%M:%S")


def build(archive, entries):
    """Se conservan también el extremo comercial y Elvas. El límite no es una parada."""
    with zipfile.ZipFile(archive) as z:
        locations = {ELVAS, ENTRONCAMENTO}
        foreign = {s["stop_id"]: s for s in rows(z, "stops") if s["stop_id"] in locations}
        trips = {r["trip_short_name"]: r for r in rows(z, "trips") if "71_37606" in r["route_id"]}
        hours = {
            (row["trip_id"], row["stop_id"]): row
            for row in rows(z, "stop_times")
            if row["stop_id"] in locations
        }
    result = {
        "agency": [
            ["agency_id", "agency_name", "agency_url", "agency_timezone"],
            ["cp", "Comboios de Portugal", "https://www.cp.pt", "Europe/Madrid"],
        ],
        "stops": [
            ["stop_id", "stop_name", "stop_lat", "stop_lon", "stop_timezone"],
            ["37606", "Badajoz", "38.890737", "-6.9816669", "Europe/Madrid"],
            *[
                [s, name, foreign[s]["stop_lat"], foreign[s]["stop_lon"], "Europe/Lisbon"]
                for s, name in [(ELVAS, "Elvas"), (ENTRONCAMENTO, "Entroncamento")]
            ],
        ],
        "routes": [
            ["route_id", "agency_id", "route_short_name", "route_long_name", "route_type"],
            ["raiano", "cp", "Regional", "Entroncamento – Badajoz", "2"],
        ],
        "trips": [["route_id", "service_id", "trip_id", "trip_short_name", "trip_headsign"]],
        "calendar": [
            [
                "service_id",
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
                "start_date",
                "end_date",
            ]
        ],
        "stop_times": [
            [
                "trip_id",
                "arrival_time",
                "departure_time",
                "stop_id",
                "stop_sequence",
                "pickup_type",
                "drop_off_type",
            ]
        ],
    }
    for event in entries:
        train = trips[event["tren"]]
        key = train["trip_id"]
        first, last = (date.fromisoformat(event[f]) for f in ("primero", "último"))
        back = train["route_id"] == TOWARDS_ENTRONCAMENTO
        result["calendar"].append(
            [train["service_id"], *["1"] * 7, first.strftime("%Y%m%d"), last.strftime("%Y%m%d")]
        )
        result["trips"].append(
            ["raiano", train["service_id"], key, train["trip_short_name"], train["trip_headsign"]]
        )
        codes = [ENTRONCAMENTO, ELVAS, "37606"]
        if back:
            codes.reverse()
        for seq, code in enumerate(codes, 1):
            if code in locations:
                call = hours[key, code]
                # Ambas marcas conservan los segundos de CP. La conversión de todos
                # los días, incluidos los cambios de hora, se comprueba en raiano.py.
                arr = local_time(first, call["arrival_time"])
                dep = local_time(first, call["departure_time"])
                boarding, drop = call["pickup_type"], call["drop_off_type"]
            else:
                arr = dep = event["badajoz_es"]
                boarding, drop = ("0", "1") if back else ("1", "0")
            result["stop_times"].append([key, arr, dep, code, seq, boarding, drop])
    return result


def extract(archive, board, output):
    proof = verify(archive, board)
    tables = build(archive, facts(ROOT))
    with zipfile.ZipFile(output, "x") as target:
        for name, contents in tables.items():
            text = io.StringIO(newline="")
            csv.writer(text, lineterminator="\n").writerows(contents)
            target.writestr(
                zipfile.ZipInfo(name + ".txt"),
                text.getvalue().encode(),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    return proof | {"selección": hashlib.sha256(output.read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["gtfs", "pdf", "destino"]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(extract(args.gtfs, args.pdf, args.destino), indent=2, ensure_ascii=False))
