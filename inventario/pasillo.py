"""Pasillo Verde. Dos regionales hacia Atocha, doble vía y caminos en los dos sentidos."""

from datetime import date
from urllib.parse import urlencode

from cotejo import continuity

LINE = "enlace-pasillo-verde"
NODES = (
    "madrid-principe-pio",
    "paso-piramides",
    "bif-santa-catalina-pasillo-verde",
    "madrid-puerta-de-atocha",
)
CODES = ("10000", "18005", "B1803", "60000")
SECTIONS = ("019100030:0-2500", "019100016:0-2100", "019100006:0-2700")
SEGMENTS = tuple(f"{LINE}:{a}:{b}" for a, b in zip(NODES[:-1], NODES[1:], strict=True))
# Huellas de los horarios de Renfe, al margen de las fichas del visor.
SCHEDULES = {
    "17100": "1f12e390d9009e657cc82b0a2a8ca3ef62546a4b79bf1272c93f803cb9afbe5a",
    "17106": "d8c6e8a37cb7449d290e7433c80c4802596db6f3413673cd61b5950932297459",
}
CALENDAR = (
    "2026-12-15/2026-12-18 2026-12-21/2026-12-24 2026-12-28/2026-12-31 "
    "2027-01-04/2027-01-05 2027-01-07/2027-01-08 2027-01-11/2027-01-15 "
    "2027-01-18/2027-01-22"
)


def check_offer(expected):
    """Una oferta distinta o un tren de vuelta exigen repetir la revisión."""
    numbers = []
    for p in expected.values():
        stops = p["paradas"]
        legs = p["tramos"]
        if not ({"10000", "18000"} <= set(stops) or any(t[0] in SECTIONS for t in legs)):
            continue
        if p["estado"] != "oferta registrada":
            continue
        if (
            p["operador"] != "renfe"
            or p["ámbito"] != "MD"
            or p["servicios"] != ["Regional"]
            or stops[0] != "10400"
            or stops[-5:] != ["10000", "18000", "18001", "18002", "17000"]
            or p["fuentes"] != {"renfe": CALENDAR}
            or len(p["huellas"]) != 1
        ):
            raise ValueError("Revisar la oferta del Pasillo Verde")
        number = p["huellas"][0][1]
        if (
            number not in SCHEDULES
            or p["huellas"] != [["renfe", number, SCHEDULES[number], CALENDAR]]
            or p["calendario"] != {number: CALENDAR}
        ):
            raise ValueError("Ha cambiado el horario del Pasillo Verde")
        wanted = [[k, -1] for k in SECTIONS]
        matching = [t for t in legs if t[0] in SECTIONS]
        if matching != wanted or legs[legs.index(wanted[0]) :][:3] != wanted:
            raise ValueError("El regional no recorre entera la 910 hasta Atocha")
        numbers.append(number)
    if sorted(numbers) != sorted(SCHEDULES):
        raise ValueError("Falta o se repite un regional del Pasillo Verde")


def check_line(entry):
    """Comprueba los dos extremos, los dos puntos intermedios y la doble vía del visor."""
    line = entry["line"]
    nodes = entry["nodes"]
    segments = entry["segments"]
    if (
        line["id"] != LINE
        or line["gauge_mm"] != 1668
        or line["operator_ids"] != ["renfe"]
        or tuple(n["id"] for n in nodes) != NODES
        or tuple(n["adif_code"] for n in nodes) != CODES
        or tuple(s["id"] for s in segments) != SEGMENTS
        or any(s["tracks"] != 2 or s["status"] != "disponible" for s in segments)
        or continuity(entry)
    ):
        raise ValueError("Revisar la doble vía del Pasillo Verde")
    for segment, a, b in zip(segments, NODES[:-1], NODES[1:], strict=True):
        if (segment["from_node_id"], segment["to_node_id"]) != (a, b):
            raise ValueError("Vía discontinua en el Pasillo Verde")


def reviewed(asof, manifest, expected):
    """Solo permite medir el eje revisado. No crea trenes, fechas ni intervalos."""
    entry = manifest.get(f"lines/{LINE}.json")
    if not entry or not date(2026, 12, 16) <= asof <= date(2027, 1, 22):
        return set()
    check_offer(expected)
    check_line(entry)
    return {("910-sur", part, "MD", -1) for part in SECTIONS}


def verify_routes(lines, day, query):
    """Control accesible en la API de la misma versión en ambos sentidos, sin inferir horarios."""
    if not any(row["line"]["id"] == LINE for row in lines):
        return []
    proofs = []
    for direction in (1, -1):
        path = NODES[::direction]
        params = urlencode({"from": path[0], "to": path[-1], "date": day})
        body, sha = query("/api/routes?" + params)
        routes = body["routes"]
        if not routes:
            raise ValueError("Sentido sin camino por el Pasillo Verde")
        route = routes[0]
        if (
            tuple(route["node_ids"]) != path
            or tuple(route["segment_ids"]) != SEGMENTS[::direction]
            or route["line_ids"] != [LINE]
            or route["reverse_node_ids"]
        ):
            raise ValueError("La API no recorre el Pasillo Verde en ambos sentidos")
        proofs.append({"parámetros": params, "sha256": sha, "tramos": route["segment_ids"]})
    return proofs
