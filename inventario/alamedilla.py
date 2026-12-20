"""Solo se ofrecen llegadas a La Alamedilla. Comprobar la vía en ambos sentidos."""

import hashlib
import json
from datetime import date
from urllib.parse import urlencode

from cotejo import continuity
from salida_avila import FINAL, LINEA

SECTION = "011200040:0-900"
NODES = ("salamanca", "salamanca-la-alamedilla")
NUMBERS = {
    "18300",
    "18304",
    "18308",
    "18316",
    "18318",
    "18901",
    "18903",
    "18905",
    "18907",
    "18909",
    "18911",
    "18913",
    "18921",
}
# Renfe. Quedan fijadas también las excepciones de calendario, los
# permisos de subida y bajada y las horas al segundo en ambas estaciones.
OFFER = "18c9d9910f606d357c7d38799a031187b4e14d3e1fb308e774ba97801da01a84"


def check_offer(expected):
    rows = []
    numbers = set()
    for p in expected.values():
        stops, legs = p["paradas"], p["tramos"]
        traversals = [item for item in legs if item[0] == SECTION]
        if "30110" not in stops and not traversals:
            continue
        if (
            p["asignación"] != "asignado"
            or p["operador"] != "renfe"
            or p["ámbito"] != "MD"
            or p["servicios"] != ["Regional"]
            or stops[0] not in {"10000", "10600", "14100"}
            or stops[-2:] != ["30100", "30110"]
            or stops.count("30110") != 1
            or traversals != [[SECTION, 1]]
            or legs[-1] != traversals[0]
        ):
            raise ValueError("Revisar el sentido de los regionales de La Alamedilla")
        numbers.update(p["calendario"])
        rows.append([p[k] for k in ("paradas", "huellas", "calendario", "fuentes", "tramos")])
    checks = json.dumps(
        sorted(rows), sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()
    if numbers != NUMBERS or len(rows) != 7 or hashlib.sha256(checks).hexdigest() != OFFER:
        raise ValueError("Ha cambiado la oferta de La Alamedilla")


def reviewed(asof, manifest, expected):
    """Solo cambia lo medido para Media Distancia con el horario contrastado."""
    entry = manifest.get(f"lines/{LINEA}.json")
    if not entry or not date(2026, 12, 16) <= asof <= date(2027, 1, 24):
        return set()
    check_offer(expected)
    tramo = entry["segments"][-1]
    if (
        entry["line"]["gauge_mm"] != 1668
        or tuple(n["id"] for n in entry["nodes"][-2:]) != NODES
        or [n["adif_code"] for n in entry["nodes"][-2:]] != ["30100", "30110"]
        or tramo["id"] != FINAL
        or (tramo["from_node_id"], tramo["to_node_id"]) != NODES
        or tramo["tracks"] != 1
        or tramo["status"] != "disponible"
        or continuity(entry)
    ):
        raise ValueError("Revisar la vía única de Salamanca a La Alamedilla")
    return {("120", SECTION, "MD", 1)}


def verify_routes(lines, day, query):
    """Verificar el camino de vuelta aunque no haya salidas con viajeros."""
    if not any(row["line"]["id"] == LINEA for row in lines):
        return []
    proofs = []
    for direction in (1, -1):
        a, b = NODES[::direction]
        params = urlencode({"from": a, "to": b, "date": day})
        body, sha = query("/api/routes?" + params)
        routes = body["routes"]
        if not routes or (
            routes[0]["node_ids"] != [a, b]
            or routes[0]["segment_ids"] != [FINAL]
            or routes[0]["line_ids"] != [LINEA]
            or routes[0]["reverse_node_ids"]
        ):
            raise ValueError("La API no permite recorrer la vía de La Alamedilla en ambos sentidos")
        proofs.append({"parámetros": params, "sha256": sha, "tramos": [FINAL]})
    return proofs
