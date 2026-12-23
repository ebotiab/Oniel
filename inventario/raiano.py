"""Comprueba los cuatro regionales internacionales de CP sin copiar el resto de la red."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from horarios import ROOT, calendars, seconds
from recortar import rows

LISBON = ZoneInfo("Europe/Lisbon")
MADRID = ZoneInfo("Europe/Madrid")
ELVAS = "94_57497"
BORDER = "94_57604"
ENTRONCAMENTO = "94_34009"
BADAJOZ = "71_37606"
TOWARDS_BADAJOZ = "24-94_34009-71_37606"
TOWARDS_ENTRONCAMENTO = "24-71_37606-94_34009"
TO_BORDER = "24-94_34009-94_57604"
FROM_BORDER = "24-94_57604-94_34009"
ROUTES = {TOWARDS_BADAJOZ, TOWARDS_ENTRONCAMENTO, TO_BORDER, FROM_BORDER}


def facts(base=ROOT, *, edition=None):
    if edition not in (None, "20261219"):
        raise ValueError("Edición de CP desconocida")
    name = "raiano.tsv" if edition is None else f"raiano-{edition}.tsv"
    with (base / "criterios" / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def madrid(day, stamp):
    """Hora de Elvas expresada en el mismo huso que Badajoz. Se conservan los segundos."""
    local = datetime.combine(day, time.fromisoformat(stamp), LISBON).astimezone(MADRID)
    if local.date() != day:
        raise ValueError("Cambio de día. Revisar el enlace de Elvas")
    return seconds(local.strftime("%H:%M:%S"))


def expected(entries):
    result = {}
    for item in entries:
        first, last = (date.fromisoformat(item[key]) for key in ("primero", "último"))
        if last < first or item["tren"] in result:
            raise ValueError("Intervalo incorrecto o número repetido")
        days = {first + timedelta(days=d) for d in range((last - first).days + 1)}
        if item["falta_en_gtfs"]:
            missing = date.fromisoformat(item["falta_en_gtfs"])
            if missing not in days or len(days) == 1:
                raise ValueError("Excepción fuera del calendario")
            days.remove(missing)
        values = {
            (madrid(d, item["llegada_elvas_pt"]), madrid(d, item["salida_elvas_pt"])) for d in days
        }
        if len(values) != 1:
            raise ValueError("La hora de Elvas precisa varios calendarios")
        arrival, departure = values.pop()
        stamp = seconds(item["badajoz_es"])
        # 37610 identifica el extremo de la sección, sin hora propia. La comparación
        # incluye las horas reales de la parada contigua de Elvas.
        elvas = ("37610", arrival, departure, True, True)
        if item["sentido"] == "a Badajoz":
            calls = [elvas, ("37606", stamp, stamp, False, True)]
        elif item["sentido"] == "a Elvas":
            calls = [("37606", stamp, stamp, True, False), elvas]
        else:
            raise ValueError("Sentido desconocido")
        if arrival > departure or calls[1][1] <= calls[0][2]:
            raise ValueError("Horas incompatibles entre España y Portugal")
        passage = item["paso_frontera_pt"]
        if passage and not all(calls[0][2] < madrid(d, passage) < calls[1][1] for d in days):
            raise ValueError("Paso por la frontera fuera del trayecto")
        result[item["tren"]] = (days, calls)
    return result


def feed_check(archive, entries, wanted):
    with ZipFile(archive) as z:
        agencies = list(rows(z, "agency"))
        if {a["agency_timezone"] for a in agencies} != {"Europe/Lisbon"}:
            raise ValueError("Ha cambiado el huso del GTFS de CP")
        calendars_cp = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        routes = {
            x["route_id"]: x
            for x in rows(z, "routes")
            if BADAJOZ in x["route_id"] or BORDER in x["route_id"]
        }
        # Hasta el 21 de diciembre, dos números terminaban en Elvas - Fronteira.
        expected_routes = {
            (FROM_BORDER if item["sentido"] == "a Elvas" else TO_BORDER)
            if item["paso_frontera_pt"]
            else (TOWARDS_ENTRONCAMENTO if item["sentido"] == "a Elvas" else TOWARDS_BADAJOZ)
            for item in entries
        }
        if set(routes) != expected_routes or any(
            (r["route_short_name"], r["route_type"]) != ("R", "2") for r in routes.values()
        ):
            raise ValueError("Han cambiado las rutas de Badajoz")
        trains = [t for t in rows(z, "trips") if t["route_id"] in routes]
        facts_by_number = {f["tren"]: f for f in entries}
        if {t["trip_short_name"] for t in trains} != wanted.keys() or len(
            {t["trip_id"] for t in trains}
        ) != len(trains):
            raise ValueError("Comprobar los números del Regional Raiano")
        stops = {t["trip_id"]: [] for t in trains}
        for stop in rows(z, "stop_times"):
            if stop["trip_id"] in stops:
                stops[stop["trip_id"]].append(stop)
        seen = {n: set() for n in wanted}
        for train in trains:
            number = train["trip_short_name"]
            info = facts_by_number[number]
            reverse = info["sentido"] == "a Elvas"
            route = TOWARDS_ENTRONCAMENTO if reverse else TOWARDS_BADAJOZ
            if info["paso_frontera_pt"]:
                route = FROM_BORDER if reverse else TO_BORDER
            if train["route_id"] != route:
                raise ValueError(f"Revisar sentido de {number}")
            dates = calendars_cp[train["service_id"]]
            if not dates or seen[number] & dates:
                raise ValueError(f"Calendario vacío o solapado del {number}")
            seen[number].update(dates)
            calls = sorted(stops[train["trip_id"]], key=lambda c: int(c["stop_sequence"]))
            if BADAJOZ in {c["stop_id"] for c in calls}:
                raise ValueError("El GTFS ya incluye Badajoz. Comparar su hora")
            tip = calls[-1 if reverse else 0]
            if tip["stop_id"] != ENTRONCAMENTO or len({s["stop_id"] for s in calls}) != len(calls):
                raise ValueError(f"Revisar la cabecera de {number}")
            if not all(
                len({madrid(d, tip[field]) for d in wanted[number][0]}) == 1
                for field in ["arrival_time", "departure_time"]
            ):
                raise ValueError("Varios husos en Entroncamento")
            if info["paso_frontera_pt"]:
                point = calls.pop(0 if reverse else -1)
                if point["stop_id"] != BORDER or not all(
                    point[k] == info["paso_frontera_pt"] for k in ("arrival_time", "departure_time")
                ):
                    raise ValueError(f"Revisar paso de frontera del {number}")
            if BORDER in {c["stop_id"] for c in calls}:
                raise ValueError(f"Revisar orden de paso del {number}")
            call = calls[0 if reverse else -1]
            if (call["stop_id"], call["arrival_time"], call["departure_time"]) != (
                ELVAS,
                info["llegada_elvas_pt"],
                info["salida_elvas_pt"],
            ) or any(call[k] == "1" for k in ("pickup_type", "drop_off_type")):
                raise ValueError(f"Revisar parada de Elvas de {number}")
        for number, dates in seen.items():
            if dates != wanted[number][0]:
                raise ValueError(f"Revisar las fechas del {number}")


def check_board(pdf, entries):
    board = subprocess.check_output(
        ["pdftotext", "-layout", "-f", "1", "-l", "1", str(pdf), "-"], encoding="utf-8"
    )
    if "Valid since December 13, 2026" not in board:
        raise ValueError("Cambio de validez de la Linha do Leste")
    numbers = next(line for line in board.splitlines() if "Número Number" in line)
    for field, station in (("badajoz_es", "Badajoz"), ("salida_elvas_pt", "Elvas")):
        for side, reverse in [("a Badajoz", False), ("a Elvas", True)]:
            by_side = [e for e in entries if e["sentido"] == side]
            a, b = (numbers.index(e["tren"]) for e in by_side)
            if (a > numbers.rindex("Número Number")) != reverse:
                raise ValueError("Han cambiado los sentidos del cuadro")
            slots = [f"{e[field][:5]}" for e in by_side]
            if not any(
                re.search(rf"\b{station}\b", line[:a])
                and re.findall(r"\d\d:\d\d", line[a - 3 : b + 6]) == slots
                for line in board.splitlines()
            ):
                raise ValueError(f"Revisar {station} en el cuadro de CP")


def verify(archive, pdf, base=ROOT):
    refs = json.loads((base / "fuentes.json").read_text())
    for key, origin in [("cp", archive), ("cp-cuadro", pdf)]:
        if hashlib.sha256(origin.read_bytes()).hexdigest() != refs[key]["sha256"]:
            raise ValueError(f"Ha cambiado la fuente de {key}. Revisar el calendario y las horas")
    entries = facts(base)
    wanted = expected(entries)
    feed_check(archive, entries, wanted)
    check_board(pdf, entries)
    return {
        "números": sorted(wanted),
        "trenes_día": sum(len(d) for d, _ in wanted.values()),
        "primer_día": str(min(min(d) for d, _ in wanted.values())),
        "último_día": str(max(max(d) for d, _ in wanted.values())),
        "calendario_y_horas_en_elvas": refs["cp"]["sha256"],
        "cuadro_con_horas_en_badajoz": refs["cp-cuadro"]["sha256"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gtfs", type=Path)
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.gtfs, args.pdf), ensure_ascii=False, indent=2))
