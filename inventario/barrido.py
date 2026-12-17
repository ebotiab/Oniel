"""Señales que requieren revisar un itinerario. No modifican recorridos ni kilómetros."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import shapely as sh

from contraste_horario import expand
from control import dump, table
from horarios import ROOT
from red import TO_GRID, Network, checked_path

MADRID = ZoneInfo("Europe/Madrid")
ARCHIVE = ROOT / "originales" / "posiciones-2026-12-15-16"


def samples(data, day):
    """Las tablas de números y relaciones crecen durante el día. No se rellenan huecos."""
    numbers, stations, links = data["o"], data["s"], data["r"]
    if len(numbers) != len(links):
        raise ValueError(f"Faltan extremos de trenes el {day}")
    for key, values in sorted(data["p"].items()):
        stamp = (
            datetime.strptime(day + " " + key, "%Y-%m-%d %H-%M")
            .replace(tzinfo=UTC)
            .astimezone(MADRID)
        )
        if len(values) > len(numbers):
            raise ValueError(f"Faltan números de tren en {stamp}")
        for i, value in enumerate(values):
            if value is None:
                continue
            a, b = links[i]
            if min(a, b) < 0 or max(a, b) >= len(stations):
                raise ValueError(f"Estaciones desconocidas en {stamp}")
            lat, lon, _ = value
            if not (-90 <= lat / 100000 <= 90 and -180 <= lon / 100000 <= 180):
                raise ValueError(f"Coordenadas fuera de rango en {stamp}")
            yield (stamp, numbers[i], stations[a], stations[b]), (lon / 100000, lat / 100000)


def candidates(patterns, days):
    wanted = defaultdict(list)
    for code, p in patterns.items():
        if p["operador"] != "renfe" or p["ámbito"] not in {"AV", "MD", "AV+MD"}:
            continue
        for number, calendar in p["calendario"].items():
            for day in days & expand(calendar):
                wanted[day, number].append(code)
    return wanted


def select(patterns, wanted, stamp, number, start, end):
    # Una captura no trae el día de salida del horario. Los pasos nocturnos
    # se resuelven aparte, con el tren, el calendario y la hora de salida.
    if stamp.hour < 3:
        return None, "madrugada"
    opts = wanted.get((stamp.date().isoformat(), number))
    if not opts:
        return None, "sin número del ámbito ese día"
    matched = [
        k for k in opts if [patterns[k]["paradas"][0], patterns[k]["paradas"][-1]] == [start, end]
    ]
    if len(matched) != 1:
        return None, "extremos distintos o varias ofertas"
    key = matched[0]
    if not patterns[key]["tramos"]:
        return None, "sin asignación"
    return key, None


def locate(geometries, coords):
    tree = sh.STRtree(geometries)
    x, y = TO_GRID([p[0] for p in coords], [p[1] for p in coords])
    points = sh.points(x, y)
    nearby = defaultdict(list)
    for i, j in zip(*tree.query(points, predicate="dwithin", distance=10), strict=True):
        nearby[i].append(j)
    for i, p in enumerate(points):
        hits = nearby[i]
        if len(hits) != 1:
            yield None, "varios tramos a diez metros" if hits else "fuera del margen"
        else:
            j = hits[0]
            yield (j, p.distance(geometries[j]), geometries[j].project(p)), None


def compare(patterns, observations, model):
    days = {key[0].date().isoformat() for key in observations}
    wanted = candidates(patterns, days)
    stats = Counter()
    selected = []
    coords = []
    for key, point in sorted(observations.items()):
        k, reason = select(patterns, wanted, *key)
        if reason:
            stats[reason] += 1
        else:
            selected.append((*key, k))
            coords.append(point)
    sections = [section for section in model.sections.values() if section.path is not None]
    all_sections = {p.split(":")[0] for info in patterns.values() for p, _ in info["tramos"]}
    alerts = []
    summary = defaultdict(list)
    if not coords:
        return stats, alerts, []
    for tag, (hit, reason) in zip(
        selected, locate([s.path for s in sections], coords), strict=True
    ):
        if reason:
            stats[reason] += 1
            continue
        stamp, number, a, b, k = tag
        idx, distance, along = hit
        section = sections[idx]
        code = section.key
        if any(part.split(":")[0] == code for part, _ in patterns[k]["tramos"]):
            stats["mismo tramo del catálogo"] += 1
            continue
        stats["revisar"] += 1
        edge = round(min(along, section.path.length - along))
        summary[code].append((number, k, edge, stamp.date()))
        alerts.append((stamp.isoformat(), number, a, b, k, code, round(distance, 2), edge))
    rows = []
    for code, items in sorted(summary.items()):
        numbers = {t for t, *_ in items}
        inner = {t for t, _, edge, _ in items if edge >= 100}
        rows.append(
            (
                code,
                model.sections[code].line,
                "sí" if code in all_sections else "no",
                len(items),
                len({d for *_, d in items}),
                len(numbers),
                len(inner),
                " ".join(sorted(numbers)),
            )
        )
    return stats, alerts, rows


def run(expected, archive, out):
    records = json.loads((archive / "fuentes.json").read_text())
    observations = {}
    for k, v in sorted(records.items()):
        path = checked_path(records, k, archive)
        with gzip.open(path) as f:
            for key, value in samples(json.load(f), v["fecha_utc"]):
                if observations.setdefault(key, value) != value:
                    raise ValueError(f"Posiciones contradictorias en {key}")
    patterns = json.loads(expected.read_bytes())
    model = Network.read({s for p in patterns.values() for s in p["paradas"]})
    stats, alerts, rows = compare(patterns, observations, model)
    if sum(stats.values()) != len(observations):
        raise ValueError("Faltan posiciones por clasificar")
    table(
        out,
        "por-revisar",
        "consulta_madrid número desde hasta patrón tramo distancia_m extremo_m",
        alerts,
    )
    table(
        out,
        "por-tramo",
        "tramo línea en_algún_itinerario puntos días números números_a_100m_de_extremos lista",
        rows,
    )
    report = {
        "clasificación": dict(stats),
        "observaciones": len(observations),
        "tramos_para_revisar": len(rows),
        "sin_itinerario": sum(r[2] == "no" for r in rows),
        "huella_patrones": hashlib.sha256(expected.read_bytes()).hexdigest(),
    }
    dump(out, "resumen", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patrones", type=Path, default=ROOT / "salida/esperado/patrones.json")
    parser.add_argument("--salida", type=Path, default=ROOT / "salida/barrido")
    args = parser.parse_args()
    print(json.dumps(run(args.patrones, ARCHIVE, args.salida), ensure_ascii=False))
