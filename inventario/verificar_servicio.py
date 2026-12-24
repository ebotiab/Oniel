"""Contrasta en la API las variantes que superaron la conciliación local.

Sin --produccion solo consulta el servidor de pruebas. Para producción se exige
una captura del visor con la versión que se acaba de verificar en el despliegue.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

import alamedilla
import pasillo
from contraste_horario import (
    FRENCH_STATIONS,
    VIA_POR_CONFIRMAR,
    declared,
    load_services,
    read_tsv,
)
from control import dump, table
from cotejo import verify_release
from plazas import AVLO_GALICIA, GALICIA

PROD = "https://oniel-api-5e63.onrender.com"
LOCAL = "http://127.0.0.1:8022"
MADRID = ZoneInfo("Europe/Madrid")


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def published_api(commit, observed, root=PROJECT_ROOT):
    """En una entrega solo de visor, Render conserva el último cambio del servidor."""
    if not all(isinstance(s, str) and re.fullmatch(r"[a-f0-9]{40}", s) for s in (commit, observed)):
        raise ValueError("Identificador del despliegue inválido")
    if commit == observed:
        return observed
    # Se requiere exactamente la publicación de backend/ que corresponde al
    # visor, y el mismo árbol de datos públicos. No basta cualquier antecesor.
    ancestor = subprocess.check_output(
        ["git", "rev-list", "-1", commit, "--", "backend/"], cwd=root, text=True
    ).strip()
    if (
        ancestor != observed
        or subprocess.run(
            ["git", "diff", "--quiet", ancestor, commit, "--", "backend/", "frontend/public/data/"],
            cwd=root,
            check=False,
        ).returncode
    ):
        raise ValueError("El visor y la API no corresponden a la misma versión")
    return ancestor


def timestamp():
    return datetime.now(MADRID).isoformat(timespec="seconds")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def query(base, route):
    if base not in {PROD, LOCAL} or not re.fullmatch(r"/[A-Za-z0-9._:%+?=/@&-]+", route):
        raise ValueError(f"Consulta no permitida {route}")
    if base == PROD:
        time.sleep(0.35)
    for wait in (0, 3, 12):
        if wait:
            time.sleep(wait)
        response = subprocess.run(
            ["curl", "-sSf", "--max-time", "60", "--compressed", base + route],
            capture_output=True,
            check=False,
        )
        if response.returncode == 0:
            try:
                return json.loads(response.stdout), digest(response.stdout)
            except ValueError:
                continue
    raise RuntimeError(f"No se pudo verificar {route}")


def minute(seconds):
    hour = seconds // 3600
    return f"{hour % 24:02d}:{(seconds % 3600) // 60:02d}" + (" (+1)" if hour >= 24 else "")


def verify_trip(obj, item):
    target = (item["viaje"], item["operador"], item["número"], item["producto"], item["resolución"])
    if (
        tuple(obj[k] for k in ("id", "operator_id", "train_number", "product", "resolution"))
        != target
    ):
        return "identificación o producto"
    # Las fechas efectivas se cotejan por viaje y día. La ficha histórica
    # tiene que dar, además, los extremos sin recortar de la propia edición.
    original = item.get("días_originales") or item["días"]
    if (obj["valid_from"], obj["valid_to"]) != (min(original), max(original)):
        return "límites del calendario"
    actual = obj["stops"]
    if len(actual) != len(item["paradas"]):
        return "número de paradas"
    for i, (real, expected) in enumerate(zip(actual, item["paradas"], strict=True), 1):
        code, arr, dep, board, alight = expected
        if real["stop_id"] != code:
            return f"parada {i}"
        if (real["arrival"], real["departure"]) != (minute(arr), minute(dep)):
            return f"horas de parada {i}"
        if (real.get("pickup_type") != 1, real.get("drop_off_type") != 1) != (board, alight):
            return f"permisos de parada {i}"
        # Una parada en Francia o Portugal se contrasta con su hora y permisos exactos, pero
        # está fuera de la red. No debe convertirse en una estación de Oniel.
        if code in FRENCH_STATIONS or code in {"94_57497", "94_34009"}:
            if real.get("node_id") is not None:
                return f"estación extranjera en el mapa {i}"
        elif code == "94_57604":
            if board or alight or real.get("node_id") != "frontera-badajoz-elvas":
                return f"paso por la frontera de Elvas {i}"
        elif (board or alight) and real.get("node_id") is None:
            return f"nodo ausente en parada {i}"
    return "coincide"


def validate_coverage(coverage, api):
    """Contrasta todos los campos y registra los identificadores con sufijo de versión.

    upsert_dataset añade los ocho primeros dígitos del SHA-256 cuando se sustituye
    un fichero el día de su descarga en una base con histórico. En una base vacía
    solo figuran la fuente y la fecha. La huella completa debe coincidir.
    """
    names = ("datasets", "unavailable_datasets")
    if {k: v for k, v in coverage.items() if k not in names} != {
        k: v for k, v in api.items() if k not in names
    }:
        raise ValueError("Las coberturas del visor y la API son distintas")
    aliases = {}
    for name in names:
        if (name in coverage) != (name in api):
            raise ValueError(f"Falta la relación de ediciones {name}")
        first, second = coverage.get(name, []), api.get(name, [])
        editions = {row["sha256"]: row for row in second}
        if (
            len(editions) != len(second)
            or len(first) != len(second)
            or {r["sha256"] for r in first} != editions.keys()
        ):
            raise ValueError("Las ediciones del visor y la API no tienen las mismas huellas")
        for row in first:
            published = editions[row["sha256"]]
            if row == published:
                continue
            base = f"{row['source_id']}-{row['retrieved_on']}"
            suffix = base + "-" + row["sha256"][:8]
            if (
                not re.fullmatch("[0-9a-f]{64}", row["sha256"])
                or {row["id"], published["id"]} != {base, suffix}
                or row | {"id": published["id"]} != published
            ):
                raise ValueError(f"Ediciones distintas para {base}")
            aliases[row["id"]] = published["id"]
    return aliases


def plazas_por_dia(compiled, active, day, records):
    """Solo agrupar billetes comprobados en el inventario de la edición correspondiente."""
    linked = {}
    seen = {}
    for rec in records:
        if not rec["estado"].startswith("plazas documentadas #") or day not in rec["fechas"].split(
            ","
        ):
            continue
        number, train = rec["número"], rec["otro"]

        def offers(n, huella=rec["huella"]):
            return [
                item
                for item in compiled.get(("renfe", n, day), ())
                if item["edición"] in active and item.get("sha256") == huella
            ]

        tickets, runs = offers(number), offers(train)
        if len(tickets) != 1 or len(runs) != 1:
            raise ValueError(f"No hay una única pareja de tren y billete para {number} el {day}")
        ticket, run = tickets[0], runs[0]
        galicia = rec["estado"] == "plazas documentadas #710"
        avant = rec["estado"] == "plazas documentadas #671" or galicia
        marca = "AVLO" if galicia and train in AVLO_GALICIA else "AVE"
        if (
            number in linked
            or number in seen
            or train in linked
            or number == train
            or run["edición"] != ticket["edición"]
            or run["producto"] != rec["servicio"]
            or ticket["producto"] != ("Avant" if avant else "Regional")
            or rec["producto"] != ("AVANT" if avant else "Regional")
            or (avant and run["producto"] != marca)
            or (galicia and (number, train) not in GALICIA)
        ):
            raise ValueError(f"Relación de billetes incoherente para {number} el {day}")
        calls = ticket["paradas"]

        def trayectos(stops):
            return [(a[0], a[2], b[0], b[1]) for a, b in zip(stops, stops[1:], strict=False)]

        legs, all_legs = trayectos(calls), trayectos(run["paradas"])
        if (
            not legs
            or len(calls) != int(rec["paradas"])
            or calls[0][0] != rec["desde"]
            or calls[-1][0] != rec["hasta"]
            or sum(all_legs[i : i + len(legs)] == legs for i in range(len(all_legs))) != 1
        ):
            raise ValueError(f"Paradas u horas distintas en {number} el {day}")
        sections = {(p[0], p[1]) for p in ticket["pasos"] or ()}
        if not sections or not sections <= {(p[0], p[1]) for p in run["pasos"] or ()}:
            raise ValueError(f"Tramos o sentido distintos en {number} el {day}")
        # Dos números de venta pueden encontrarse en Valladolid. Ni los
        # intervalos entre paradas ni la vía recorrida pueden coincidir.
        used_stops, used_sections = seen.setdefault(train, (set(), set()))
        ids = {section for section, _ in sections}
        if not used_stops.isdisjoint(legs) or not used_sections.isdisjoint(ids):
            raise ValueError(f"Se solapan los billetes del {train} el {day}")
        used_stops.update(legs)
        used_sections.update(ids)
        linked[number] = train
    return linked


PLAZAS = {
    "45dbadd991f5648eef68554c65aa91369730ebe79667e6ffefac937df430ff08": "plazas-20261219.tsv",
    "85f292039b52c73ec7b92a1f655c80a9ea23ec89ed108a8a90899f319727a6b1": "plazas-20261223.tsv",
}


def billetes_regionales(compiled, datasets, day):
    linked = {}
    for sha, name in PLAZAS.items():
        active = {e["id"] for e in datasets if e.get("sha256") == sha}
        if not active:
            continue
        with (Path(__file__).parent / "criterios" / name).open(encoding="utf-8") as f:
            rows = [r | {"huella": sha} for r in csv.DictReader(f, delimiter="\t")]
        # Cada día pertenece a una sola edición. Las demás no tienen viajes en esa fecha.
        rows = [
            r
            for r in rows
            if any(
                item["edición"] in active for item in compiled.get(("renfe", r["número"], day), ())
            )
        ]
        linked |= plazas_por_dia(compiled, active, day, rows)
    return linked


def segment_counts(compiled, coverage, lines):
    """Exige la misma cifra por operador de todos los tramos del día de referencia."""
    active = {e["id"] for e in coverage["datasets"]}
    valid = coverage["reference_date"]
    observed = {}
    counts = {}
    for info in lines:
        for seg in info["segments"]:
            key = seg["id"]
            parts = info["counts_by_operator"].get(key, {})
            if observed.setdefault(key, parts) != parts or info["counts"].get(key, 0) != sum(
                parts.values()
            ):
                raise ValueError(f"Tramo compartido incoherente {key}")
            counts[key] = Counter()
    links = billetes_regionales(compiled, coverage["datasets"], valid)
    for (operator, number, day), offers in compiled.items():
        if day != valid:
            continue
        for row in offers:
            if row["edición"] not in active:
                continue
            if operator == "renfe" and number in links:
                # Se conservan las dos ofertas para comprobar paradas, calendario y venta.
                # La circulación ya se cuenta con su número de larga distancia.
                continue
            # La ficha cuenta trenes. Una inversión puede duplicar la ocupación.
            for key in {p[0] for p in row["pasos"] or []}:
                if key not in counts:
                    raise ValueError(f"Tramo sin ficha {key}")
                counts[key][operator] += 1
    mismatch = [k for k in observed if Counter(observed[k]) != counts[k]]
    if mismatch:
        raise ValueError(f"Recuentos distintos en {len(mismatch)} tramos. Primero {mismatch[0]}")
    return len(counts)


def sample_day(reference, days):
    return reference if reference in days else days[len(days) // 2]


def by_day(base, candidates, reference):
    """Cambia la forma de consultar, conservando una prueba por variante en su día."""
    dates = {}
    for index, (_, _, _, service, days) in enumerate(candidates):
        day = sample_day(reference, days)
        dates.setdefault(day, []).append((index, service))
    results = {}
    batches = []
    for day, items in dates.items():
        for start in range(0, len(items), 20):
            chunk = items[start : start + 20]
            ids = [s for _, s in chunk]
            route = "/api/services?" + urlencode({"date": day, "ids": ids}, doseq=True)
            stamp = timestamp()
            body, checksum = query(base, route)
            if not isinstance(body, list) or len(body) != len(ids):
                raise ValueError(f"Respuesta incompleta para el día {day}")
            for (i, service), obj in zip(chunk, body, strict=True):
                if obj is None:
                    raise ValueError(f"Sin ficha para {service} el {day}")
                if obj["id"] != service:
                    raise ValueError(
                        f"Identificador o posición incorrectos para {service} el {day}"
                    )
                raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
                results[i] = stamp, obj, digest(raw)
            batches.append({"día": day, "viajes": ids, "consulta": stamp, "sha256": checksum})
            if len(batches) % 20 == 0:
                print(stamp, len(results), "/", len(candidates), flush=True)
    return results, batches


def inspect(args):
    reproduction = json.loads((args.local / "contraste-local.json").read_text())
    if digest(args.viajes.read_bytes()) != reproduction["sha256_importación"]:
        raise ValueError("La muestra no es de esta importación")
    if digest(args.cobertura.read_bytes()) != reproduction["sha256_cobertura"]:
        raise ValueError("El visor cambió desde el contraste local")
    coverage = json.loads(args.cobertura.read_text())
    compiled, alerts = load_services(args.viajes, declared(coverage))
    if alerts:
        raise ValueError("Revisar las alertas antes de verificar la API")
    candidates = json.loads((args.local / "candidatos.json").read_text())
    local = read_tsv(args.local / "cotejo-local.tsv", "patrón")
    targets = {
        k
        for k, v in local.items()
        if v["estado"] in {"pendiente de comprobar en producción", VIA_POR_CONFIRMAR}
    }
    keys = {c[0] for c in candidates}
    if keys != targets:
        raise ValueError("Faltan patrones por comprobar")
    if args.produccion:
        if not args.acta:
            raise ValueError("Falta el acta de producción")
        commit, manifest = verify_release(args.acta)
        if commit != reproduction["commit_del_mapa"]:
            raise ValueError("El mapa verificado no es el del despliegue")
        if manifest["coverage.json"] != coverage:
            raise ValueError("El acta no corresponde a esta cobertura")
        lines = [v for k, v in manifest.items() if k.startswith("lines/")]
        base = PROD
    else:
        commit = "prueba-local"
        lines = [
            json.loads(path.read_text())
            for path in (args.cobertura.parent / "lines").glob("*.json")
        ]
        base = LOCAL
    n_segments = segment_counts(compiled, coverage, lines)
    if n_segments == 0:
        raise ValueError("No hay fichas con recuentos")
    start = timestamp()
    api_commit = (
        published_api(commit, query(base, "/healthz")[0].get("commit")) if args.produccion else None
    )
    api, api_hash = query(base, "/api/coverage")
    aliases = validate_coverage(coverage, api)
    terminal = alamedilla.verify_routes(
        lines, coverage["reference_date"], lambda path: query(base, path)
    )
    two_ways = pasillo.verify_routes(
        lines, coverage["reference_date"], lambda path: query(base, path)
    )
    day = coverage["reference_date"]
    proofs = []
    ok = Counter()
    bad = set()
    counts = Counter()
    seen = set()
    grouped, batches = by_day(base, candidates, day) if args.por_fecha else ({}, [])
    for index, (key, operator, number, service, days) in enumerate(candidates):
        selected = sample_day(day, days)
        matches = compiled[operator, number, selected]
        if len(matches) != 1 or matches[0]["viaje"] != service:
            raise ValueError(f"No se reconoce el viaje de {key}")
        if (operator, service, key, matches[0]["edición"]) in seen:
            raise ValueError(f"Viaje repetido de {key}")
        seen.add((operator, service, key, matches[0]["edición"]))
        if not set(days) <= set(matches[0]["días"]):
            raise ValueError(f"Días sin respaldo para {key}")
        route = f"/api/services/{quote(service, safe='')}?date={selected}"
        stamp = timestamp()
        try:
            if args.por_fecha:
                stamp, actual, sha = grouped[index]
            else:
                actual, sha = query(base, route)
            reason = verify_trip(actual, matches[0])
        except RuntimeError:
            sha = ""
            reason = "sin respuesta válida"
        counts[key] += len(days)
        if reason == "coincide":
            ok[key] += 1
        else:
            bad.add(key)
            print("Revisar", key, service, selected, reason, flush=True)
        proofs.append((key, operator, number, service, selected, len(days), stamp, reason, sha))
        if not args.por_fecha and len(proofs) % 20 == 0:
            print(stamp, len(proofs), "/", len(candidates), flush=True)
    for key in targets:
        # Los días anteriores a hoy que no coincidían ya constan en las alertas del cotejo local.
        campo = "coincidencias" if "antes de hoy" in local[key]["alertas"] else "trenes_día"
        if counts[key] != int(local[key][campo]):
            raise ValueError(f"No se han probado todas las variantes de {key}")
    if args.produccion and query(base, "/healthz")[0].get("commit") != api_commit:
        raise ValueError("La versión cambió durante el contraste")
    table(
        args.salida,
        "consultas",
        "patrón operador número viaje fecha_variante días_locales consulta_madrid comprobación sha256",
        proofs,
    )
    if args.por_fecha:
        dump(args.salida, "grupos-de-consulta", batches)
    report = {
        "fase": "producción" if args.produccion else "prueba local",
        "commit": commit,
        "commit_api": api_commit,
        "inicio": start,
        "fin": timestamp(),
        "origen": base,
        "sha256_cobertura_api": api_hash,
        "identificadores_equivalentes_por_huella": aliases,
        "sha256_cobertura_visor": reproduction["sha256_cobertura"],
        "sha256_inventario": reproduction["sha256_inventario"],
        "consultas_viaje": len(proofs),
        "peticiones_de_fichas": len(batches) if args.por_fecha else len(proofs),
        "recuentos_por_tramo": n_segments,
        "pasillo_verde": two_ways,
        "la_alamedilla": terminal,
        "día_de_recuentos": coverage["reference_date"],
        "trenes_día_locales": sum(counts.values()),
        "patrones_sin_diferencias": sorted(set(ok) - bad),
        "patrones_con_la_vía_por_confirmar": sorted(
            k for k in set(ok) - bad if local[k]["estado"] == VIA_POR_CONFIRMAR
        ),
        "patrones_a_revisar": sorted(bad),
        "grupos": dict(Counter(local[k]["ámbito"] for k in sorted(set(ok) - bad))),
    }
    dump(args.salida, "servicios", report)
    print(
        json.dumps(
            {k: v for k, v in report.items() if not isinstance(v, list)},
            ensure_ascii=False,
            indent=2,
        )
    )
    if bad:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viajes", type=Path, required=True)
    parser.add_argument("--cobertura", type=Path, required=True)
    parser.add_argument("--local", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--produccion", action="store_true")
    parser.add_argument("--acta", type=Path)
    parser.add_argument(
        "--por-fecha",
        action="store_true",
        help="Consultar hasta 20 fichas del mismo día en una petición",
    )
    inspect(parser.parse_args())


if __name__ == "__main__":
    main()
