"""Agujas del ramal de Soto y del cambiador de Villamuriel en el catálogo de Adif."""

from __future__ import annotations

import gzip
import json
from itertools import pairwise

from shapely import LineString, Point
from shapely.ops import substring

SOTO = "aguja-170"
BURGOS = "aguja-170-este"
RAMAL = "aguja-158"
VIAS = (687462794, 165052447, 517016203, 517016200, 656101503, 141271662, 330561313, 330561314)


def extract(path):
    with gzip.open(path) as f:
        return json.load(f)["elements"]


def chain(data, start, ways, gauge, grid):
    path = []
    for number in ways:
        elements = data(number)
        (way,) = [w for w in elements if w["type"] == "way"]
        nodes = {r["id"]: grid(r["lon"], r["lat"]) for r in elements if r["type"] == "node"}
        if way["id"] != number or way["tags"]["gauge"] != gauge or way["tags"]["railway"] != "rail":
            raise ValueError(f"Vía de Villamuriel sin confirmar {number}")
        ids = way["nodes"]
        if ids[-1] == start:
            ids = ids[::-1]
        if ids[0] != start or (path and path[-1] != nodes[start]):
            raise ValueError(f"Discontinuidad en el acceso al cambiador de Villamuriel {number}")
        path.extend(nodes[k] for k in ids[bool(path) :])
        start = ids[-1]
    result = LineString(path)
    if not result.is_simple or any(a == b for a, b in pairwise(result.coords)):
        raise ValueError("Vía repetida en Villamuriel")
    return result, start


def approach(get, geometry, points, via, grid):
    """La 170 acaba en la primera aguja. La 158 parte de la segunda. Entre ellas solo hay una plataforma."""
    records = extract(get("osm-aguja-soto"))
    coords = {
        n["id"]: Point(grid(n["lon"], n["lat"]))
        for n in records
        if n["type"] == "node" and n.get("tags", {}).get("railway") == "switch"
    }

    def ways(number):
        return extract(get(f"osm-villamuriel-{number}"))

    uic, changer = chain(ways, 1546433141, VIAS[:-1], "1435", grid)
    iberian, end = chain(ways, changer, VIAS[-1:], "1668", grid)
    if changer != 3375262456 or end != 3179463984 or uic.coords[-1] != iberian.coords[0]:
        raise ValueError("Los anchos no se encuentran en el cambiador")
    if not 1320 < uic.length < 1340 or not 410 < iberian.length < 430:
        raise ValueError("Revisar el trazado de Villamuriel")
    for code, line, node in ((SOTO, "110840010", 1546433140), (RAMAL, "110840020", 1546433141)):
        site = coords[node]
        if site.distance(geometry(line)) > 8:
            raise ValueError(f"La aguja {code} ya no coincide con la 084")
        points[code] = site
        via[line][code] = site
    if (
        points[RAMAL] != Point(uic.coords[0])
        or points["08201"].distance(Point(iberian.coords[0])) > 120
    ):
        raise ValueError("Revisar accesos de la línea 158")
    if points["B1401"].distance(Point(iberian.coords[-1])) > 30:
        raise ValueError("Revisar bifurcación de Villamuriel")
    points["08201"] = Point(iberian.coords[0])
    spur = geometry("111700010")
    if Point(spur.coords[-1]).distance(points["B0817"]) < Point(spur.coords[0]).distance(
        points["B0817"]
    ):
        spur = spur.reverse()
    along = spur.project(points[SOTO])
    if not 350 < along < 420 or spur.distance(points[SOTO]) > 10:
        raise ValueError("Revisar empalme 170 con la línea 084")
    east = extract(get("osm-aguja-soto-burgos"))
    (rail,) = (e for e in east if e["type"] == "way" and e["id"] == 165188468)
    if (
        rail["tags"].get("ref") != "170"
        or rail["tags"].get("gauge") != "1435"
        or rail["nodes"][-1] != 4932732113
    ):
        raise ValueError("Revisar el extremo de la línea 170 por el lado de Burgos")
    (switch,) = (
        e
        for e in east
        if e["type"] == "node"
        and e["id"] == rail["nodes"][-1]
        and e.get("tags", {}).get("railway") == "switch"
    )
    point = Point(grid(switch["lon"], switch["lat"]))
    trunk = geometry("110800120")
    off = spur.project(point)
    if max(spur.distance(point), trunk.distance(point)) > 8 or not 110 < spur.length - off < 135:
        raise ValueError("Revisar la unión de la línea 170 con la 080")
    if not 110 < points["B0815"].distance(point) < 135:
        raise ValueError("Revisar la referencia de Adif en Soto de Cerrato")
    via["110800120"][BURGOS] = points[BURGOS] = point
    return {"111580010": uic, "011560010": iberian, "111700010": substring(spur, along, off)}
