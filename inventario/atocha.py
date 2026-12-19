"""Separación de las dos salidas de Atocha y curva de Sierra Morena.

V68 da dos secciones por línea entre 60000, B6000 y C4003. Los ejes de
ambas líneas prácticamente se superponen a la salida del haz de vías.
La referencia física se construye antes de leer la instantánea del visor.
"""

import gzip
import json

import shapely
from shapely import LineString, Point
from shapely.ops import linemerge, substring

from guadarrama import troncales
from pertus import TO_GRID, gml_curve, xml

SUR = ("140100010", "140100020")
ESTE = ("120500004", "120500006")
VIAS = {
    "010": (
        1557639618,
        [
            1071149141,
            142211064,
            142311595,
            142211066,
            396033171,
            648896088,
            1155226284,
            188189069,
            648896076,
            95506607,
            1155226278,
            95004514,
        ],
    ),
    "050": (
        1557639626,
        [
            142311629,
            648887711,
            1483653647,
            648887709,
            95507873,
            95507874,
            999863711,
            648887707,
            96061208,
        ],
    ),
}


def elementos(path):
    with gzip.open(path) as raw:
        items = json.load(raw)["elements"]
    by_id = {x["id"]: x for x in items}
    if len(items) != len(by_id):
        raise ValueError("Identificadores repetidos en Atocha")
    return by_id


def traza(ref, ways, nodes):
    start, ids = VIAS[ref]
    path = [start]
    for key in ids:
        w = ways[key]
        tags = w["tags"]
        if (
            w["nodes"][0] != path[-1]
            or tags.get("ref") != ref
            or tags.get("gauge") != "1435"
            or tags.get("railway") != "rail"
        ):
            raise ValueError(f"Vía equivocada o discontinua en Atocha {key}")
        path.extend(w["nodes"][1:])
    if nodes[start]["tags"].get("railway") != "buffer_stop" or ways[ids[0]]["tags"][
        "railway:track_ref"
    ] != ("7" if ref == "010" else "5"):
        raise ValueError(f"Revisar el inicio de la {ref} en Atocha")
    line = LineString(TO_GRID(nodes[i]["lon"], nodes[i]["lat"]) for i in path)
    if not line.is_simple:
        raise ValueError(f"Lazo en la {ref} a la salida de Atocha")
    return line


def red_ign(paths):
    rail = {}
    for path in paths:
        doc = xml(path)
        root = doc.getroot()
        if root.get("numberReturned") != root.get("numberMatched"):
            raise ValueError("Consulta incompleta de la IGR-RT en Atocha")
        for piece in doc.findall(".//{*}RailwayLink"):
            k = piece.findtext(".//{*}localId")
            v = (piece.findtext(".//{*}fictitious"), gml_curve(piece))
            if rail.setdefault(k, v) != v:
                raise ValueError(f"Versiones incompatibles del enlace {k}")
    return rail


def haz(links, tronco, playa=()):
    # IGR-RT 1.9, tabla 4.2.2. true identifica un tramo troncal y false una vía de la playa.
    items = []
    for i in (*playa, *tronco):
        tag, g = links[f"FFCC_TR28{i:010d}"]
        if tag != ("false" if i in playa else "true"):
            raise ValueError(f"Comprobar el tipo de vía del IGN {i}")
        items.append(g)
    line = linemerge(items)
    if not isinstance(line, LineString) or not line.is_simple:
        raise ValueError("Revisar la continuidad de las vías de Atocha en el IGN")
    return line


def distancia(traza, referencia, limite):
    # Muestreo cada 0,5 m como máximo. La cota incluye el semipaso.
    points = shapely.get_coordinates(shapely.segmentize(traza, 0.5))
    if shapely.distance(shapely.points(points), referencia).max() + 0.25 > limite:
        raise ValueError("Revisar la correspondencia física en la salida de Atocha")


def accesos(file, section):
    ways, nodes = [elementos(file("osm-atocha-" + k)) for k in ("ways", "nodes")]
    links = red_ign([file("ign-010-" + k) for k in ("atocha", "atocha-sur", "nudo-sur")])
    partes = {}
    lineas = []
    for ref, keys in (("010", SUR), ("050", ESTE)):
        line = traza(ref, ways, nodes)
        a, b = [section(k) for k in keys]
        if Point(a.coords[-1]).distance(Point(b.coords[0])) > 0.1:
            raise ValueError("Revisar B6000")
        # Cada vía conserva el mismo límite de sección por los dos lados de B6000.
        p, q = Point(a.coords[-1]), Point(b.coords[-1])
        mid, end = line.project(p), line.project(q)
        if max(line.distance(p), line.distance(q)) > 12 or not (
            2400 < mid < 2450 and 450 < end - mid < 465
        ):
            raise ValueError("Revisar la posición de B6000 y C4003 en la " + ref)
        partes[keys[0]] = substring(line, 0, mid)
        partes[keys[1]] = substring(line, mid, end)
        lineas.append(substring(line, 0, end))
    sur, este = lineas
    if sur.distance(este) < 7:
        raise ValueError("Las dos referencias de Atocha no distinguen las plataformas")
    if sur.hausdorff_distance(linemerge([section(k) for k in SUR])) > 6:
        raise ValueError("Revisar la 010 con Adif")
    # El IGN agrupa los andenes en la cabecera. La vía representativa se
    # sigue desde su topera y se confirma por separado al salir del haz.
    estacion = haz(links, [1762, 4694])
    distancia(substring(sur, 0, 600), estacion, 4)
    distancia(substring(este, 0, 380), estacion, 16)
    distancia(
        substring(sur, 980, sur.length),
        haz(links, [4729, 3358, 3359, 3360, 3361, 4805, 4804, 4796, 4790, 1414, 5062]),
        5,
    )
    salida = haz(
        links,
        [4735, 2220, 1482, 163, 2427, 1059, 711, 4800, 4797, 4791, 2976, 570, 4798],
        [4704, 4706, 4708, 4712, 4743, 4741],
    )
    distancia(substring(este, 380, este.length), salida, 5)
    return partes


def sierra(path, section):
    interior, entrada = troncales(path, ["FFCC_TR140000000283", "FFCC_TR140000000108"])
    if entrada.distance(interior) > 0.1 or not 1600 < interior.length < 1630:
        raise ValueError("Revisar la boca norte de Sierra Morena")
    for link, limite in [(entrada, 2), (interior, 25)]:
        a, b = [section.project(Point(link.coords[i])) for i in [0, -1]]
        if b <= a or substring(section, a, b).hausdorff_distance(link) > limite:
            raise ValueError("La curva 140100130 no coincide con la IGR-RT")
