"""Control independiente de dos pares de vías y del extremo de viajeros de Ciudad Real."""

from __future__ import annotations

import gzip
import json

import numpy as np
import shapely
from pyproj import Transformer
from shapely import LineString, MultiLineString, Point
from shapely.ops import substring

TO_GRID = Transformer.from_crs(4326, 25830, always_xy=True).transform

# Ejes a contrastar e identificadores del visor. La referencia de cada eje se
# decide antes de leer la aplicación. Las dos líneas llevan ancho ibérico.
REFERENCES = {
    "300": (
        18368327,
        ("033000045", "033000055"),
        "convencional-madrid-alcazar-cordoba:bif-planetario:aranjuez",
    ),
    "500": (
        18369030,
        ("055000010", "055000020"),
        "madrid-plasencia:bif-planetario:leganes",
    ),
}


def objects(path):
    with gzip.open(path) as f:
        rows = json.load(f)["elements"]
    entries = {(r["type"], r["id"]): r for r in rows}
    if len(entries) != len(rows):
        raise ValueError(f"Elementos repetidos en {path.name}")
    return entries


def xy(row):
    return TO_GRID(row["lon"], row["lat"])


def city_stop(path, track):
    """La 522 termina en una topera, con la parada antes de su extremo."""
    data = objects(path)
    way = data["way", 217841988]
    call = data["node", 9421330545]
    stop = data["node", 2271435826]
    if (
        way["tags"]["ref"] != "522"
        or way["tags"]["gauge"] != "1668"
        or call["tags"]["public_transport"] != "stop_position"
        or call["tags"]["name"] != "Ciudad Real"
        or call["id"] not in way["nodes"]
        or stop["tags"]["railway"] != "buffer_stop"
        or way["nodes"][-1] != stop["id"]
    ):
        raise ValueError("No se confirma el extremo de la línea 522")
    axis = LineString([xy(data["node", k]) for k in way["nodes"]])
    p = Point(xy(call))
    # PK 261,783 de la estación y 261,947 de la topera según la FCMAF.
    gap = 261947 - 261783
    if (
        abs(axis.length - axis.project(p) - gap) > 10
        or abs(track.length - track.project(p) - gap) > 10
        or track.distance(p) > 1
        or Point(xy(stop)).distance(Point(track.coords[-1])) > 20
    ):
        raise ValueError("Cambió la posición de la parada o la topera en Ciudad Real")
    return p


def tracks(path, code):
    data = objects(path)
    relation = data["relation", REFERENCES[code][0]]
    if relation["tags"].get("route") != "railway" or relation["tags"]["ref"] != code:
        raise ValueError(f"No se reconoce la línea {code} en Villaverde")
    members = {e["ref"] for e in relation["members"] if e["type"] == "way"}
    ways = []
    for (kind, key), e in data.items():
        if kind != "way":
            continue
        if key not in members or any(
            e["tags"].get(k) != v
            for k, v in (("ref", code), ("gauge", "1668"), ("railway", "rail"))
        ):
            raise ValueError(f"Vía ajena a la línea {code}")
        ways.append([xy(data["node", n]) for n in e["nodes"]])
    if not ways:
        raise ValueError("Faltan vías del acceso de Villaverde")
    return MultiLineString(ways)


def distances(line, target):
    points = shapely.line_interpolate_point(line, np.linspace(0, 1, 1001), normalized=True)
    return shapely.distance(points, target)


def identify(line, ref, other, actual, alternative):
    """Se exige otra plataforma, no solo el mejor ajuste entre dos líneas cercanas."""
    a, b = (line.project(Point(ref.coords[i])) for i in (0, -1))
    if a >= b:
        return None
    part = substring(line, a, b)
    if abs(part.length - ref.length) > 0.02 * ref.length or part.intersection(other).length > 0:
        return None
    own = distances(part, actual)
    second = distances(part, alternative)
    if own.max() > 0.20 or np.median(second) < 5 or np.median(distances(part, other)) < 8:
        return None
    return {
        "máxima_vía_propia_m": round(float(own.max()), 2),
        "mediana_línea_paralela_m": round(float(np.median(second)), 2),
        "mediana_otro_trazado_m": round(float(np.median(distances(part, other))), 2),
    }


def verify_pair(catalogue, sections, data):
    axes = {code: tracks(catalogue[code], code) for code in REFERENCES}
    if axes["300"].intersection(axes["500"]).length:
        raise ValueError("Solapamiento en las vías de Villaverde")
    if any(segment not in data for _, _, segment in REFERENCES.values()):
        return {}
    result = {}
    for code, (_, ids, segment) in REFERENCES.items():
        other = "300" if code == "500" else "500"
        line = data[segment]
        for key in ids:
            ref = sections[key]
            if ref.line != code or ref.gauge != "I":
                raise ValueError(f"El tramo {key} no corresponde al eje esperado")
            metrics = identify(line, ref.path, data[REFERENCES[other][2]], axes[code], axes[other])
            if metrics:
                result[key] = {"tramo": segment, "línea": code, **metrics}
    return result
