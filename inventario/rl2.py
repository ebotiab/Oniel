"""Contrasta dos ediciones de la RL2 y, si está disponible, el cuadro horario de FGC."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import zipfile
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from horarios import ROOT, read_trains
from red import checked_path

HEADERS = ("De dilluns a dijous feiners", "Divendres feiners", "Dissabtes", "Diumenges i festius")


def union_issued(earlier, latest, target):
    """Une dos extracciones de un mismo día si la reciente conserva los viajes anteriores."""
    cal = "calendar_dates.txt"
    with zipfile.ZipFile(earlier) as old, zipfile.ZipFile(latest) as new:
        if set(old.namelist()) != set(new.namelist()) or "calendar.txt" in new.namelist():
            raise ValueError("Revisar las tablas de la RL2")
        for name in set(new.namelist()) - {cal}:
            if not set(old.read(name).splitlines()) <= set(new.read(name).splitlines()):
                raise ValueError(f"Cambio de contenido en {name}")
        before = read_days(earlier)
        after = read_days(latest)
        if min(before) >= min(after) or max(before) > max(after):
            raise ValueError("Revisar el orden de las ediciones")
        for day in before:
            if day >= min(after) and Counter(before[day]) != Counter(after.get(day, [])):
                raise ValueError(f"Diferencia entre ediciones el {day}")
        header, *lines = new.read(cal).splitlines()
        past, *records = old.read(cal).splitlines()
        if header != past or any(not r.endswith(b",1") for r in records + lines):
            raise ValueError("Calendarios no comparables")
        values = sorted(set(lines) | set(records), key=lambda v: (v.split(b",")[1], v))
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as result:
            for name in new.namelist():
                content = b"\n".join([header, *values]) + b"\n" if name == cal else new.read(name)
                result.writestr(zipfile.ZipInfo(name), content, compress_type=zipfile.ZIP_DEFLATED)
    combined = read_days(target)
    if {d: Counter(v) for d, v in combined.items()} != {
        d: Counter(v) for d, v in (before | after).items()
    }:
        raise ValueError("La unión ha cambiado los servicios de la RL2")
    return figures(combined)


def time_tables(text):
    """Primera página del PDF. Dos bloques de dieciocho estaciones por sentido."""
    tables = defaultdict(list)
    key = None
    for line in text.split("\f")[0].splitlines():
        for heading in HEADERS:
            if line.strip().startswith(heading):
                key = heading
        for direction, column in enumerate((line[:210], line[210:])):
            pairs = re.findall(r"\b(\d\d?)[:.](\d\d)\b", column)
            if not pairs or len(pairs) == 7:  # Solo las siete horas de la RL1.
                continue
            if len(pairs) != 18 or not key:
                raise ValueError("Ha cambiado la maquetación del cuadro de la RL2")
            tables[key].append((direction, tuple(60 * int(h) + int(m) for h, m in pairs)))
    if [len(tables[k]) for k in HEADERS] != [10, 10, 4, 6]:
        raise ValueError("Número de trenes inesperado en el cuadro de la RL2")
    return {k: tuple(sorted(v)) for k, v in tables.items()}


# Orden y símbolos del cuadro de FGC, página 1, columnas iguales en los dos sentidos.
# Una parada facultativa mantiene su hora. La leyenda indica que hay que solicitarla.
ORDER = "LE PG AT VB RM VF BG GB SM LS SN AR LL GT PT TP SD PS".split()
REQUEST_STOPS = "PG AT VF GB SM LS SN AR LL GT PT SD".split()


def read_days(feed):
    trains, stops, issues = read_trains("fgc", feed)
    if issues or not trains:
        raise ValueError(f"Viajes no resueltos en la RL2 {issues}")
    days = defaultdict(list)
    for t in trains:
        if t.route != "RL2" or len(t.calls) != 18:
            raise ValueError(f"Revisar el recorrido del tren {t.trip}")
        sequence = [stops[c]["parent_station"] for c in t.sequence]
        if sequence not in (ORDER, ORDER[::-1]):
            raise ValueError(f"Paradas inesperadas en {t.trip}")
        for day in t.dates:
            days[day].append(t.calls)
    return dict(days)


def figures(days):
    lo, hi = min(days), max(days)
    summary = Counter(len(v) for v in days.values())
    return {
        "desde": lo.isoformat(),
        "hasta": hi.isoformat(),
        "días": len(days),
        "trenes_día": sum(map(len, days.values())),
        "sin_servicio": [
            str(lo + timedelta(days=i))
            for i in range((hi - lo).days + 1)
            if lo + timedelta(days=i) not in days
        ],
        "días_por_número_de_trenes": dict(sorted(summary.items())),
    }


def compare(old, new):
    # Comparar con segundos, paradas, permisos y multiplicidad. También se detectarían
    # trenes que hayan desaparecido por completo de un día antes servido.
    first, last = max(min(old), min(new)), min(max(old), max(new))
    if first > last:
        raise ValueError("Sin días comunes para comprobar la transición")

    def calls(group):
        return Counter((d, v) for d in group if first <= d <= last for v in group[d])

    before, after = calls(old), calls(new)
    return {
        "anterior": figures(old),
        "vigente": figures(new),
        "solapamiento": {
            "desde": str(first),
            "hasta": str(last),
            "iguales": (before & after).total(),
            "retirados": (before - after).total(),
            "añadidos": (after - before).total(),
        },
    }


def minute_key(calls):
    # El cuadro da la salida de cada estación al minuto. En el GTFS hay segundos.
    return (int(calls[0].stop == "PS1"), tuple(c.departure // 60 for c in calls))


def verify_pdf(days, tables):
    standard = set().union(*tables.values())
    missing = defaultdict(list)
    groups = Counter()
    for day, entries in sorted(days.items()):
        services = tuple(sorted(map(minute_key, entries)))
        pattern = next(
            (k for k, pattern in tables.items() if services == pattern), "otra combinación"
        )
        groups[pattern] += 1
        for direction, times in services:
            if (direction, times) not in standard:
                start = times[0]
                origin = "La Pobla" if direction else "Lleida"
                missing[f"{origin} {start // 60:02d}:{start % 60:02d}"].append(str(day))
    return {"días_por_cuadro": dict(groups), "salidas_fuera_del_cuadro": dict(missing)}


def report(pdf=None, base=ROOT):
    sources = json.loads((base / "fuentes.json").read_text())
    old, new = (read_days(checked_path(sources, k, base)) for k in ("fgc-1041", "fgc"))
    result = compare(old, new)
    result["paradas_facultativas_cuadro_2026"] = REQUEST_STOPS
    if pdf is not None:
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != sources["fgc-cuadro"]["sha256"]:
            raise ValueError("La edición del PDF no coincide")
        text = subprocess.check_output(
            ["pdftotext", "-layout", "-f", "1", "-l", "1", str(pdf), "-"], encoding="utf-8"
        )
        result["comparación_con_el_cuadro_de_2026"] = verify_pdf(new, time_tables(text))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--union", type=Path, help="Ruta del ZIP nuevo para importar ambos calendarios"
    )
    parser.add_argument("--cuadro", type=Path, help="PDF de FGC para uso local")
    args = parser.parse_args()
    summary = report(args.cuadro)
    if args.union:
        sources = json.loads((ROOT / "fuentes.json").read_text())
        with args.union.open("xb+") as output:
            old, latest = (checked_path(sources, k, ROOT) for k in ("fgc-1041", "fgc"))
            union_issued(old, latest, output)
        summary["unión"] = figures(read_days(args.union))
        summary["sha256_unión"] = hashlib.sha256(args.union.read_bytes()).hexdigest()
    print(json.dumps(summary, indent=2, ensure_ascii=False))
