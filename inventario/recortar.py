"""Recortes de fuentes mixtas para el contraste nacional. Solo se guardan trenes del ámbito.

No se deduce el tipo de transporte del nombre del fichero. El informe conserva
las cifras por servicio descartado y su causa sin publicar horarios de Cercanías.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

REGIONALS = {"R11", "R13", "R14", "R15", "R16", "R17"}
# Los servicios de rodalia pueden compartir paradas e incluso el color del plano.
SUBURBAN = {"R1", "R2", "R2S", "R3", "R4", "R7", "R8", "RG1", "RT1", "RT2", "RL3", "RL4"}


def rows(z: ZipFile, table: str):
    name = table + ".txt"
    if name not in z.namelist():
        return
    with z.open(name) as raw:
        for record in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")):
            yield {k.strip(): v.strip() for k, v in record.items()}


def kind(source: str, short: str, mode: str) -> str:
    if mode == "3" or 700 <= int(mode) < 800:
        return "autobús"
    if mode not in {"2", "100", "101", "102", "103", "106", "109"}:
        return "otro modo"
    if source == "rodalies":
        if short == "T1":
            return "tranvía metropolitano"
        if short in REGIONALS:
            return "regional"
        if short in SUBURBAN or short.startswith("C"):
            return "cercanías"
        return "revisar"
    if source == "fgc":
        if short == "RL2":
            return "regional"
        if short in {"RL1", "R5", "R50", "R53", "R6", "R60", "R63"} or short.startswith(("L", "S")):
            return "cercanías"
        return "revisar"
    if source == "sncf":
        return "comprobar frontera"
    raise ValueError(f"Se necesita una regla de selección para {source}")


def write(z: ZipFile, table: str, items: list[dict[str, str]]) -> None:
    if not items:
        return
    data = io.StringIO(newline="")
    writer = csv.DictWriter(data, fieldnames=list(items[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(items)
    z.writestr(ZipInfo(table + ".txt"), data.getvalue().encode(), ZIP_DEFLATED, 9)


def french_mode(stops):
    """Un mismo servicio K8 puede contener autocares y trenes."""
    if len(stops) == 2 and set(stops) == {
        "StopPoint:OCECar TER-71793150",
        "StopPoint:OCECar TER-87785006",
    }:
        return "autobús"
    if stops and all(
        s.startswith(("StopPoint:OCETrain TER-", "StopPoint:OCETGV INOUI-")) for s in stops
    ):
        return "tren internacional"
    raise ValueError(f"Revisar modos de transporte en el viaje internacional {stops}")


def extract(source: str, original: Path, target: Path) -> dict:
    if source not in {"rodalies", "fgc", "sncf"}:
        raise ValueError(source)
    with ZipFile(original) as z:
        routes = {r["route_id"]: r for r in rows(z, "routes")}
        # SNCF identifica las estaciones españolas con 71 en sus códigos UIC.
        # La pertenencia se confirma sobre TODAS las paradas de cada tren.
        in_spain = set()
        if source == "sncf":
            spanish = {
                r["stop_id"]
                for r in rows(z, "stops")
                if r["parent_station"].startswith("StopArea:OCE71")
            }
            in_spain = {r["trip_id"] for r in rows(z, "stop_times") if r["stop_id"] in spanish}
            calls = defaultdict(list)
            for stop in rows(z, "stop_times"):
                if stop["trip_id"] in in_spain:
                    calls[stop["trip_id"]].append(stop["stop_id"])
        trips = []
        breakdown = Counter()
        for row in rows(z, "trips"):
            route = routes[row["route_id"]]
            short = route["route_short_name"]
            decision = kind(source, short, route["route_type"])
            if decision == "comprobar frontera":
                decision = (
                    french_mode(calls[row["trip_id"]])
                    if row["trip_id"] in in_spain
                    else "fuera de España"
                )
            breakdown[
                decision, short if source != "sncf" or row["trip_id"] in in_spain else "otras"
            ] += 1
            if decision in {"regional", "tren internacional"}:
                trips.append(row)
        ids = {row["trip_id"] for row in trips}
        if len(ids) != len(trips) or not ids:
            raise ValueError(f"{source}: faltan trenes o hay identificadores repetidos")
        service_ids = {row["service_id"] for row in trips}
        route_ids = {row["route_id"] for row in trips}
        times = [r for r in rows(z, "stop_times") if r["trip_id"] in ids]
        used = {r["stop_id"] for r in times}
        stops = list(rows(z, "stops"))
        used.update({r.get("parent_station") for r in stops if r["stop_id"] in used})
        with ZipFile(target, "w") as out:
            write(out, "agency", list(rows(z, "agency")))
            write(out, "routes", [r for k, r in routes.items() if k in route_ids])
            write(out, "trips", trips)
            write(out, "stops", [r for r in stops if r["stop_id"] in used])
            write(out, "stop_times", times)
            # La RL2 continúa fuera del catálogo de Adif. Se necesita el eje
            # publicado por FGC para cortar el solape con la línea 206.
            if source == "fgc":
                shapes = {t["shape_id"] for t in trips}
                write(out, "shapes", [r for r in rows(z, "shapes") if r["shape_id"] in shapes])
            for table in ("calendar", "calendar_dates"):
                write(out, table, [r for r in rows(z, table) if r["service_id"] in service_ids])
    return {
        "original": hashlib.sha256(original.read_bytes()).hexdigest(),
        "extracto": hashlib.sha256(target.read_bytes()).hexdigest(),
        "selección": [
            {"criterio": d, "servicio": p, "viajes": n} for (d, p), n in sorted(breakdown.items())
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fuente", choices=["rodalies", "fgc", "sncf"])
    parser.add_argument("original", type=Path)
    parser.add_argument("salida", type=Path)
    args = parser.parse_args()
    if args.original.resolve() == args.salida.resolve():
        parser.error("El destino debe ser distinto del original")
    print(
        json.dumps(extract(args.fuente, args.original, args.salida), ensure_ascii=False, indent=2)
    )


if __name__ == "__main__":
    main()
