"""Control independiente de dos pares de vías y de los extremos de viajeros."""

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


def salida_ciudad_real(path, track):
    """Inicio comercial de la 520 en la vía contigua a la 522."""
    data = objects(path)
    way = data["way", 89616326]
    call = data["node", 9421330544]
    stop = data["node", 1038684153]
    if (
        way["tags"]["ref"] != "520"
        or way["tags"]["gauge"] != "1668"
        or call["tags"]["public_transport"] != "stop_position"
        or call["tags"]["name"] != "Ciudad Real"
        or call["id"] not in way["nodes"]
        or stop["tags"]["railway"] != "buffer_stop"
        or way["nodes"][-1] != stop["id"]
    ):
        raise ValueError("No se confirma la vía de salida de la línea 520")
    axis = LineString([xy(data["node", k]) for k in way["nodes"]])
    p, end = Point(xy(call)), Point(xy(stop))
    # PK 174,066 y 174,235 de la FCMAF. El eje V68 comienza unos 17 m
    # después de la topera. Comparar la porción común de las dos trazas.
    length = axis.length - axis.project(p)
    origin = Point(track.coords[0])
    if (
        abs(length - (174235 - 174066)) > 10
        or track.distance(p) > 1
        or origin.distance(end) > 20
        or axis.distance(origin) > 2
        or abs(track.project(p) - (axis.project(origin) - axis.project(p))) > 2
    ):
        raise ValueError("Cambió la parada o el origen de la 520 en Ciudad Real")
    return p


def cadiz_stop(path, track):
    """Proyecta las seis paradas en la 400, antes de la nave antigua."""
    data = objects(path)
    ends = [2407884957, 243994756, 2407907662, 1674563387, 1674563391, 2407907692]
    offsets = []
    for i, end in enumerate(ends):
        call = data["node", 7768387876 + i]
        stop = data["node", end]
        tags = call["tags"]
        ways = [r for r in data.values() if r["type"] == "way" and call["id"] in r["nodes"]]
        if (
            tags.get("public_transport") != "stop_position"
            or tags["name"] != "Cádiz"
            or tags["ref"] != str(i + 1)
            or tags["train"] != "yes"
            or stop["tags"]["railway"] != "buffer_stop"
            or not any(end in (w["nodes"][0], w["nodes"][-1]) for w in ways)
            or any(w["tags"]["gauge"] != "1668" for w in ways)
            or (i in {3, 5} and any(w["tags"]["ref"] != "400" for w in ways))
        ):
            raise ValueError(f"Falta acreditar la vía {i + 1} de Cádiz")
        point = Point(xy(call))
        offset = track.project(point)
        buffer = track.project(Point(xy(stop)))
        if (
            track.distance(point) > 36
            or not 70 < buffer - offset < 80
            or not 140 < track.length - buffer < 155
        ):
            raise ValueError("Cambió la posición de la parada o las toperas de Cádiz")
        offsets.append(offset)
    if max(offsets) - min(offsets) > 1:
        raise ValueError("Difieren las progresivas de las seis paradas de Cádiz")
    return track.interpolate(float(np.median(offsets)))


def andenes_malaga(path, track):
    """La 436 de Adif empieza en la cabecera, más allá de las tres paradas ibéricas."""
    data = objects(path)
    offsets = []
    for ref, way, point in (
        ("6", 191501885, 2020721438),
        ("7", 185127043, 1956972632),
        ("8", 185127045, 1956972629),
    ):
        entry = data["way", way]
        call = data["node", point]
        tags = call["tags"]
        if (
            point not in entry["nodes"][1:-1]
            or entry["tags"]["gauge"] != "1668"
            or entry["tags"]["railway"] != "rail"
            or tags["name"] != "Málaga María Zambrano"
            or tags["local_ref"] != ref
            or tags["public_transport"] != "stop_position"
            or tags["train"] != "yes"
        ):
            raise ValueError(f"Cambió la parada de la vía {ref} de Málaga")
        place = Point(xy(call))
        pos = track.project(place)
        if not 80 < pos < 83 or track.distance(place) > 18:
            raise ValueError("Revisar la posición de las paradas en la 436")
        offsets.append(pos)
    if max(offsets) - min(offsets) > 1:
        raise ValueError("Difieren las progresivas de las tres vías ibéricas")
    return track.interpolate(float(np.median(offsets)))


def enlace_los_prados(alora, malaga):
    """En V68 los dos extremos rotulados 54412 están en puntos distintos."""
    point = Point(alora.coords[-1])
    if malaga.distance(point) > 0.1 or not 458 < malaga.length - malaga.project(point) < 461:
        raise ValueError("Revisar el enlace de la 430 con la 436 en Los Prados")
    return point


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
