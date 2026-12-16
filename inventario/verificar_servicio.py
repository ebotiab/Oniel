"""Contrasta en la API las variantes que superaron la conciliación local.

Sin --produccion solo consulta el servidor de pruebas. Para producción se exige
una captura del visor con la versión que se acaba de verificar en el despliegue.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from contraste_horario import FRENCH_STATIONS, declared, load_services, read_tsv
from control import dump, table
from cotejo import verify_release

PROD = "https://oniel-api-5e63.onrender.com"
LOCAL = "http://127.0.0.1:8022"
MADRID = ZoneInfo("Europe/Madrid")


def timestamp():
    return datetime.now(MADRID).isoformat(timespec="seconds")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def query(base, route):
    if base not in {PROD, LOCAL} or not re.fullmatch(r"/[A-Za-z0-9._:%+?=/@-]+", route):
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
    if (obj["valid_from"], obj["valid_to"]) != (min(item["días"]), max(item["días"])):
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
        # Una parada francesa se contrasta con su hora y permisos exactos, pero
        # está fuera de la red. No debe convertirse en una estación de Oniel.
        if code in FRENCH_STATIONS:
            if real.get("node_id") is not None:
                return f"estación extranjera en el mapa {i}"
        elif (board or alight) and real.get("node_id") is None:
            return f"nodo ausente en parada {i}"
    return "coincide"


def validate_coverage(coverage, api):
    keys = (
        "reference_date",
        "history_start",
        "history_end",
        "service_count",
        "feed_start",
        "feed_end",
    )
    if any(coverage.get(k) != api.get(k) for k in keys) or declared(api) != declared(coverage):
        raise ValueError("Las coberturas del visor y la API son distintas")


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
    for (operator, _num, day), offers in compiled.items():
        if day != valid:
            continue
        for row in offers:
            if row["edición"] not in active:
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
    targets = {k for k, v in local.items() if v["estado"] == "pendiente de comprobar en producción"}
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
    if args.produccion and query(base, "/healthz")[0].get("commit") != commit:
        raise ValueError("El visor y la API no corresponden a la misma versión")
    api, api_hash = query(base, "/api/coverage")
    validate_coverage(coverage, api)
    day = coverage["reference_date"]
    proofs = []
    ok = Counter()
    bad = set()
    counts = Counter()
    seen = set()
    for key, operator, number, service, days in candidates:
        selected = day if day in days else days[len(days) // 2]
        matches = compiled[operator, number, selected]
        if len(matches) != 1 or matches[0]["viaje"] != service:
            raise ValueError(f"No se reconoce el viaje de {key}")
        if (operator, service, key) in seen:
            raise ValueError(f"Viaje repetido de {key}")
        seen.add((operator, service, key))
        if not set(days) <= set(matches[0]["días"]):
            raise ValueError(f"Días sin respaldo para {key}")
        route = f"/api/services/{quote(service, safe='')}?date={selected}"
        stamp = timestamp()
        try:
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
        if len(proofs) % 20 == 0:
            print(stamp, len(proofs), "/", len(candidates), flush=True)
    for key in targets:
        if counts[key] != int(local[key]["trenes_día"]):
            raise ValueError(f"No se han probado todas las variantes de {key}")
    if args.produccion and query(base, "/healthz")[0].get("commit") != commit:
        raise ValueError("La versión cambió durante el contraste")
    table(
        args.salida,
        "consultas",
        "patrón operador número viaje fecha_variante días_locales consulta_madrid comprobación sha256",
        proofs,
    )
    report = {
        "fase": "producción" if args.produccion else "prueba local",
        "commit": commit,
        "inicio": start,
        "fin": timestamp(),
        "origen": base,
        "sha256_cobertura_api": api_hash,
        "sha256_cobertura_visor": reproduction["sha256_cobertura"],
        "sha256_inventario": reproduction["sha256_inventario"],
        "consultas_viaje": len(proofs),
        "recuentos_por_tramo": n_segments,
        "día_de_recuentos": coverage["reference_date"],
        "trenes_día_locales": sum(counts.values()),
        "patrones_sin_diferencias": sorted(set(ok) - bad),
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
    inspect(parser.parse_args())


if __name__ == "__main__":
    main()
